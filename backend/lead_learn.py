"""Learn feedback v1: report-only outcome aggregation.

Aggregates manually recorded won/lost/override outcomes by tier,
score band, and route, and suggests scoring-weight adjustments for
Juice to consider. It never applies a change: ``auto_tuning`` is
always ``False`` and every suggestion carries ``auto_applied: False``.
Suggestions are gated on minimum sample sizes so a handful of early
outcomes cannot masquerade as a tuning signal.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

# A segment needs this many decided (won+lost) leads before a
# win-rate suggestion fires; the whole report needs this many before
# it stops leading with "collect more outcomes".
MIN_SEGMENT_DECIDED = 5
MIN_REPORT_DECIDED = 10
MIN_OVERRIDE_SAMPLE = 5

_OUTCOMES = ("won", "lost", "override")


def score_band(score: Any) -> str:
    """Canon-aligned score band for one lead's priority score."""
    try:
        value = float(score)
    except (TypeError, ValueError):
        return "unknown"
    if value >= 150:
        return "150+"
    if value >= 100:
        return "100-149"
    if value >= 60:
        return "60-99"
    return "0-59"


def _empty_segment() -> Dict[str, Any]:
    return {
        "leads": 0,
        "with_outcome": 0,
        "won": 0,
        "lost": 0,
        "override": 0,
        "decided": 0,
        "win_rate": None,
        "override_rate": None,
        "won_value_usd": 0.0,
        "_score_sum": 0.0,
        "_score_count": 0,
        "avg_priority_score": None,
    }


def _add_record(segment: Dict[str, Any], record: Dict[str, Any]) -> None:
    segment["leads"] += 1
    try:
        segment["_score_sum"] += float(record.get("priority_score"))
        segment["_score_count"] += 1
    except (TypeError, ValueError):
        pass
    outcome = record.get("outcome_status")
    if outcome not in _OUTCOMES:
        return
    segment["with_outcome"] += 1
    segment[outcome] += 1
    if outcome in ("won", "lost"):
        segment["decided"] += 1
    if outcome == "won":
        try:
            segment["won_value_usd"] += float(record.get("outcome_value_usd") or 0)
        except (TypeError, ValueError):
            pass


def _finalize(segment: Dict[str, Any]) -> Dict[str, Any]:
    decided = segment["decided"]
    with_outcome = segment["with_outcome"]
    segment["win_rate"] = round(segment["won"] / decided, 4) if decided else None
    segment["override_rate"] = (
        round(segment["override"] / with_outcome, 4) if with_outcome else None
    )
    if segment["_score_count"]:
        segment["avg_priority_score"] = round(
            segment["_score_sum"] / segment["_score_count"], 2
        )
    segment["won_value_usd"] = round(segment["won_value_usd"], 2)
    del segment["_score_sum"], segment["_score_count"]
    return segment


def _group(records: List[Dict[str, Any]], key_fn) -> Dict[str, Dict[str, Any]]:
    groups: Dict[str, Dict[str, Any]] = {}
    for record in records:
        key = key_fn(record) or "unknown"
        _add_record(groups.setdefault(str(key), _empty_segment()), record)
    return {key: _finalize(groups[key]) for key in sorted(groups)}


def _suggestion(
    suggestion_id: str,
    severity: str,
    segment: str,
    evidence: Dict[str, Any],
    recommendation: str,
) -> Dict[str, Any]:
    return {
        "id": suggestion_id,
        "severity": severity,
        "segment": segment,
        "evidence": evidence,
        "recommendation": recommendation,
        "auto_applied": False,
    }


