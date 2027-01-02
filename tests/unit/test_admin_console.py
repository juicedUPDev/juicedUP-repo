"""Admin console summary: governed queues, counts only, fail-closed."""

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

from backend.admin_console import build_admin_console_summary  # noqa: E402
from backend.app import app  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}
NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _admin_key_and_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _record(hours_ago, score, **extra):
    record = {
        "id": f"c_{uuid4().hex[:8]}",
        "created_at": (NOW - timedelta(hours=hours_ago)).isoformat(),
        "priority_score": score,
        "lead_tier": "warm",
        "route_band": "warm",
        "contact_email": "secret@example.com",
        "organization": "Secret Org",
        "topic": "secret topic",
        "query": "secret query",
    }
    record.update(extra)
    return record


def _records():
    return [
        _record(
            72,
            80,
            contact_email="warm@example.com",
            sheets_log_status="failed",
        ),
        _record(
            5,
            40,
            contact_email="held@example.com",
            quarantine_status="quarantined",
            sheets_log_status="queued",
        ),
        _record(
            2,
            120,
            contact_email="ent@example.com",
            proposal_draft_status="pending_approval",
            sheets_log_status="logged",
        ),
    ]


def test_queues_counts_and_no_pii():
    body = build_admin_console_summary(
        _records(), now=NOW, mcp_tool_names=["prompt_count", "prompt_search"]
    )
    assert body["pii_included"] is False
    assert body["queues"] == {
        "quarantine_review": 1,
        "nurture_due": 1,
        "proposal_drafts_pending": 1,
        "learn_proposals_pending": 0,
    }
    assert body["sheets_log"]["failed"] == 1
    assert body["sheets_log"]["queued"] == 1
    assert body["sheets_log"]["retryable"] == 2
    assert body["sheets_log"]["logging_verified_live"] is False
    assert body["canvas_gate"]["publishable"] is False
    assert body["canvas_gate"]["video_renderer"] == "planned"
    assert body["mcp"]["mode"] == "read_only"
    assert body["mcp"]["tool_count"] == 2
    assert body["learn"]["auto_tuning"] is False
    assert body["nurture"]["outbound_sent"] is False
    assert len(body["next_actions"]) == 4
    blob = json.dumps(body)
    for secret in ("secret@example.com", "Secret Org", "secret topic"):
        assert secret not in blob


def test_empty_console():
    body = build_admin_console_summary([], now=NOW)
    assert body["leads_scanned"] == 0
    assert body["queues"]["nurture_due"] == 0
    assert body["next_actions"] == []
    assert body["mcp"]["tools"] == []


def test_endpoint_admin_auth_and_shape():
    assert client.get("/api/v1/admin/console-summary").status_code == 401
    ok = client.get("/api/v1/admin/console-summary", headers=ADMIN)
    assert ok.status_code == 200
    body = ok.json()
    assert body["pii_included"] is False
    assert set(body["queues"]) == {
        "quarantine_review",
        "nurture_due",
        "proposal_drafts_pending",
        "learn_proposals_pending",
    }
    assert body["canvas_gate"]["publishable"] is False
    assert body["mcp"]["tool_count"] >= 4


def test_endpoint_fail_closed_without_key(monkeypatch):
    monkeypatch.delenv("LEADS_API_KEY", raising=False)
    resp = client.get("/api/v1/admin/console-summary", headers=ADMIN)
    assert resp.status_code == 503


def test_logging_verified_live_is_operator_setting(monkeypatch):
    monkeypatch.setenv("SHEETS_LOGGING_VERIFIED_LIVE", "true")
    body = build_admin_console_summary([], now=NOW)
    assert body["sheets_log"]["logging_verified_live"] is True
    monkeypatch.delenv("SHEETS_LOGGING_VERIFIED_LIVE")
    body = build_admin_console_summary([{"sheets_log_status": "sent"}], now=NOW)
    # A 2xx "sent" alone never flips the flag.
    assert body["sheets_log"]["logging_verified_live"] is False
