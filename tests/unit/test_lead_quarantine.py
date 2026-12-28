"""Quarantine / human review: risk signals hold leads, no alerts.

Disposable email, missing org+role, or repeat spam velocity route
to the quarantine tier; admin approve restores the pre-quarantine
route (and enterprise alert), reject keeps it held.
"""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.lead_scoring import LeadSignals, quarantine_reasons  # noqa: E402
from backend.routes import v1  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}


@pytest.fixture(autouse=True)
def _admin_key_and_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _post(**overrides):
    payload = {
        "topic": "Security architecture",
        "query": "Governed agent workflows with audit trails please.",
        "organization": "Acme",
        "role": "CTO",
        "contact_email": f"q-{uuid4().hex[:8]}@acme.com",
    }
    payload.update(overrides)
    return client.post("/api/v1/consultations", json=payload).json()


def test_quarantine_reasons_pure():
    assert quarantine_reasons(
        LeadSignals(
            query="x", contact_email="a@mailinator.com", organization="Acme", role="CTO"
        )
    ) == ["disposable_email"]
    assert quarantine_reasons(LeadSignals(query="x", contact_email="a@acme.com")) == [
        "missing_org_and_role"
    ]
    assert quarantine_reasons(
        LeadSignals(
            query="x",
            contact_email="a@acme.com",
            organization="Acme",
            prior_submissions_24h=3,
        )
    ) == ["repeat_spam_velocity"]
    assert (
        quarantine_reasons(
            LeadSignals(
                query="x",
                contact_email="a@acme.com",
                organization="Acme",
                prior_submissions_24h=2,
            )
        )
        == []
    )


def test_disposable_lead_quarantined_no_alert():
    body = _post(contact_email=f"spam-{uuid4().hex[:6]}@mailinator.com")
    assert body["lead_tier"] == "quarantine"
    assert body["route_band"] == "quarantine"
    assert body["escalation_queue"] == "human-review"
    assert body["quarantine_status"] == "quarantined"
    assert body["quarantine_reasons"] == ["disposable_email"]
    assert body["alert_status"] == "quarantined"
    assert body["proposal_draft_allowed"] is False
    assert body["pre_quarantine_route"]["route_band"] in (
        "enterprise",
        "warm",
        "self-serve",
    )


def test_missing_org_and_role_quarantined():
    body = _post(organization=None, role=None)
    assert body["quarantine_status"] == "quarantined"
    assert "missing_org_and_role" in body["quarantine_reasons"]


def test_normal_lead_not_quarantined():
    body = _post()
    assert body["quarantine_status"] == "none"
    assert body["quarantine_reasons"] == []


def test_review_requires_admin_and_quarantine():
    body = _post(contact_email=f"s-{uuid4().hex[:6]}@yopmail.com")
    denied = client.post(
        f"/api/v1/leads/{body['id']}/review", json={"decision": "approve"}
    )
    assert denied.status_code == 401
    normal = _post()
    conflict = client.post(
        f"/api/v1/leads/{normal['id']}/review",
        json={"decision": "approve"},
        headers=ADMIN,
    )
    assert conflict.status_code == 409
    missing = client.post(
        "/api/v1/leads/c_missing0/review", json={"decision": "reject"}, headers=ADMIN
    )
    assert missing.status_code == 404
    bad = client.post(
        f"/api/v1/leads/{body['id']}/review", json={"decision": "maybe"}, headers=ADMIN
    )
    assert bad.status_code == 422


def test_approve_restores_route_and_reject_keeps_quarantine():
    held = _post(organization=None, role=None)
    queue = client.get("/api/v1/lead-scoring/quarantine", headers=ADMIN).json()
    assert held["id"] in [row["lead_id"] for row in queue["data"]]

    approved = client.post(
        f"/api/v1/leads/{held['id']}/review",
        json={"decision": "approve", "note": "Real buyer"},
        headers=ADMIN,
    ).json()
    assert approved["quarantine_status"] == "approved"
    assert approved["route_band"] == held["pre_quarantine_route"]["route_band"]
    assert approved["persisted_to"] == ["memory"]
    read_back = client.get(f"/api/v1/consultations/{held['id']}", headers=ADMIN).json()
    assert read_back["quarantine_status"] == "approved"
    assert read_back["review_decision"] == "approve"

    held2 = _post(contact_email=f"s-{uuid4().hex[:6]}@tempmail.com")
    rejected = client.post(
        f"/api/v1/leads/{held2['id']}/review",
        json={"decision": "reject"},
        headers=ADMIN,
    ).json()
    assert rejected["quarantine_status"] == "rejected"
    assert rejected["route_band"] == "quarantine"
    assert rejected["alert_status"] == "quarantined"


def test_approve_enterprise_fires_alert(monkeypatch):
    sent = []
    monkeypatch.setattr(
        v1, "_dispatch_enterprise_alert", lambda record: sent.append(record["id"])
    )
    # Enterprise score but no org/role -> quarantined, alert held.
    body = _post(
        organization=None,
        role=None,
        company_size="1000+",
        timeline="immediate",
        signals_24h=3,
        estimated_value_usd=45000,
        estimated_delivery_cost_usd=10000,
        context="enterprise company-wide private deployment rollout "
        "policy compliance audit governance for teams",
        query="Enterprise agent workflow architecture and security "
        "governance rollout across departments please help now.",
    )
    assert body["priority_score"] >= 100
    assert body["quarantine_status"] == "quarantined"
    assert body["alert_status"] == "quarantined"
    assert sent == []
    approved = client.post(
        f"/api/v1/leads/{body['id']}/review",
        json={"decision": "approve"},
        headers=ADMIN,
    ).json()
    assert approved["route_band"] == "enterprise"
    assert approved["alert_status"] == "queued"
    assert sent == [body["id"]]


def test_merge_newest_review_wins():
    older = {
        "id": "c_x",
        "quarantine_status": "quarantined",
        "route_band": "quarantine",
        "reviewed_at": "",
    }
    newer = {
        "id": "c_x",
        "quarantine_status": "approved",
        "route_band": "enterprise",
        "reviewed_at": "2026-12-28T03:30:00Z",
        "review_decision": "approve",
        "alert_status": "queued",
    }
    for copies in ([older, newer], [newer, older]):
        merged = v1._merge_consultation_copies(copies)
        assert merged["quarantine_status"] == "approved"
        assert merged["route_band"] == "enterprise"
