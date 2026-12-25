"""Unit tests for ejesse.com v2.2.0 recursive security & growth self-healing."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (
    str(REPO_ROOT),
    str(REPO_ROOT / "backend"),
    str(REPO_ROOT / "scripts"),
):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

import self_heal_ejesse  # noqa: E402

from backend.agents import (  # noqa: E402
    LINEAR_ALLOWED_MCP_TOOLS,
    build_guardian_agent_config,
    is_destructive_shell_call,
)
from backend.app import app  # noqa: E402
from backend.routes import chat as chat_routes  # noqa: E402
from backend.routes import prompts as prompt_routes  # noqa: E402
from backend.routes import v1 as v1_routes  # noqa: E402

client = TestClient(app)


def test_per_request_csp_nonce_and_isolation_headers():
    first = client.get("/")
    second = client.get("/")
    assert first.status_code == 200
    assert second.status_code == 200

    csp1 = first.headers["content-security-policy-report-only"]
    csp2 = second.headers["content-security-policy-report-only"]
    assert "'strict-dynamic'" in csp1
    assert "object-src 'none'" in csp1
    assert "base-uri 'none'" in csp1
    assert csp1 != csp2  # fresh cryptographic nonce per request
    assert first.headers["cross-origin-opener-policy"] == "same-origin-allow-popups"
    assert first.headers["cross-origin-resource-policy"] == "same-origin"

    report_res = client.post(
        "/api/csp-report",
        json={"csp-report": {"violated-directive": "script-src-elem"}},
    )
    assert report_res.status_code == 204


def test_cards_sync_requires_auth_and_redacts_public_sheet_urls(monkeypatch):
    monkeypatch.delenv("SYNC_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)

    unconfigured = client.post("/api/cards/sync")
    assert unconfigured.status_code == 503

    public_stats = client.get("/api/cards/stats").json()
    assert public_stats["spreadsheet_url"] == ""
    assert public_stats["spreadsheet_id"] == ""

    public_prompts = client.get("/api/prompts/stats").json()
    assert public_prompts["spreadsheet_url"] == ""
    assert (
        public_prompts["source_repository"]
        == "https://github.com/hockhocking/mpl-starter"
    )

    monkeypatch.setenv("SYNC_API_KEY", "top-secret-sync-key")
    denied = client.post("/api/cards/sync", headers={"X-API-Key": "wrong-key"})
    assert denied.status_code == 401

    authed_stats = client.get(
        "/api/cards/stats", headers={"X-API-Key": "top-secret-sync-key"}
    ).json()
    assert "docs.google.com/spreadsheets" in authed_stats["spreadsheet_url"]


def test_gemini4_defaults_and_legacy_model_auto_healing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    chat_routes.reset_rate_limiter()

    assert chat_routes.DEFAULT_CHAT_MODEL == "gemini-4-hydrogen"
    assert chat_routes.DEFAULT_CACHE_MODEL == "gemini-4-carbon"

    cache_g4 = client.post(
        "/api/chat/cache",
        json={"model": "gemini-4-carbon", "contents": ["Prompt governance context"]},
    )
    assert cache_g4.status_code == 200
    assert cache_g4.json()["resolved_model"] == "gemini-4-carbon"

    cache_legacy = client.post(
        "/api/chat/cache",
        json={"model": "gemini-2.5-pro", "contents": ["Legacy caller payload"]},
    )
    assert cache_legacy.status_code == 200
    assert cache_legacy.json()["model"] == "gemini-2.5-pro"
    assert cache_legacy.json()["resolved_model"] == "gemini-4-carbon"


def test_bounded_memory_eviction_prevents_dos():
    prompt_routes._CUSTOM_PROMPTS.clear()
    for idx in range(prompt_routes.MAX_CUSTOM_PROMPTS + 6):
        res = client.post(
            "/api/prompts/",
            json={"title": f"Bounded Prompt {idx}", "content": "Hello {{name}}"},
        )
        assert res.status_code == 201
    assert len(prompt_routes._CUSTOM_PROMPTS) <= prompt_routes.MAX_CUSTOM_PROMPTS
    prompt_routes._CUSTOM_PROMPTS.clear()


def test_b2b_consultation_lead_tier_scoring():
    res = client.post(
        "/api/v1/consultations",
        json={
            "topic": "Security & Governance",
            "query": (
                "We need private 389-prompt SST vault deployment, Gemini 4 migration, "
                "and Antigravity SDK 9-tier policy hooks across 12 engineering squads."
            ),
            "contact_email": "vp-eng@acme-enterprise.ai",
            "organization": "Acme Enterprise AI",
            "source_prompt_id": "meta.gem-arch-001",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["lead_tier"] == "enterprise-priority"
    assert body["priority_score"] >= 100
    assert body["source_prompt_id"] == "meta.gem-arch-001"
    assert v1_routes.CONSULTATIONS["c_101"]["id"] == "c_101"


def test_antigravity_sdk_guardian_policy_and_linear_mcp():
    cfg = build_guardian_agent_config(REPO_ROOT)
    assert cfg.model == "gemini-4-hydrogen"
    assert "linear" in cfg.mcp_servers
    assert cfg.mcp_servers["linear"].enabled_tools == LINEAR_ALLOWED_MCP_TOOLS
    assert is_destructive_shell_call({"command": "rm -rf /"}) is True
    assert (
        is_destructive_shell_call({"command": "cat /opt/antigravity/tokens/gh"}) is True
    )
    assert is_destructive_shell_call({"command": "pytest tests/unit/ -v"}) is False


def test_self_heal_ejesse_converges_and_repairs_drift(tmp_path):
    report = self_heal_ejesse.run_recursive_heal(REPO_ROOT, dry_run=True)
    assert report["converged"] is True
    assert report["final_score"] == 100.0

    # Simulate template nonce + private link drift in an isolated temp tree
    sandbox = tmp_path / "ejesse"
    (sandbox / "backend" / "templates").mkdir(parents=True)
    (sandbox / "backend" / "static").mkdir(parents=True)
    shutil.copy2(
        REPO_ROOT / "backend" / "templates" / "index.html",
        sandbox / "backend" / "templates" / "index.html",
    )
    drifted = (sandbox / "backend" / "templates" / "index.html").read_text(
        encoding="utf-8"
    )
    drifted = drifted.replace(' nonce="{{ csp_nonce }}"', "", 1)
    drifted = drifted.replace(
        "https://github.com/hockhocking/mpl-starter",
        "https://github.com/hockhocking/master-prompt-library",
        1,
    )
    (sandbox / "backend" / "templates" / "index.html").write_text(
        drifted, encoding="utf-8"
    )

    actions = self_heal_ejesse.apply_deterministic_heals(sandbox, dry_run=False)
    assert "injected_csp_nonce_into_index_html_scripts" in actions
    assert "rewrote_private_vault_link_to_mpl_starter" in actions


def test_public_cards_html_does_not_embed_private_spreadsheet_url():
    res = client.get("/cards")
    assert res.status_code == 200
    assert "docs.google.com/spreadsheets" not in res.text


def test_consultation_persists_contact_details_without_exposing_them():
    from backend.routes import v1 as v1_routes

    res = client.post(
        "/api/v1/consultations",
        json={
            "topic": "Security",
            "query": "Need a governed prompt vault review for our team please.",
            "context": "Two squads, Q1 timeline",
            "contact_email": "lead@example-enterprise.ai",
            "organization": "Example Enterprise",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert "contact_email" not in body
    assert "organization" not in body
    stored = v1_routes.CONSULTATIONS.get(body["id"])
    assert stored is not None
    assert stored["contact_email"] == "lead@example-enterprise.ai"
    assert stored["organization"] == "Example Enterprise"
    assert stored["context"] == "Two squads, Q1 timeline"
