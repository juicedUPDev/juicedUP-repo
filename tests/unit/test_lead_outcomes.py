"""Lead outcome tracking: manual won/lost/override recording.

Admin-only (LEADS_API_KEY), append-only history on the lead record
(plus Neon ``lead_outcomes`` rows when Postgres is configured).
Recording is manual; scoring weights are not auto-tuned from it.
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
from backend.routes import v1  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}


@pytest.fixture(autouse=True)
def _admin_key_and_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _make_lead() -> str:
    email = f"outcome-{uuid4().hex[:8]}@acme.com"
    created = client.post(
        "/api/v1/consultations",
        json={
            "topic": "Security architecture",
            "query": "Governed agent workflows with audit trails please.",
            "organization": "Acme",
            "contact_email": email,
        },
    ).json()
    return created["id"]


def test_outcome_requires_admin_key(monkeypatch):
    lead_id = _make_lead()
    denied = client.post(f"/api/v1/leads/{lead_id}/outcome", json={"status": "won"})
    assert denied.status_code == 401
    monkeypatch.delenv("LEADS_API_KEY", raising=False)
    disabled = client.post(
        f"/api/v1/leads/{lead_id}/outcome",
        json={"status": "won"},
        headers=ADMIN,
    )
    assert disabled.status_code == 503


def test_record_won_then_override_appends_history():
    lead_id = _make_lead()
    won = client.post(
        f"/api/v1/leads/{lead_id}/outcome",
        json={"status": "WON", "note": "Signed sprint", "value_usd": 5000},
        headers=ADMIN,
    )
    assert won.status_code == 200
    body = won.json()
    assert body["outcome_status"] == "won"
    assert body["outcome_value_usd"] == 5000
    assert body["persisted_to"] == ["memory"]
    assert len(body["outcome_history"]) == 1
    assert body["outcome_history"][0]["priority_score"] is not None

    override = client.post(
        f"/api/v1/leads/{lead_id}/outcome",
        json={"status": "override", "note": "Routed enterprise anyway"},
        headers=ADMIN,
    ).json()
    assert override["outcome_status"] == "override"
    assert [e["status"] for e in override["outcome_history"]] == [
        "won",
        "override",
    ]

    read_back = client.get(f"/api/v1/consultations/{lead_id}", headers=ADMIN).json()
    assert read_back["outcome_status"] == "override"
    assert len(read_back["outcome_history"]) == 2


def test_outcome_validation_and_missing_lead():
    lead_id = _make_lead()
    bad = client.post(
        f"/api/v1/leads/{lead_id}/outcome",
        json={"status": "maybe"},
        headers=ADMIN,
    )
    assert bad.status_code == 422
    missing = client.post(
        "/api/v1/leads/c_missing0/outcome",
        json={"status": "lost"},
        headers=ADMIN,
    )
    assert missing.status_code == 404
    malformed = client.post(
        "/api/v1/leads/nope/outcome",
        json={"status": "lost"},
        headers=ADMIN,
    )
    assert malformed.status_code == 400


def test_outcome_summary_counts():
    won_id, lost_id = _make_lead(), _make_lead()
    client.post(
        f"/api/v1/leads/{won_id}/outcome",
        json={"status": "won", "value_usd": 2500},
        headers=ADMIN,
    )
    client.post(
        f"/api/v1/leads/{lost_id}/outcome",
        json={"status": "lost"},
        headers=ADMIN,
    )
    summary = client.get("/api/v1/lead-scoring/outcomes", headers=ADMIN)
    assert summary.status_code == 200
    body = summary.json()
    assert body["counts"]["won"] >= 1
    assert body["counts"]["lost"] >= 1
    assert body["won_value_usd"] >= 2500
    assert body["win_rate"] is not None
    denied = client.get("/api/v1/lead-scoring/outcomes")
    assert denied.status_code == 401


def test_postgres_outcome_row_written_when_configured(monkeypatch):
    lead_id = _make_lead()
    calls = []
    monkeypatch.setenv("DATABASE_URL", "postgres://unused-in-test")
    monkeypatch.setattr(
        v1.lead_store,
        "record_outcome",
        lambda lid, event, fields: calls.append((lid, event, fields)) or True,
    )
    monkeypatch.setattr(v1.lead_store, "get_consultation", lambda lid: None)
    body = client.post(
        f"/api/v1/leads/{lead_id}/outcome",
        json={"status": "lost", "note": "No budget"},
        headers=ADMIN,
    ).json()
    assert "postgres" in body["persisted_to"]
    assert calls and calls[0][0] == lead_id
    assert calls[0][1]["status"] == "lost"
    assert calls[0][2]["outcome_status"] == "lost"


def test_merge_newest_outcome_wins():
    older = {
        "id": "c_x",
        "outcome_status": "won",
        "outcome_at": "2026-12-28T00:00:00Z",
        "outcome_history": [{"status": "won"}],
    }
    newer = {
        "id": "c_x",
        "outcome_status": "lost",
        "outcome_at": "2026-12-28T01:00:00Z",
        "outcome_history": [{"status": "won"}, {"status": "lost"}],
    }
    for copies in ([older, newer], [newer, older]):
        merged = v1._merge_consultation_copies(copies)
        assert merged["outcome_status"] == "lost"
        assert len(merged["outcome_history"]) == 2
