"""Learn feedback v1: report-only outcome aggregation.

Outcomes aggregate by tier / score band / route with override rate
and suggested weight adjustments. Nothing auto-tunes: every report
and suggestion says so, and suggestions need minimum samples.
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
from backend.lead_learn import build_learn_report, score_band  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}


@pytest.fixture(autouse=True)
def _admin_key_and_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _record(score, tier, route, outcome=None, value=None, history=None):
    return {
        "id": f"c_{uuid4().hex[:8]}",
        "priority_score": score,
        "lead_tier": tier,
        "route_band": route,
        "outcome_status": outcome,
        "outcome_value_usd": value,
        "outcome_history": history or [],
    }


def test_score_band_canon_edges():
    assert score_band(0) == "0-59"
    assert score_band(59) == "0-59"
    assert score_band(60) == "60-99"
    assert score_band(99) == "60-99"
    assert score_band(100) == "100-149"
    assert score_band(149) == "100-149"
    assert score_band(150) == "150+"
    assert score_band(None) == "unknown"
    assert score_band("x") == "unknown"


def test_report_aggregates_by_tier_band_route():
    records = [
        _record(120, "enterprise-priority", "enterprise", "won", 2500),
        _record(110, "enterprise-priority", "enterprise", "lost"),
        _record(75, "team-growth", "warm", "won", 500),
        _record(30, "self-serve-starter", "self-serve", "override"),
        _record(20, "self-serve-starter", "self-serve"),
    ]
    report = build_learn_report(records, generated_at="2026-12-28T00:00:00Z")
    assert report["mode"] == "report_only"
    assert report["auto_tuning"] is False
    assert report["leads_scanned"] == 5
    totals = report["totals"]
    assert totals["with_outcome"] == 4
    assert totals["won"] == 2 and totals["lost"] == 1
    assert totals["override"] == 1 and totals["decided"] == 3
    assert totals["win_rate"] == round(2 / 3, 4)
    assert report["override_rate"] == 0.25
    assert totals["won_value_usd"] == 3000.0
    assert report["by_route"]["enterprise"]["win_rate"] == 0.5
    assert report["by_score_band"]["60-99"]["won"] == 1
    assert report["by_tier"]["self-serve-starter"]["leads"] == 2
    # Too few decided leads: only the collect-more suggestion.
    assert [s["id"] for s in report["suggestions"]] == ["collect_more_outcomes"]
    assert report["suggestions"][0]["auto_applied"] is False


def test_latest_outcome_only_and_override_events():
    history = [
        {"status": "won"},
        {"status": "override"},
        {"status": "override"},
    ]
    report = build_learn_report(
        [_record(120, "enterprise-priority", "enterprise", "override", history=history)]
    )
    assert report["totals"]["won"] == 0
    assert report["totals"]["override"] == 1
    assert report["override_events_total"] == 2


def test_suggestions_fire_with_enough_samples():
    records = []
    # Enterprise: 1 won / 5 lost -> low win rate suggestion.
    records.append(_record(120, "enterprise-priority", "enterprise", "won", 2500))
    records += [
        _record(115, "enterprise-priority", "enterprise", "lost") for _ in range(5)
    ]
    # Warm band closes well -> lower-band suggestion.
    records += [_record(80, "team-growth", "warm", "won", 500) for _ in range(4)]
    records.append(_record(70, "team-growth", "warm", "lost"))
    # Overrides push the override rate over 30%.
    records += [
        _record(40, "self-serve-starter", "self-serve", "override") for _ in range(6)
    ]
    report = build_learn_report(records)
    ids = {s["id"] for s in report["suggestions"]}
    assert "collect_more_outcomes" not in ids
    assert "enterprise_win_rate_low" in ids
    assert "lower_band_win_rate_high" in ids
    assert "override_rate_high" in ids
    assert all(s["auto_applied"] is False for s in report["suggestions"])


def test_empty_report_is_honest():
    report = build_learn_report([])
    assert report["leads_scanned"] == 0
    assert report["totals"]["win_rate"] is None
    assert report["override_rate"] is None
    assert report["by_tier"] == {}
    assert report["suggestions"][0]["id"] == "collect_more_outcomes"


def test_learn_report_endpoint_requires_admin():
    denied = client.get("/api/v1/lead-scoring/learn-report")
    assert denied.status_code == 401
    ok = client.get("/api/v1/lead-scoring/learn-report", headers=ADMIN)
    assert ok.status_code == 200
    body = ok.json()
    assert body["mode"] == "report_only"
    assert body["auto_tuning"] is False
    assert "by_tier" in body and "by_score_band" in body
    assert "by_route" in body and "suggestions" in body


def test_learn_report_reflects_recorded_outcome():
    lead = client.post(
        "/api/v1/consultations",
        json={
            "topic": "Security architecture",
            "query": "Governed agent workflows with audit trails please.",
            "organization": "Acme",
            "role": "CTO",
            "contact_email": f"learn-{uuid4().hex[:8]}@acme.com",
        },
    ).json()
    recorded = client.post(
        f"/api/v1/leads/{lead['id']}/outcome",
        json={"status": "won", "value_usd": 2500},
        headers=ADMIN,
    )
    assert recorded.status_code == 200
    body = client.get("/api/v1/lead-scoring/learn-report", headers=ADMIN).json()
    assert body["totals"]["won"] >= 1
    assert body["totals"]["won_value_usd"] >= 2500


def _rule_record(outcome, rules):
    record = _record(80, "team-growth", "warm", outcome)
    record["score_breakdown"] = [
        {"rule_id": rule_id, "points": points} for rule_id, points in rules
    ]
    return record


def test_tuning_proposals_evidence_confidence_guardrails():
    from backend.lead_learn import build_tuning_proposals

    records = []
    # Senior role: 8/10 won with, 2/10 won without -> +5 proposal.
    records += [
        _rule_record("won", [("fit.senior_role", 20), ("intent.brief_submitted", 25)])
        for _ in range(8)
    ]
    records += [
        _rule_record("lost", [("fit.senior_role", 20), ("intent.brief_submitted", 25)])
        for _ in range(2)
    ]
    # Without-rule records still carry scoring evidence (another rule);
    # empty breakdowns are unscored and enter neither group.
    records += [_rule_record("won", [("intent.brief_submitted", 25)]) for _ in range(2)]
    records += [
        _rule_record("lost", [("intent.brief_submitted", 25)]) for _ in range(8)
    ]
    body = build_tuning_proposals(records)
    assert body["mode"] == "report_only"
    assert body["auto_tuning"] is False
    assert body["applies_nothing"] is True
    assert body["human_approval_required"] is True
    assert body["guardrails"]["enterprise_gate"] == 100
    assert body["guardrails"]["warm_gate"] == 60
    assert body["guardrails"]["proposal_multiplier_gate"] == 4.5
    assert body["guardrails"]["gates_unchanged"] is True
    assert len(body["proposals"]) == 1
    proposal = body["proposals"][0]
    assert proposal["rule_id"] == "fit.senior_role"
    assert proposal["delta_points"] == 5
    assert proposal["proposed_points"] == 25
    assert proposal["evidence"]["decided_with_rule"] == 10
    assert proposal["evidence"]["win_rate_with_rule"] == 0.8
    assert proposal["evidence"]["win_rate_without_rule"] == 0.2
    assert proposal["confidence"] == "medium"
    assert proposal["status"] == "pending_human_approval"
    assert proposal["auto_applied"] is False
    assert proposal["applied"] is False


def test_tuning_proposals_need_minimum_samples():
    from backend.lead_learn import build_tuning_proposals

    records = [
        _rule_record("won", [("fit.senior_role", 20), ("intent.brief_submitted", 25)])
        for _ in range(4)
    ]
    records += [
        _rule_record("lost", [("intent.brief_submitted", 25)]) for _ in range(4)
    ]
    assert build_tuning_proposals(records)["proposals"] == []
    assert build_tuning_proposals([])["proposals"] == []


def test_learn_proposals_endpoint_requires_admin():
    denied = client.get("/api/v1/lead-scoring/learn-proposals")
    assert denied.status_code == 401
    ok = client.get("/api/v1/lead-scoring/learn-proposals", headers=ADMIN)
    assert ok.status_code == 200
    body = ok.json()
    assert body["applies_nothing"] is True
    assert body["guardrails"]["gates_unchanged"] is True
    assert isinstance(body["proposals"], list)
