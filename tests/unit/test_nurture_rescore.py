"""Nurture re-score loop: email-matched repeat briefs add velocity,
crossing >=100 alerts once, no-email leads are unchanged."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.lead_scoring import LeadSignals, score_lead  # noqa: E402
from backend.routes import v1  # noqa: E402

client = TestClient(app)

# Scores 90 cold: brief 25 + org 15 + corp email 20 + high-value topic
# 15 + detailed brief 10 + context 5. A repeat brief within 24h adds
# 10 velocity points and crosses the 100 enterprise gate.
WARM_PAYLOAD = {
    "topic": "Security architecture",
    "query": (
        "We need governed agent workflows with audit trails and policy "
        "controls for our platform team this quarter."
    ),
    "context": "FastAPI services today, board deadline already set.",
    "organization": "Acme",
}


@pytest.fixture(autouse=True)
def _in_memory_only(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _payload(email: str) -> dict:
    return {**WARM_PAYLOAD, "contact_email": email}


def test_repeat_brief_adds_velocity_without_stacking():
    base = dict(WARM_PAYLOAD, contact_email="lead@acme.com")
    cold = score_lead(LeadSignals(**base))
    repeat = score_lead(
        LeadSignals(**base, prior_submissions_24h=1, prior_submissions_30d=1)
    )
    older = score_lead(LeadSignals(**base, prior_submissions_30d=1))
    stacked = score_lead(
        LeadSignals(
            **base, signals_24h=3, prior_submissions_24h=1, prior_submissions_30d=1
        )
    )
    assert cold["priority_score"] == 90
    assert repeat["priority_score"] == 100
    assert older["priority_score"] == 95
    # Velocity is capped: repeat points replace, never stack.
    assert stacked["priority_score"] == 105
    assert any(
        e["rule_id"] == "velocity.repeat_brief" for e in repeat["score_breakdown"]
    )
    assert (
        sum(e["points"] for e in repeat["score_breakdown"])
        == repeat["priority_score"]
    )


def test_crossing_alerts_once_not_every_repeat(monkeypatch):
    alerts = []

    def fake_dispatch(record):
        alerts.append(record["id"])
        return {
            "alert_status": "sent",
            "alert_channels": ["email"],
            "alert_attempts": 1,
            "alerted_at": "2026-12-27T00:00:00Z",
            "alert_detail": "test",
        }

    monkeypatch.setattr(v1, "dispatch_alert", fake_dispatch)
    email = f"nurture-{uuid4().hex[:8]}@acme.com"

    first = client.post("/api/v1/consultations", json=_payload(email)).json()
    assert first["priority_score"] == 90
    assert first["route_band"] == "warm"
    assert first["submission_count"] == 1
    assert first["is_returning_lead"] is False
    assert "re-scored" in first["next_step_cta"]
    assert alerts == []

    # Same lead returns (case-insensitive email match) and crosses.
    second = client.post(
        "/api/v1/consultations", json=_payload(email.upper())
    ).json()
    assert second["priority_score"] == 100
    assert second["route_band"] == "enterprise"
    assert second["submission_count"] == 2
    assert second["is_returning_lead"] is True
    assert second["previous_priority_score"] == 90
    assert second["alert_status"] == "queued"
    assert "contact_email" not in second

    deadline = time.time() + 5
    while not alerts and time.time() < deadline:
        time.sleep(0.05)
    assert alerts == [second["id"]]

    # Third repeat stays enterprise but does not re-alert.
    third = client.post("/api/v1/consultations", json=_payload(email)).json()
    assert third["priority_score"] >= 100
    assert third["submission_count"] == 3
    assert third["alert_status"] == "already_alerted"
    time.sleep(0.2)
    assert alerts == [second["id"]]

    # In-memory fallback parity: history + latest score on stored leads.
    stored_second = v1.CONSULTATIONS[second["id"]]
    assert [e["priority_score"] for e in stored_second["score_history"]] == [
        90,
        100,
        third["priority_score"],
    ]
    stored_first = v1.CONSULTATIONS[first["id"]]
    assert stored_first["latest_priority_score"] == third["priority_score"]
    assert stored_first["latest_route_band"] == "enterprise"
    assert stored_first["submission_count"] == 3
    assert len(stored_first["score_history"]) == 3


def test_no_email_leads_are_unchanged():
    payload = {k: v for k, v in WARM_PAYLOAD.items() if k != "organization"}
    first = client.post("/api/v1/consultations", json=payload).json()
    second = client.post("/api/v1/consultations", json=payload).json()
    assert first["priority_score"] == second["priority_score"]
    assert first["submission_count"] == second["submission_count"] == 1
    assert second["is_returning_lead"] is False
    assert second["previous_priority_score"] is None
