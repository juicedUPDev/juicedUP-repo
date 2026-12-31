"""Public read-only MCP endpoint proof: POST /mcp JSON-RPC.

Read-only tools over public data only (prompt search/count, scoring
rules, Live/Planned status); no writes, no PII, rate limited.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.routes.mcp_public import reset_rate_limiter  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_limiter():
    reset_rate_limiter()
    yield
    reset_rate_limiter()


def _rpc(method, params=None, request_id=1):
    body = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        body["params"] = params
    return client.post("/mcp", json=body)


def _call(name, arguments=None):
    return _rpc("tools/call", {"name": name, "arguments": arguments or {}})


def test_initialize_negotiates_protocol():
    response = _rpc(
        "initialize",
        {"protocolVersion": "2024-11-05", "capabilities": {}},
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["protocolVersion"] == "2024-11-05"
    assert result["serverInfo"]["name"] == "ejesse-public-mcp"
    assert "tools" in result["capabilities"]


def test_tools_list_is_read_only():
    response = _rpc("tools/list")
    tools = response.json()["result"]["tools"]
    assert [t["name"] for t in tools] == [
        "prompt_search",
        "prompt_count",
        "lead_scoring_rules",
        "process_status",
    ]
    for tool in tools:
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["annotations"]["destructiveHint"] is False


def test_prompt_count_matches_catalog():
    payload = _call("prompt_count").json()["result"]["structuredContent"]
    assert payload["canonical_prompts"] == 389
    assert payload["read_only"] is True


def test_prompt_search_returns_summaries_only():
    result = _call(
        "prompt_search", {"query": "lead", "limit": 3}
    ).json()["result"]
    payload = result["structuredContent"]
    assert payload["total"] >= len(payload["prompts"]) >= 1
    assert len(payload["prompts"]) <= 3
    for prompt in payload["prompts"]:
        assert "template" not in prompt
        assert prompt["id"] and prompt["title"]


def test_lead_scoring_rules_gates_no_pii():
    payload = _call("lead_scoring_rules").json()["result"][
        "structuredContent"
    ]
    assert payload["enterprise_threshold"] == 100
    assert payload["warm_threshold"] == 60
    assert payload["multiplier_gate_threshold"] == 4.50
    assert payload["approval_required_for_outbound"] is True
    assert "contact_email" not in str(payload.get("routes"))


def test_process_status_labels_planned():
    payload = _call("process_status").json()["result"]["structuredContent"]
    assert payload["live"] and payload["planned"]
    assert any("Sheets" in item for item in payload["planned"])
    assert not any("Sheets" in item for item in payload["live"])


def test_unknown_tool_and_method_errors():
    assert _call("delete_everything").json()["error"]["code"] == -32602
    assert _rpc("resources/list").json()["error"]["code"] == -32601


def test_notification_gets_202_no_body():
    response = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert response.status_code == 202
    assert response.content == b""


def test_invalid_json_and_batch_rejected():
    response = client.post(
        "/mcp",
        content=b"not json",
        headers={"Content-Type": "application/json"},
    )
    assert response.json()["error"]["code"] == -32700
    batch = client.post(
        "/mcp",
        json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}],
    )
    assert batch.json()["error"]["code"] == -32600


def test_get_is_405_and_bad_origin_403():
    assert client.get("/mcp").status_code == 405
    response = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_rate_limit_429(monkeypatch):
    monkeypatch.setenv("MCP_RATE_LIMIT_PER_MINUTE", "2")
    reset_rate_limiter()
    assert _rpc("ping").status_code == 200
    assert _rpc("ping").status_code == 200
    limited = _rpc("ping")
    assert limited.status_code == 429
    assert limited.headers["Retry-After"]
