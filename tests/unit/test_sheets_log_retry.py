"""Admin Sheets-log retry: failed/queued leads, idempotent, fail-closed.

Sheets logging itself is not live (webhook 401, no row verified);
this covers the repo-side resilience only, with the append mocked.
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
RETRY = "/api/v1/lead-scoring/sheets-log/retry"


@pytest.fixture(autouse=True)
def _admin_key_and_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _seed_lead(sheets_status: str, attempts: int = 1) -> str:
    lead_id = f"c_retry{uuid4().hex[:8]}"
    failed = sheets_status == "failed"
    error = "RuntimeError: Sheets webhook HTTP 401" if failed else None
    v1.CONSULTATIONS[lead_id] = {
        "id": lead_id,
        "created_at": "2026-12-31T12:00:00+00:00",
        "contact_email": "lead@example.com",
        "organization": "Acme",
        "priority_score": 105,
        "lead_tier": "enterprise-priority",
        "route_band": "enterprise",
        "route_url": "/consult",
        "mode": "reference-memory",
        "alert_status": "queued",
        "sheets_log_status": sheets_status,
        "sheets_log_error": error,
        "sheets_log_attempts": attempts,
        "sheets_log_attempted_at": "2026-12-31T12:01:00+00:00",
        "sheets_log_idempotency_key": f"sheets-log:{lead_id}",
    }
    return lead_id


def _fake_outcome(status):
    def fake(record):
        error = None if status == "sent" else "RuntimeError: webhook HTTP 401"
        return {
            "sheets_log_status": status,
            "sheets_log_error": error,
            "sheets_log_attempts": int(record.get("sheets_log_attempts") or 0) + 1,
            "sheets_log_attempted_at": "2026-12-31T12:05:00+00:00",
            "sheets_log_idempotency_key": f"sheets-log:{record['id']}",
        }

    return fake


def test_retry_requires_admin_key(monkeypatch):
    assert client.post(RETRY).status_code == 401
    monkeypatch.delenv("LEADS_API_KEY", raising=False)
    assert client.post(RETRY, headers=ADMIN).status_code == 503


def test_retry_failed_lead_persists_sent_outcome(monkeypatch):
    lead_id = _seed_lead("failed", attempts=2)
    monkeypatch.setattr(v1, "append_lead_to_sheet", _fake_outcome("sent"))
    response = client.post(RETRY, params={"lead_id": lead_id}, headers=ADMIN)
    assert response.status_code == 200
    body = response.json()
    assert body["attempted"] == 1
    assert body["sent"] == 1
    entry = body["data"][0]
    assert entry["previous_status"] == "failed"
    assert entry["sheets_log_status"] == "sent"
    assert entry["sheets_log_attempts"] == 3
    assert entry["sheets_log_idempotency_key"] == f"sheets-log:{lead_id}"
    assert "lead@example.com" not in response.text
    stored = v1.CONSULTATIONS[lead_id]
    assert stored["sheets_log_status"] == "sent"
    assert stored["sheets_log_error"] is None
    assert stored["sheets_log_attempts"] == 3


def test_retry_still_failing_persists_error(monkeypatch):
    lead_id = _seed_lead("queued", attempts=0)
    monkeypatch.setattr(v1, "append_lead_to_sheet", _fake_outcome("failed"))
    body = client.post(RETRY, params={"lead_id": lead_id}, headers=ADMIN).json()
    assert body["failed"] == 1
    stored = v1.CONSULTATIONS[lead_id]
    assert stored["sheets_log_status"] == "failed"
    assert "401" in stored["sheets_log_error"]
    assert stored["sheets_log_attempts"] == 1


def test_retry_skips_already_sent_lead(monkeypatch):
    lead_id = _seed_lead("sent")
    calls = []
    monkeypatch.setattr(v1, "append_lead_to_sheet", lambda r: calls.append(r))
    body = client.post(RETRY, params={"lead_id": lead_id}, headers=ADMIN).json()
    assert body["attempted"] == 0
    assert body["skipped"] == 1
    assert calls == []


def test_retry_unknown_lead_404():
    response = client.post(RETRY, params={"lead_id": "c_missing"}, headers=ADMIN)
    assert response.status_code == 404
