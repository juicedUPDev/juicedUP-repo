"""Proposal draft approval loop: draft-only, zero-trust, never sent.

>=100-pt enterprise leads clearing the 4.50x multiplier gate get a
versioned ``proposal_draft`` record; admin approve/revise/reject
drives it. Approve only marks ``approved_to_send`` -- no outbound
send exists in this code path.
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
from backend.lead_proposals import (  # noqa: E402
    apply_draft_decision,
    build_proposal_draft,
    draft_eligible,
)
from backend.routes import v1  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}


@pytest.fixture(autouse=True)
def _admin_key_and_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")
    # Enterprise intake would otherwise fire a real alert thread.
    monkeypatch.setattr(v1, "_dispatch_enterprise_alert", lambda record: None)


def _enterprise_lead(**overrides):
    payload = {
        "topic": "Security & Governance",
        "query": (
            "We need private 389-prompt SST vault deployment, Gemini 4 "
            "migration, and Antigravity SDK 9-tier policy hooks across "
            "12 engineering squads."
        ),
        "contact_email": f"vp-{uuid4().hex[:8]}@acme-enterprise.ai",
        "organization": "Acme Enterprise AI",
        "role": "VP Engineering",
        "source_prompt_id": "meta.gem-arch-001",
        "estimated_value_usd": 45000,
        "estimated_delivery_cost_usd": 10000,
    }
    payload.update(overrides)
    return client.post("/api/v1/consultations", json=payload).json()


def test_draft_eligibility_gates():
    base = {
        "priority_score": 120,
        "route_band": "enterprise",
        "value_multiplier": 4.5,
        "proposal_draft_allowed": True,
        "quarantine_status": "none",
    }
    assert draft_eligible(base)
    assert not draft_eligible({**base, "priority_score": 99})
    assert not draft_eligible({**base, "value_multiplier": 4.49})
    assert not draft_eligible({**base, "value_multiplier": None})
    assert not draft_eligible({**base, "route_band": "warm"})
    assert not draft_eligible({**base, "quarantine_status": "quarantined"})
    # Quarantine-approved: raw gates speak despite the scorer flag.
    assert draft_eligible(
        {
            **base,
            "proposal_draft_allowed": False,
            "quarantine_status": "approved",
        }
    )


def test_draft_state_machine_pure():
    record = {"organization": "Acme", "topic": "Governance", "query": "Help."}
    draft = build_proposal_draft(record, "2026-12-28T00:00:00Z")
    assert draft["status"] == "pending_approval"
    assert draft["version"] == 1
    assert draft["outbound_sent"] is False
    with pytest.raises(ValueError):
        apply_draft_decision(
            record, draft, "revise", None, "2026-12-28T01:00:00Z"
        )
    revised = apply_draft_decision(
        record, draft, "revise", "Shorter.", "2026-12-28T01:00:00Z"
    )
    assert revised["version"] == 2
    assert revised["status"] == "pending_approval"
    assert "Shorter." in revised["body"]
    assert [v["version"] for v in revised["versions"]] == [1, 2]
    approved = apply_draft_decision(
        record, revised, "approve", "Ship it", "2026-12-28T02:00:00Z"
    )
    assert approved["status"] == "approved_to_send"
    assert approved["outbound_sent"] is False
    with pytest.raises(ValueError):
        apply_draft_decision(
            record, approved, "reject", None, "2026-12-28T03:00:00Z"
        )


def test_enterprise_lead_gets_draft_and_approve_never_sends():
    lead = _enterprise_lead()
    assert lead["priority_score"] >= 100
    assert lead["proposal_draft_allowed"] is True
    assert lead["proposal_draft_status"] == "pending_approval"
    assert lead["proposal_draft_version"] == 1

    denied = client.get(f"/api/v1/leads/{lead['id']}/proposal-draft")
    assert denied.status_code == 401
    read = client.get(
        f"/api/v1/leads/{lead['id']}/proposal-draft", headers=ADMIN
    )
    assert read.status_code == 200
    draft = read.json()["proposal_draft"]
    assert draft["status"] == "pending_approval"
    assert "Acme Enterprise AI" in draft["body"]
    assert "not sent" in draft["body"]

    approved = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "approve", "note": "Send manually"},
        headers=ADMIN,
    )
    assert approved.status_code == 200
    body = approved.json()
    assert body["proposal_draft_status"] == "approved_to_send"
    assert body["outbound_sent"] is False
    assert body["proposal_draft"]["outbound_sent"] is False
    assert body["persisted_to"] == ["memory"]

    again = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "approve"},
        headers=ADMIN,
    )
    assert again.status_code == 409


def test_revise_regenerates_version_and_reject_then_revise():
    lead = _enterprise_lead()
    no_note = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "revise"},
        headers=ADMIN,
    )
    assert no_note.status_code == 422
    revised = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "revise", "note": "Lead with audit."},
        headers=ADMIN,
    ).json()
    assert revised["proposal_draft_version"] == 2
    assert revised["proposal_draft_status"] == "pending_approval"
    assert "Lead with audit." in revised["proposal_draft"]["body"]
    assert len(revised["proposal_draft"]["versions"]) == 2
    assert [h["action"] for h in revised["proposal_draft"]["history"]] == [
        "created",
        "revise",
    ]

    rejected = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "reject", "note": "Wrong fit"},
        headers=ADMIN,
    ).json()
    assert rejected["proposal_draft_status"] == "rejected"
    revived = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "revise", "note": "New angle."},
        headers=ADMIN,
    ).json()
    assert revived["proposal_draft_status"] == "pending_approval"
    assert revived["proposal_draft_version"] == 3


def test_below_gate_lead_has_no_draft():
    lead = _enterprise_lead(
        estimated_value_usd=20000, estimated_delivery_cost_usd=10000
    )
    assert lead["multiplier_gate"] == "failed"
    assert lead["proposal_draft_status"] is None
    read = client.get(
        f"/api/v1/leads/{lead['id']}/proposal-draft", headers=ADMIN
    )
    assert read.status_code == 404
    missing = client.get("/api/v1/leads/c_missing0/proposal-draft", headers=ADMIN)
    assert missing.status_code == 404
    bad = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "send"},
        headers=ADMIN,
    )
    assert bad.status_code == 422


def test_quarantine_approve_creates_draft(monkeypatch):
    sent = []
    monkeypatch.setattr(
        v1, "_dispatch_enterprise_alert", lambda record: sent.append(record["id"])
    )
    lead = _enterprise_lead(organization=None, role=None)
    assert lead["quarantine_status"] == "quarantined"
    assert lead["proposal_draft_status"] is None
    approved = client.post(
        f"/api/v1/leads/{lead['id']}/review",
        json={"decision": "approve"},
        headers=ADMIN,
    )
    assert approved.status_code == 200
    read = client.get(
        f"/api/v1/leads/{lead['id']}/proposal-draft", headers=ADMIN
    )
    assert read.status_code == 200
    assert read.json()["proposal_draft_status"] == "pending_approval"


def test_postgres_draft_event_written_when_configured(monkeypatch):
    lead = _enterprise_lead()
    calls = []
    monkeypatch.setenv("DATABASE_URL", "postgres://unused-in-test")
    monkeypatch.setattr(
        v1.lead_store,
        "record_proposal_event",
        lambda lid, event, fields: calls.append((lid, event, fields)) or True,
    )
    monkeypatch.setattr(v1.lead_store, "get_consultation", lambda lid: None)
    body = client.post(
        f"/api/v1/leads/{lead['id']}/proposal-draft/decision",
        json={"decision": "reject", "note": "No budget"},
        headers=ADMIN,
    ).json()
    assert "postgres" in body["persisted_to"]
    assert calls and calls[0][0] == lead["id"]
    assert calls[0][1]["action"] == "reject"
    assert calls[0][1]["outbound_sent"] is False
    assert calls[0][2]["proposal_draft_status"] == "rejected"


def test_merge_newest_draft_wins():
    older = {
        "id": "c_x",
        "proposal_draft_status": "pending_approval",
        "proposal_draft_version": 1,
        "proposal_draft_updated_at": "2026-12-28T00:00:00Z",
        "proposal_draft": {"version": 1},
    }
    newer = {
        "id": "c_x",
        "proposal_draft_status": "approved_to_send",
        "proposal_draft_version": 2,
        "proposal_draft_updated_at": "2026-12-28T01:00:00Z",
        "proposal_draft": {"version": 2},
    }
    for copies in ([older, newer], [newer, older]):
        merged = v1._merge_consultation_copies(copies)
        assert merged["proposal_draft_status"] == "approved_to_send"
        assert merged["proposal_draft"]["version"] == 2
