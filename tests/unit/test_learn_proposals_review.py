"""Review-sweep regressions for Learn tuning proposals (#171)."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.lead_learn import build_tuning_proposals  # noqa: E402


def _lead(outcome, events):
    return {"outcome_status": outcome, "score_breakdown": events}


def _event(rule, points):
    return {"rule_id": rule, "points": points}


def test_unscored_records_enter_neither_group():
    rows = [_lead("won", [_event("fit.senior_role", 20)]) for _ in range(5)]
    rows += [_lead("lost", [_event("intent.brief_submitted", 25)]) for _ in range(4)]
    rows.append({"outcome_status": "lost"})  # unscored seed, no evidence
    result = build_tuning_proposals(rows)
    assert result["decided_scanned"] == 9
    assert result["proposals"] == []


def test_score_floor_is_not_tunable():
    rows = [_lead("lost", [_event("risk.score_floor", 5)]) for _ in range(5)]
    rows += [_lead("won", [_event("intent.brief_submitted", 25)]) for _ in range(5)]
    result = build_tuning_proposals(rows)
    assert all(p["rule_id"] != "risk.score_floor" for p in result["proposals"])


def test_capped_rules_never_proposed_past_cap():
    rows = [_lead("won", [_event("intent.card_progress", 15)]) for _ in range(5)]
    rows += [_lead("lost", [_event("intent.brief_submitted", 25)]) for _ in range(5)]
    result = build_tuning_proposals(rows)
    assert all(
        p["proposed_points"] <= 15
        for p in result["proposals"]
        if p["rule_id"] == "intent.card_progress"
    )
    assert all(p["rule_id"] != "intent.card_progress" for p in result["proposals"])