def _suggestions(
    totals: Dict[str, Any],
    by_band: Dict[str, Dict[str, Any]],
    by_route: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    suggestions: List[Dict[str, Any]] = []
    if totals["decided"] < MIN_REPORT_DECIDED:
        suggestions.append(
            _suggestion(
                "collect_more_outcomes",
                "info",
                "all",
                {
                    "decided": totals["decided"],
                    "minimum_decided": MIN_REPORT_DECIDED,
                },
                "Record won/lost outcomes on more leads before "
                "changing any scoring weight; the sample is too "
                "small to tune from.",
            )
        )

    enterprise = by_route.get("enterprise") or {}
    if (
        enterprise.get("decided", 0) >= MIN_SEGMENT_DECIDED
        and enterprise.get("win_rate") is not None
        and enterprise["win_rate"] < 0.25
    ):
        suggestions.append(
            _suggestion(
                "enterprise_win_rate_low",
                "consider",
                "route:enterprise",
                {
                    "decided": enterprise["decided"],
                    "win_rate": enterprise["win_rate"],
                },
                "Enterprise leads are closing below 25%. Consider "
                "raising the enterprise threshold above 100 or "
                "trimming intent points so weak briefs stay warm "
                "instead of alerting.",
            )
        )

    for band in ("60-99", "0-59"):
        segment = by_band.get(band) or {}
        if (
            segment.get("decided", 0) >= MIN_SEGMENT_DECIDED
            and segment.get("win_rate") is not None
            and segment["win_rate"] >= 0.5
        ):
            suggestions.append(
                _suggestion(
                    "lower_band_win_rate_high",
                    "consider",
                    f"score_band:{band}",
                    {
                        "decided": segment["decided"],
                        "win_rate": segment["win_rate"],
                    },
                    f"Leads scoring {band} close at 50%+. Consider "
                    "lowering the next threshold or adding points "
                    "to the fit/intent signals these winners share.",
                )
            )

    top = by_band.get("150+") or {}
    if (
        top.get("decided", 0) >= MIN_SEGMENT_DECIDED
        and top.get("win_rate") is not None
        and top["win_rate"] < 0.25
    ):
        suggestions.append(
            _suggestion(
                "top_band_win_rate_low",
                "consider",
                "score_band:150+",
                {"decided": top["decided"], "win_rate": top["win_rate"]},
                "Even 150+ leads close below 25%, so score is not "
                "separating buyers. Review lost-lead notes for a "
                "missing risk signal before moving thresholds.",
            )
        )

    if (
        totals["with_outcome"] >= MIN_OVERRIDE_SAMPLE
        and totals["override_rate"] is not None
        and totals["override_rate"] >= 0.3
    ):
        suggestions.append(
            _suggestion(
                "override_rate_high",
                "consider",
                "all",
                {
                    "with_outcome": totals["with_outcome"],
                    "override_rate": totals["override_rate"],
                },
                "Juice overrides 30%+ of scored leads. Read the "
                "override notes for context the scorer cannot see "
                "and consider a new signal or a wider human-review "
                "band.",
            )
        )
    return suggestions


def build_learn_report(
    records: Iterable[Dict[str, Any]],
    generated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Aggregate latest outcomes; report only, never auto-tune.

    Only each lead's latest ``outcome_status`` counts, so a lead
    re-recorded won -> override is one override, not two outcomes.
    """
    rows = [r for r in records if isinstance(r, dict)]
    totals = _empty_segment()
    override_events = 0
    for record in rows:
        _add_record(totals, record)
        history = record.get("outcome_history") or []
        if isinstance(history, list):
            override_events += sum(
                1
                for event in history
                if isinstance(event, dict) and event.get("status") == "override"
            )
    totals = _finalize(totals)
    by_tier = _group(rows, lambda r: r.get("lead_tier"))
    by_band = _group(rows, lambda r: score_band(r.get("priority_score")))
    by_route = _group(rows, lambda r: r.get("route_band"))
    return {
        "mode": "report_only",
        "auto_tuning": False,
        "generated_at": generated_at,
        "leads_scanned": len(rows),
        "totals": totals,
        "override_rate": totals["override_rate"],
        "override_events_total": override_events,
        "by_tier": by_tier,
        "by_score_band": by_band,
        "by_route": by_route,
        "suggestions": _suggestions(totals, by_band, by_route),
        "minimums": {
            "segment_decided": MIN_SEGMENT_DECIDED,
            "report_decided": MIN_REPORT_DECIDED,
            "override_sample": MIN_OVERRIDE_SAMPLE,
        },
    }


# --- Tuning proposals (report-only, human approval required) ---
# Per-rule evidence from decided outcomes. A proposal is a suggestion
# for Juice to review and hand-apply in a normal PR; this module
# applies nothing and the endpoint that serves it is read-only.
MIN_RULE_DECIDED = 5
MIN_EFFECT = 0.2
MAX_DELTA_POINTS = 5
GUARDRAILS = {
    "enterprise_gate": 100,
    "warm_gate": 60,
    "proposal_multiplier_gate": 4.5,
    "gates_unchanged": True,
    "max_delta_points_per_rule": MAX_DELTA_POINTS,
    "card_progress_cap": 15,
    "velocity_cap": 15,
    "human_approval_required": True,
    "auto_tuning": False,
    "applies_nothing": True,
}


def _confidence(with_n: int, without_n: int, effect: float) -> str:
    smallest = min(with_n, without_n)
    if smallest >= 20 and abs(effect) >= 0.3:
        return "high"
    if smallest >= 10:
        return "medium"
    return "low"


# Synthetic reconciliation events and capped signals: score_floor is
# not a tunable weight, and capped rules may never be proposed past
# their cap (guardrails promise caps are not proposed for change).
_NON_TUNABLE_RULES = frozenset({"risk.score_floor"})
_RULE_CAPS = {
    "intent.card_progress": 15,
    "velocity.signals_24h": 15,
    "velocity.repeat_brief": 15,
    "fit.enterprise_scale": 15,
    "fit.company_size": 15,
    "intent.timeline": 15,
    "intent.estimated_value": 15,
    "intent.detailed_brief": 10,
}


def _has_scoring_evidence(record) -> bool:
    breakdown = record.get("score_breakdown")
    return isinstance(breakdown, list) and any(
        isinstance(event, dict) and event.get("rule_id") for event in breakdown
    )


def _rule_stats(decided):
    rules = {}
    for record in decided:
        breakdown = record.get("score_breakdown") or []
        if not isinstance(breakdown, list):
            continue
        seen = set()
        for event in breakdown:
            if not isinstance(event, dict):
                continue
            rule_id = str(event.get("rule_id") or "")
            if not rule_id or rule_id in seen or rule_id in _NON_TUNABLE_RULES:
                continue
            seen.add(rule_id)
            entry = rules.setdefault(
                rule_id, {"with_won": 0, "with_decided": 0, "points_sum": 0.0}
            )
            entry["with_decided"] += 1
            if record.get("outcome_status") == "won":
                entry["with_won"] += 1
            try:
                entry["points_sum"] += float(event.get("points") or 0)
            except (TypeError, ValueError):
                pass
    return rules


def _proposed_points(current, effect, rule_id=""):
    if current >= 0:
        delta = MAX_DELTA_POINTS if effect > 0 else -MAX_DELTA_POINTS
        proposed = max(0.0, current + delta)
    else:
        delta = -MAX_DELTA_POINTS if effect < 0 else MAX_DELTA_POINTS
        proposed = min(0.0, current + delta)
    cap = _RULE_CAPS.get(rule_id)
    if cap is not None:
        proposed = min(proposed, float(cap))
    return proposed


def _proposal_for_rule(rule_id, entry, decided_n, total_won):
    with_n = entry["with_decided"]
    without_n = decided_n - with_n
    if with_n < MIN_RULE_DECIDED or without_n < MIN_RULE_DECIDED:
        return None
    with_rate = entry["with_won"] / with_n
    without_rate = (total_won - entry["with_won"]) / without_n
    effect = round(with_rate - without_rate, 4)
    if abs(effect) < MIN_EFFECT:
        return None
    current = round(entry["points_sum"] / with_n, 2)
    proposed = _proposed_points(current, effect, rule_id)
    if round(proposed - current, 2) == 0:
        return None
    return {
        "id": f"tune:{rule_id}",
        "rule_id": rule_id,
        "current_avg_points": current,
        "proposed_points": proposed,
        "delta_points": round(proposed - current, 2),
        "evidence": {
            "decided_with_rule": with_n,
            "won_with_rule": entry["with_won"],
            "win_rate_with_rule": round(with_rate, 4),
            "decided_without_rule": without_n,
            "win_rate_without_rule": round(without_rate, 4),
            "effect": effect,
        },
        "confidence": _confidence(with_n, without_n, effect),
        "status": "pending_human_approval",
        "human_approval_required": True,
        "auto_applied": False,
        "applied": False,
    }


def build_tuning_proposals(
    records: Iterable[Dict[str, Any]],
    generated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Suggest per-rule weight deltas from won/lost evidence.

    For each scoring rule in a lead's ``score_breakdown``, compare
    the win rate of decided leads carrying the rule against decided
    leads without it. Only gaps of at least ``MIN_EFFECT`` with at
    least ``MIN_RULE_DECIDED`` decided leads on both sides produce a
    proposal, capped at +/- ``MAX_DELTA_POINTS``. Gates (100/60/
    4.50x) and caps are never proposed for change.
    """
    rows = [r for r in records if isinstance(r, dict)]
    # Records without scoring evidence (e.g. unscored seeds) cannot
    # establish a rule was absent, so they enter neither group.
    decided = [
        r
        for r in rows
        if r.get("outcome_status") in ("won", "lost") and _has_scoring_evidence(r)
    ]
    rules = _rule_stats(decided)
    total_won = sum(1 for r in decided if r.get("outcome_status") == "won")
    proposals = [
        proposal
        for rule_id in sorted(rules)
        if (
            proposal := _proposal_for_rule(
                rule_id, rules[rule_id], len(decided), total_won
            )
        )
        is not None
    ]
    proposals.sort(key=lambda p: -abs(p["evidence"]["effect"]))
    return {
        "mode": "report_only",
        "auto_tuning": False,
        "applies_nothing": True,
        "human_approval_required": True,
        "generated_at": generated_at,
        "leads_scanned": len(rows),
        "decided_scanned": len(decided),
        "proposals": proposals,
        "guardrails": dict(GUARDRAILS),
        "minimums": {
            "rule_decided_each_side": MIN_RULE_DECIDED,
            "effect": MIN_EFFECT,
        },
        "next_step": (
            "Juice reviews each proposal; an approved change is "
            "hand-applied in a normal PR. Nothing here edits "
            "scoring weights."
        ),
    }
