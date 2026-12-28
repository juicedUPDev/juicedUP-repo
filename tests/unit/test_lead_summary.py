"""Admin State-of-the-Union summary: counts only, never PII.

Windows (24h / 7d) break down by tier, route, and quarantine
status; pending queues, outcomes, and delivery statuses aggregate
across scanned leads. The endpoint is fail-closed LEADS_API_KEY.
"""

from __future__ import annotations

import json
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
from backend.lead_summary import build_lead_summary  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}
NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _admin_key_and_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _record(hours_ago, tier, route, **extra):
    record = {
        "id": f"c_{uuid4().hex[:8]}",
        "created_at": (NOW - timedelta(hours=hours_ago)).isoformat(),
        "lead_tier": tier,
        "route_band": route,
        "contact_email": "secret@example.com",
        "organization": "Secret Org",
        "query": "secret query",
    }
    record.update(extra)
    return record


def _records():
    return [
        _record(
            1,
            "enterprise-priority",
            "enterprise",
            alert_status="sent",
            sheets_log_status="logged",
            proposal_draft_status="pending_approval",
            outcome_status="won",
            outcome_value_usd=2500,
        ),
        _record(
            5,
            "quarantine",
            "quarantine",
            quarantine_status="quarantined",
            alert_status="quarantined",
            sheets_log_status="not_configured",
        ),
        _record(
            72,
            "team-growth",
            "warm",
            alert_status="not_required",
            sheets_log_status="failed",
            outcome_status="lost",
        ),
        _record(24 * 30, "self-serve-starter", "self-serve"),
        {"id": "c_bad", "created_at": "not-a-date", "lead_tier": "x"},
    ]


def test_windows_by_tier_route_quarantine():
    summary = build_lead_summary(_records(), now=NOW)
    assert summary["leads_scanned"] == 5
    day = summary["windows"]["last_24h"]
    assert day["total"] == 2
    assert day["by_tier"] == {"enterprise-priority": 1, "quarantine": 1}
    assert day["by_route"] == {"enterprise": 1, "quarantine": 1}
    assert day["by_quarantine_status"] == {"none": 1, "quarantined": 1}
    week = summary["windows"]["last_7d"]
    assert week["total"] == 3
    assert week["by_route"]["warm"] == 1


def test_pending_outcomes_delivery_and_no_pii():
    summary = build_lead_summary(_records(), now=NOW)
    assert summary["pii_included"] is False
    assert summary["pending"] == {
        "quarantine_review": 1,
        "proposal_drafts": 1,
    }
    assert summary["outcomes"]["counts"] == {
        "won": 1,
        "lost": 1,
        "override": 0,
    }
    assert summary["outcomes"]["win_rate"] == 0.5
    assert summary["outcomes"]["won_value_usd"] == 2500.0
    assert summary["delivery"]["alert_status"]["sent"] == 1
    assert summary["delivery"]["sheets_log_status"]["not_configured"] == 1
    blob = json.dumps(summary)
    assert "secret@example.com" not in blob
    assert "Secret Org" not in blob
    assert "secret query" not in blob


def test_empty_summary():
    summary = build_lead_summary([], now=NOW)
    assert summary["leads_scanned"] == 0
    assert summary["windows"]["last_24h"]["total"] == 0
    assert summary["outcomes"]["win_rate"] is None


def test_endpoint_admin_auth():
    assert client.get("/api/v1/lead-scoring/summary").status_code == 401
    ok = client.get("/api/v1/lead-scoring/summary", headers=ADMIN)
    assert ok.status_code == 200
    body = ok.json()
    assert body["pii_included"] is False
    assert "windows" in body and "pending" in body
