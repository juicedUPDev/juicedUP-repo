"""Manual nurture branches: warm queue, draft-only, human decision.

Approve marks a draft approved_to_send and sends nothing;
outbound_sent stays False everywhere.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.lead_nurture import (  # noqa: E402
    apply_nurture_decision,
    branch_for_score,
    build_nurture_queue,
)
from backend.routes import v1  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}
QUEUE = "/api/v1/lead-scoring/nurture-queue"
NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _admin_key(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _record(score=75, age_hours=72, email=None, **extra):
    record = {
        "id": f"c_nurt{uuid4().hex[:8]}",
        "created_at": (NOW - timedelta(hours=age_hours)).isoformat(),
        "contact_email": email or f"lead{uuid4().hex[:6]}@example.com",
        "organization": "Acme",
        "role": "Ops lead",
        "topic": "workflow automation",
        "priority_score": score,
        "route_band": "warm",
        "quarantine_status": "none",
    }
    record.update(extra)
    return record


def test_branch_bands():
    assert branch_for_score(60) == "resource_nudge"
    assert branch_for_score(70) == "resource_plus_checkin"
    assert branch_for_score(85) == "consult_invite"
    assert branch_for_score(99) == "consult_invite"


def test_queue_only_due_undecided_warm_leads():
    records = [
        _record(score=75),
        _record(score=59),
        _record(score=100, route_band="enterprise"),
        _record(score=80, age_hours=12),
        _record(score=80, outcome_status="won"),
        _record(score=80, quarantine_status="quarantined"),
        _record(score=80, nurture_status="rejected"),
    ]
    queue = build_nurture_queue(records, now=NOW, generated_at=NOW.isoformat())
    assert queue["total_due"] == 1
    entry = queue["data"][0]
    assert entry["priority_score"] == 75
    assert entry["draft"]["branch"] == "resource_plus_checkin"
    assert entry["draft"]["status"] == "pending_approval"
    assert entry["draft"]["outbound_sent"] is False
    assert queue["outbound_sent"] is False
    assert queue["human_approval_required"] is True


def test_queue_newest_brief_per_email_wins():
    older = _record(score=90, age_hours=96, email="same@example.com")
    newer = _record(score=65, age_hours=72, email="same@example.com")
    queue = build_nurture_queue([older, newer], now=NOW, generated_at=NOW.isoformat())
    assert queue["total_due"] == 1
    assert queue["data"][0]["lead_id"] == newer["id"]


def test_decision_approve_marks_only_and_reject_closes():
    record = _record(score=90)
    fields = apply_nurture_decision(
        record, "approve", "send Monday", NOW.isoformat(), NOW
    )
    assert fields["nurture_status"] == "approved_to_send"
    assert fields["nurture_draft"]["branch"] == "consult_invite"
    assert fields["outbound_sent"] is False
    with pytest.raises(ValueError):
        apply_nurture_decision(
            {**record, **fields}, "reject", None, NOW.isoformat(), NOW
        )
    with pytest.raises(ValueError):
        apply_nurture_decision(
            _record(score=40), "approve", None, NOW.isoformat(), NOW
        )


def _seed(record):
    v1.CONSULTATIONS[record["id"]] = record
    return record["id"]


def test_queue_endpoint_requires_admin(monkeypatch):
    assert client.get(QUEUE).status_code == 401
    monkeypatch.delenv("LEADS_API_KEY", raising=False)
    assert client.get(QUEUE, headers=ADMIN).status_code == 503


def test_queue_and_decision_endpoints(monkeypatch):
    # Seed relative to real now so the endpoint's clock sees it due.
    created = datetime.now(timezone.utc) - timedelta(hours=72)
    lead_id = _seed(_record(score=88, created_at=created.isoformat()))
    body = client.get(QUEUE, headers=ADMIN).json()
    mine = [e for e in body["data"] if e["lead_id"] == lead_id]
    assert len(mine) == 1
    assert mine[0]["draft"]["outbound_sent"] is False

    response = client.post(
        f"/api/v1/leads/{lead_id}/nurture-decision",
        json={"decision": "approve", "note": "manual send"},
        headers=ADMIN,
    )
    assert response.status_code == 200
    decided = response.json()
    assert decided["nurture_status"] == "approved_to_send"
    assert decided["outbound_sent"] is False
    assert v1.CONSULTATIONS[lead_id]["nurture_status"] == "approved_to_send"
    # Decided lead leaves the queue; second decision conflicts.
    body = client.get(QUEUE, headers=ADMIN).json()
    assert lead_id not in [e["lead_id"] for e in body["data"]]
    again = client.post(
        f"/api/v1/leads/{lead_id}/nurture-decision",
        json={"decision": "reject"},
        headers=ADMIN,
    )
    assert again.status_code == 409


def test_decision_unknown_lead_404_and_bad_decision_422():
    missing = client.post(
        "/api/v1/leads/c_missing0/nurture-decision",
        json={"decision": "approve"},
        headers=ADMIN,
    )
    assert missing.status_code == 404
    lead_id = _seed(_record())
    bad = client.post(
        f"/api/v1/leads/{lead_id}/nurture-decision",
        json={"decision": "send"},
        headers=ADMIN,
    )
    assert bad.status_code == 422
