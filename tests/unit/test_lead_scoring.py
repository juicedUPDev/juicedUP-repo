"""Lead-scoring router v1: canon thresholds, explainability, gate, privacy."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.lead_scoring import LeadSignals, score_lead  # noqa: E402

client = TestClient(app)

ENTERPRISE_PAYLOAD = {
    "topic": "Security & Governance",
    "query": (
        "We need private 389-prompt SST vault deployment, Gemini 4 migration, "
        "and Antigravity SDK 9-tier policy hooks across 12 engineering squads."
    ),
    "contact_email": "vp-eng@acme-enterprise.ai",
    "organization": "Acme Enterprise AI",
    "source_prompt_id": "meta.gem-arch-001",
}


def test_enterprise_gate_is_100_not_80():
    result = score_lead(LeadSignals(**ENTERPRISE_PAYLOAD))
    assert result["priority_score"] >= 100
    assert result["lead_tier"] == "enterprise-priority"
    assert result["route_track"] == "enterprise-b2b"
    assert result["route_url"] == "/consult"
    assert result["escalation_queue"] == "b2b-escalation"
    assert result["enterprise_threshold"] == 100


def test_weak_lead_routes_to_developer_resources():
    result = score_lead(
        LeadSignals(
            topic="performance",
            query="Optimize prompt latency",
            organization="Acme",
        )
    )
    assert result["priority_score"] < 60
    assert result["route_track"] == "developer"
    assert result["route_url"] == "/hustlehack/resources"
    assert result["escalation_queue"] == "none"


def test_warm_band_is_developer_track_with_morning_priority():
    result = score_lead(
        LeadSignals(
            topic="general",
            query="Need help with our prompt workflows please, soon.",
            contact_email="lead@acme.com",
            organization="Acme",
        )
    )
    assert 60 <= result["priority_score"] < 100
    assert result["route_band"] == "warm"
    assert result["route_url"] == "/hustlehack/resources"
    assert result["escalation_queue"] == "morning-priority"


def test_breakdown_sums_to_score_and_is_explainable():
    result = score_lead(
        LeadSignals(
            topic="B2B Lead Scoring",
            query="Private enterprise deployment across sales teams with policy audit.",
            context="Three departments on FastAPI today, board deadline set.",
            contact_email="cto@bigco.example",
            organization="BigCo",
            role="CTO",
            company_size="1000+",
            timeline="immediate",
            signals_24h=3,
        )
    )
    assert (
        sum(e["points"] for e in result["score_breakdown"]) == result["priority_score"]
    )
    assert all(e["rule_id"] and e["explanation"] for e in result["score_breakdown"])
    assert result["scoring_version"] == "lead-scoring-v1"


def test_disposable_email_is_penalized_and_floored():
    result = score_lead(
        LeadSignals(
            topic="general",
            query="hi there need stuff",
            contact_email="x@mailinator.com",
        )
    )
    assert result["priority_score"] == 0
    assert any(
        e["rule_id"] == "risk.disposable_email" for e in result["score_breakdown"]
    )


def test_multiplier_gate_controls_proposal_drafts_only():
    base = dict(ENTERPRISE_PAYLOAD)
    passed = score_lead(
        LeadSignals(
            **base, estimated_value_usd=45000, estimated_delivery_cost_usd=10000
        )
    )
    assert passed["value_multiplier"] == 4.5
    assert passed["multiplier_gate"] == "passed"
    assert passed["proposal_draft_allowed"] is True
    # Zero-trust: even a passed gate never authorizes sending.
    assert passed["approval_required_for_outbound"] is True

    failed = score_lead(
        LeadSignals(
            **base, estimated_value_usd=20000, estimated_delivery_cost_usd=10000
        )
    )
    assert failed["multiplier_gate"] == "failed"
    assert failed["proposal_draft_allowed"] is False

    unknown = score_lead(LeadSignals(**base))
    assert unknown["multiplier_gate"] == "not_evaluated"
    assert unknown["proposal_draft_allowed"] is False


def test_rules_endpoint_is_public_and_pii_free():
    res = client.get("/api/v1/lead-scoring/rules")
    assert res.status_code == 200
    body = res.json()
    assert body["enterprise_threshold"] == 100
    assert body["multiplier_gate_threshold"] == 4.5
    assert {r["url"] for r in body["routes"]} == {
        "/consult",
        "/hustlehack/resources",
    }


def test_create_returns_route_without_contact_details():
    res = client.post("/api/v1/consultations", json=ENTERPRISE_PAYLOAD)
    assert res.status_code == 201
    body = res.json()
    assert body["priority_score"] >= 100
    assert body["route_url"] == "/consult"
    assert body["score_breakdown"]
    assert "contact_email" not in body
    assert "organization" not in body
    assert "role" not in body


def test_lead_readback_fails_closed_without_admin_key(monkeypatch):
    monkeypatch.delenv("LEADS_API_KEY", raising=False)
    assert client.get("/api/v1/consultations").status_code == 503
    assert client.get("/api/v1/consultations/c_101").status_code == 503

    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")
    assert client.get("/api/v1/consultations").status_code == 401
    assert (
        client.get("/api/v1/consultations", headers={"X-API-Key": "wrong"}).status_code
        == 401
    )
    ok = client.get("/api/v1/consultations", headers={"X-API-Key": "test-leads-key"})
    assert ok.status_code == 200
    assert "data" in ok.json()


def test_idempotency_key_dedupes_and_conflicts_on_new_payload():
    headers = {"Idempotency-Key": "lead-scoring-test-key-1"}
    payload = {"topic": "general", "query": "Idempotent intake check please"}
    first = client.post("/api/v1/consultations", json=payload, headers=headers)
    second = client.post("/api/v1/consultations", json=payload, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    conflict = client.post(
        "/api/v1/consultations",
        json={"topic": "general", "query": "A different brief entirely here"},
        headers=headers,
    )
    assert conflict.status_code == 409


def test_optional_signals_are_bounded():
    res = client.post(
        "/api/v1/consultations",
        json={"query": "Bounded signals check", "signals_24h": 999},
    )
    assert res.status_code == 422
