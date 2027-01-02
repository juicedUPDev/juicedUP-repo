"""Guards for the PR #173 surfaces: admin auth, rate limits, OAuth honesty.

B2B orchestrate and LD-01 underwrite are admin-only (LEADS_API_KEY,
fail-closed). The remaining public POSTs (MPL RAG/DAG/audit, AIPT
audit/skill-stack-plan) are read-only/deterministic and rate-limited.
The MCP tool descriptors must not claim OAuth enforcement that does
not exist.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.routes import api_guards  # noqa: E402
from backend.routes.aipt_architect import aipt_router  # noqa: E402
from backend.routes.mpl_engine import router as mpl_router  # noqa: E402

B2B_PAYLOAD = {"query": "enterprise lead scoring automation", "topic": "b2b"}
UNDERWRITE_PAYLOAD = {
    "buy_price_cents": 1000,
    "expected_sale_cents": 5000,
    "fees_cents": 500,
    "comps_count": 5,
    "max_loss_cents": 1000,
}
AIPT_AUDIT_PAYLOAD = {"elements": ["GR", "RT", "IN"]}


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("LEADS_API_KEY", raising=False)
    monkeypatch.delenv("PUBLIC_POST_TRUST_FORWARDED_FOR", raising=False)
    monkeypatch.delenv("MCP_TRUST_FORWARDED_FOR", raising=False)
    monkeypatch.setenv("PUBLIC_POST_RATE_LIMIT_PER_MINUTE", "30")
    api_guards.reset_rate_limiter()
    app = FastAPI()
    app.include_router(aipt_router)
    app.include_router(mpl_router)
    return TestClient(app)


def test_b2b_orchestrate_fail_closed_without_configured_key(
    client: TestClient,
) -> None:
    resp = client.post("/api/v1/aipt/b2b-orchestrate", json=B2B_PAYLOAD)
    assert resp.status_code == 503


def test_ld01_underwrite_fail_closed_without_configured_key(
    client: TestClient,
) -> None:
    resp = client.post("/api/v1/aipt/ld01-underwrite", json=UNDERWRITE_PAYLOAD)
    assert resp.status_code == 503


def test_admin_endpoints_reject_missing_and_wrong_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEADS_API_KEY", "test-admin-key")
    for path, payload in (
        ("/api/v1/aipt/b2b-orchestrate", B2B_PAYLOAD),
        ("/api/v1/aipt/ld01-underwrite", UNDERWRITE_PAYLOAD),
    ):
        assert client.post(path, json=payload).status_code == 401
        wrong = client.post(path, json=payload, headers={"X-API-Key": "wrong-key"})
        assert wrong.status_code == 401


def test_admin_endpoints_accept_api_key_and_bearer(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEADS_API_KEY", "test-admin-key")
    by_key = client.post(
        "/api/v1/aipt/ld01-underwrite",
        json=UNDERWRITE_PAYLOAD,
        headers={"X-API-Key": "test-admin-key"},
    )
    assert by_key.status_code == 200
    by_bearer = client.post(
        "/api/v1/aipt/b2b-orchestrate",
        json=B2B_PAYLOAD,
        headers={"Authorization": "Bearer test-admin-key"},
    )
    assert by_bearer.status_code == 200


def test_public_post_rate_limit_and_forwarded_for_rotation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PUBLIC_POST_RATE_LIMIT_PER_MINUTE", "2")
    api_guards.reset_rate_limiter()
    for idx in range(2):
        resp = client.post(
            "/api/v1/aipt/audit",
            json=AIPT_AUDIT_PAYLOAD,
            headers={"X-Forwarded-For": f"203.0.113.{idx}"},
        )
        assert resp.status_code == 200
    # Rotating X-Forwarded-For must not mint a fresh bucket by default.
    limited = client.post(
        "/api/v1/aipt/audit",
        json=AIPT_AUDIT_PAYLOAD,
        headers={"X-Forwarded-For": "203.0.113.99"},
    )
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After")


def test_mpl_public_posts_are_rate_limited(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PUBLIC_POST_RATE_LIMIT_PER_MINUTE", "1")
    api_guards.reset_rate_limiter()
    payload = {"payload": "03.PROMPT-SYS-310 draft", "steps": 1}
    assert client.post("/api/mpl/audit", json=payload).status_code == 200
    assert client.post("/api/mpl/audit", json=payload).status_code == 429


def test_mcp_tools_do_not_claim_oauth_enforcement(client: TestClient) -> None:
    resp = client.get("/api/mpl/mcp-tools")
    assert resp.status_code == 200
    body = resp.json()
    assert "oauth_version" not in body
    assert body["auth"]["status"] == "Planned"
    assert body["auth"]["enforced"] is False
    for tool in body["tools"]:
        assert "oauth_scope" not in tool
        assert "planned_oauth_scope" in tool
