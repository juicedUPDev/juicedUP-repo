"""Explainable B2B lead-scoring router for ejesse.com / juicedUP / HustleHack.

Canon (Juice's ecosystem map, 2026-12-23):
  * >= 100 pts -> Enterprise B2B track -> /consult + escalation queue
  * <  100 pts -> Developer track      -> /hustlehack/resources
  * Automated enterprise proposal drafts only clear the >= 4.50x value gate
  * Zero-trust: no outbound proposal/reply sends without human approval

This module is deliberately pure (no I/O, no framework imports) so scoring is
deterministic, unit-testable, and cheap: the same input always produces the
same score, route, and human-readable breakdown, and every point is traceable
to a named rule. Score = Fit + Intent + Velocity - Risk, floored at 0 and
intentionally *not* capped at 100, so the >=100 enterprise gate is a real
threshold rather than a perfect score.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

SCORING_VERSION = "lead-scoring-v1"
ENTERPRISE_THRESHOLD = 100
WARM_THRESHOLD = 60
MULTIPLIER_GATE = 4.50
# Repeat briefs from one email: nurture velocity rewards the first
# returns; at this many priors inside 24h it reads as spam velocity.
QUARANTINE_SPAM_PRIORS_24H = 3
# HustleHack card progress: 138-card canon (HH001-HH138). Progress is
# self-reported at intake unless an HMAC proof verifies it (see
# backend/card_progress_proof.py), so its contribution is hard-capped
# either way -- it can nudge a warm lead, never buy the enterprise
# track on its own. Verified is a trust label, not extra points, and
# the Masterlist/XP sync that would issue proofs remains Planned.
CARD_COUNT = 138
CANON_CARD_IDS = frozenset(f"HH{i:03d}" for i in range(1, CARD_COUNT + 1))
CARD_PROGRESS_POINTS_CAP = 15
_CARD_ID_RE = re.compile(r"^HH(\d{3})$")

_FREEMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "yahoo.com",
        "hotmail.com",
        "outlook.com",
        "icloud.com",
        "aol.com",
        "proton.me",
        "protonmail.com",
    }
)
# Small, conservative disposable-domain list. Extend from observed abuse,
# not from a giant third-party list that will false-positive real buyers.
_DISPOSABLE_DOMAINS = frozenset(
    {
        "mailinator.com",
        "guerrillamail.com",
        "10minutemail.com",
        "tempmail.com",
        "throwaway.email",
        "yopmail.com",
        "sharklasers.com",
        "getnada.com",
    }
)

_SENIOR_ROLE_RE = re.compile(
    r"\b(chief|ceo|cto|cio|ciso|coo|cfo|founder|co-?founder|owner|president|"
    r"vp|vice president|director|head of|partner|principal)\b"
)
_MANAGER_ROLE_RE = re.compile(
    r"\b(manager|lead|architect|engineer|developer|consultant|operator)\b"
)
_HIGH_VALUE_TOPIC_RE = re.compile(
    r"(security|architecture|governance|performance|lead scoring|"
    r"agent workflow|automation|consulting)"
)
# Enterprise-scale signals in the brief itself; each distinct signal is
# worth points, capped, so keyword stuffing cannot buy the enterprise track.
_SCALE_SIGNALS = (
    ("private_deployment", re.compile(r"\b(private|self-hosted|on-?prem)\b")),
    ("enterprise_scope", re.compile(r"\b(enterprise|company-?wide|org-?wide)\b")),
    (
        "multi_team",
        re.compile(r"\b(squads?|teams?|departments?|business units?)\b"),
    ),
    (
        "rollout",
        re.compile(r"\b(deploy(ment)?|migration|rollout|implementation)\b"),
    ),
    (
        "policy_governance",
        re.compile(r"\b(policy|policies|compliance|audit|governance)\b"),
    ),
)
_SCALE_POINTS_EACH = 5
_SCALE_POINTS_CAP = 15

RULE_CATALOG: List[Dict[str, Any]] = [
    {"rule_id": "intent.brief_submitted", "category": "intent", "points": 25},
    {"rule_id": "fit.organization", "category": "fit", "points": 15},
    {"rule_id": "fit.corporate_email", "category": "fit", "points": 20},
    {"rule_id": "fit.freemail", "category": "fit", "points": 5},
    {"rule_id": "fit.senior_role", "category": "fit", "points": 20},
    {"rule_id": "fit.practitioner_role", "category": "fit", "points": 10},
    {"rule_id": "fit.company_size", "category": "fit", "points": "2-15"},
    {"rule_id": "fit.enterprise_scale", "category": "fit", "points": "0-15"},
    {"rule_id": "intent.high_value_topic", "category": "intent", "points": 15},
    {"rule_id": "intent.detailed_brief", "category": "intent", "points": "5-10"},
    {"rule_id": "intent.context_provided", "category": "intent", "points": 5},
    {"rule_id": "intent.source_prompt", "category": "intent", "points": 5},
    {"rule_id": "intent.timeline", "category": "intent", "points": "5-15"},
    {"rule_id": "intent.estimated_value", "category": "intent", "points": "5-15"},
    {"rule_id": "velocity.signals_24h", "category": "velocity", "points": "5-15"},
    {"rule_id": "velocity.repeat_brief", "category": "velocity", "points": "5-15"},
    {"rule_id": "intent.card_progress", "category": "intent", "points": "0-15"},
    {"rule_id": "risk.no_contact_email", "category": "risk", "points": -10},
    {"rule_id": "risk.disposable_email", "category": "risk", "points": -25},
    {"rule_id": "risk.short_brief", "category": "risk", "points": -5},
]


@dataclass(frozen=True)
class LeadSignals:
    """Normalized intake signals. Optional fields are self-reported in v1."""

    query: str
    topic: str = "general"
    context: str = ""
    contact_email: Optional[str] = None
    organization: Optional[str] = None
    source_prompt_id: Optional[str] = None
    role: Optional[str] = None
    company_size: Optional[str] = None
    timeline: Optional[str] = None
    source_channel: Optional[str] = None
    signals_24h: int = 0
    # Server-observed nurture re-score signals (email-matched prior
    # briefs), filled by intake -- never self-reported by the client.
    prior_submissions_24h: int = 0
    prior_submissions_30d: int = 0
    # Self-reported HustleHack card progress (capped points only).
    # Intake merges in the best prior progress for returning leads, so
    # progress reported once carries into nurture re-scores.
    cards_implemented: int = 0
    card_ids: Tuple[str, ...] = ()
    # Server-determined only (proof verification at intake); a client
    # can never set these directly.
    card_progress_verified: bool = False
    card_progress_verification_status: str = "self_reported"
    estimated_value_usd: Optional[float] = None
    estimated_delivery_cost_usd: Optional[float] = None


@dataclass
class _Breakdown:
    events: List[Dict[str, Any]] = field(default_factory=list)

    def add(self, rule_id: str, category: str, points: int, explanation: str) -> None:
        if points:
            self.events.append(
                {
                    "rule_id": rule_id,
                    "category": category,
                    "points": points,
                    "explanation": explanation,
                }
            )

    @property
    def total(self) -> int:
        return sum(event["points"] for event in self.events)


def normalize_card_ids(raw: Optional[Iterable[Any]]) -> List[str]:
    """Valid, deduped, sorted HustleHack card ids (HH001-HH138).

    Anything else -- wrong prefix, out of range, non-string -- is
    dropped here; intake validation rejects it with 422 before this.
    """
    valid = set()
    for item in raw or ():
        if not isinstance(item, str):
            continue
        match = _CARD_ID_RE.match(item.strip().upper())
        if match and 1 <= int(match.group(1)) <= CARD_COUNT:
            valid.add(f"HH{int(match.group(1)):03d}")
    return sorted(valid)


def validate_card_ids(raw: Optional[Iterable[Any]]) -> List[str]:
    """Strict canon validation: sorted ids, unknown/duplicate rejected.

    Unlike normalize_card_ids (lenient, for merging stored records),
    intake uses this so a claim naming a non-canon or repeated card
    is a 422, not silently cleaned up.
    """
    seen = set()
    for item in raw or ():
        if not isinstance(item, str):
            raise ValueError("card_ids must be valid HH001-HH138 ids")
        card_id = item.strip().upper()
        if card_id not in CANON_CARD_IDS:
            raise ValueError("card_ids must be valid HH001-HH138 ids")
        if card_id in seen:
            raise ValueError("card_ids must not contain duplicates")
        seen.add(card_id)
    return sorted(seen)


def card_progress(signals: LeadSignals) -> Dict[str, Any]:
    """Effective card progress and its capped scoring contribution.

    Effective count is the larger of the claimed count and the number
    of distinct valid card ids, clamped to the 138-card canon. Points
    tier at 1/5/15 cards and cap at CARD_PROGRESS_POINTS_CAP, so a
    self-reported claim is worth at most 15 pts however it is stated.
    """
    card_ids = normalize_card_ids(signals.card_ids)
    claimed = max(0, min(int(signals.cards_implemented or 0), CARD_COUNT))
    effective = max(claimed, len(card_ids))
    points = (
        CARD_PROGRESS_POINTS_CAP
        if effective >= 15
        else 10 if effective >= 5 else 5 if effective >= 1 else 0
    )
    verified = bool(signals.card_progress_verified) and effective > 0
    return {
        "cards_implemented": effective,
        "card_ids": card_ids,
        "card_progress_points": points,
        "card_progress_points_cap": CARD_PROGRESS_POINTS_CAP,
        "self_reported": not verified,
        "card_progress_verified": verified,
        "card_progress_verification_status": (
            "verified" if verified else signals.card_progress_verification_status
        ),
    }


def _company_size_points(raw: Optional[str]) -> int:
    if not raw:
        return 0
    text = raw.strip().lower().replace(",", "")
    numbers = [int(n) for n in re.findall(r"\d+", text)]
    if not numbers:
        return 0
    # Ranges ("51-200") score on the top of the range the lead claims.
    size = max(numbers)
    if size >= 1000:
        return 15
    if size >= 201:
        return 12
    if size >= 51:
        return 10
    if size >= 11:
        return 5
    return 2


def _timeline_points(raw: Optional[str]) -> int:
    if not raw:
        return 0
    text = raw.strip().lower()
    if any(k in text for k in ("immediate", "now", "asap", "30", "month")):
        return 15
    if any(k in text for k in ("quarter", "90", "q1", "q2", "q3", "q4")):
        return 10
    if any(k in text for k in ("planning", "exploring", "later", "year")):
        return 5
    return 0


def _value_points(value: Optional[float]) -> int:
    if not value or value <= 0:
        return 0
    if value >= 12500:
        return 15
    if value >= 5000:
        return 10
    if value >= 2500:
        return 5
    return 0


def _score_identity(signals: LeadSignals, breakdown: _Breakdown) -> None:
    """Organization, contact-email, and role fit/risk points."""
    if (signals.organization or "").strip():
        breakdown.add("fit.organization", "fit", 15, "Organization provided")

    email = (signals.contact_email or "").strip().lower()
    if not email:
        breakdown.add(
            "risk.no_contact_email",
            "risk",
            -10,
            "No contact email: follow-up is impossible until one is provided",
        )
    else:
        domain = email.rsplit("@", 1)[-1]
        if domain in _DISPOSABLE_DOMAINS:
            breakdown.add(
                "risk.disposable_email",
                "risk",
                -25,
                "Disposable email domain",
            )
        elif domain in _FREEMAIL_DOMAINS:
            breakdown.add("fit.freemail", "fit", 5, "Personal/freemail contact address")
        else:
            breakdown.add(
                "fit.corporate_email",
                "fit",
                20,
                "Corporate-domain contact email",
            )

    role = (signals.role or "").strip().lower()
    if role and _SENIOR_ROLE_RE.search(role):
        breakdown.add("fit.senior_role", "fit", 20, "Senior decision-maker role")
    elif role and _MANAGER_ROLE_RE.search(role):
        breakdown.add("fit.practitioner_role", "fit", 10, "Manager/practitioner role")


def _score_brief(
    signals: LeadSignals,
    breakdown: _Breakdown,
    query: str,
    topic: str,
    context: str,
) -> None:
    """Company-size, scale-signal, topic, and brief-detail points."""
    size_points = _company_size_points(signals.company_size)
    breakdown.add(
        "fit.company_size",
        "fit",
        size_points,
        f"Company size band: {signals.company_size}",
    )

    scale_text = f"{query} {context}".lower()
    matched = [name for name, pattern in _SCALE_SIGNALS if pattern.search(scale_text)]
    scale_points = min(_SCALE_POINTS_CAP, _SCALE_POINTS_EACH * len(matched))
    if scale_points:
        breakdown.add(
            "fit.enterprise_scale",
            "fit",
            scale_points,
            "Enterprise-scale signals in brief: " + ", ".join(matched),
        )

    if _HIGH_VALUE_TOPIC_RE.search(topic.lower()):
        breakdown.add(
            "intent.high_value_topic",
            "intent",
            15,
            f"High-value focus area: {topic}",
        )
    if len(query) >= 80:
        breakdown.add(
            "intent.detailed_brief", "intent", 10, "Detailed brief (80+ chars)"
        )
    elif len(query) >= 40:
        breakdown.add(
            "intent.detailed_brief", "intent", 5, "Substantive brief (40+ chars)"
        )
    elif len(query) < 20:
        breakdown.add(
            "risk.short_brief", "risk", -5, "Very short brief (under 20 chars)"
        )
    if len(context) >= 20:
        breakdown.add(
            "intent.context_provided", "intent", 5, "Supporting context provided"
        )
    if (signals.source_prompt_id or "").strip():
        breakdown.add(
            "intent.source_prompt",
            "intent",
            5,
            "Escalated from a Master Prompt Library prompt",
        )


def _route_for_score(score: int):
    """Canon routing thresholds, preserved exactly."""
    if score >= ENTERPRISE_THRESHOLD:
        return (
            "enterprise-priority",
            "enterprise-b2b",
            "enterprise",
            "/consult",
            "b2b-escalation",
            "Enterprise B2B track: human review in the escalation queue, "
            "then a proposal draft only if the 4.50x value gate clears. "
            "Nothing is sent without human approval.",
        )
    if score >= WARM_THRESHOLD:
        return (
            "team-growth",
            "developer",
            "warm",
            "/hustlehack/resources",
            "morning-priority",
            "Developer track (warm): start with the HustleHack resources "
            "and matched cards, with a 24-hour quick-win follow-up. "
            "Return with the same work email and organization, role, "
            "company size, or timeline details and your lead is "
            "automatically re-scored toward the enterprise track.",
        )
    return (
        "self-serve-starter",
        "developer",
        "self-serve",
        "/hustlehack/resources",
        "none",
        "Developer track (self-serve): install `pip install mpl-starter` "
        "(MIT), work the HustleHack resources, and return with "
        "organization and the same work-email details to be "
        "automatically re-scored and escalate.",
    )


def _multiplier_gate(signals: LeadSignals, route_band: str):
    """4.50x value-multiplier gate for automated proposal drafts."""
    value = signals.estimated_value_usd
    cost = signals.estimated_delivery_cost_usd
    if value and cost and value > 0 and cost > 0:
        multiplier: Optional[float] = round(value / cost, 4)
        gate = "passed" if multiplier >= MULTIPLIER_GATE else "failed"
    else:
        multiplier = None
        gate = "not_evaluated"
    return multiplier, gate, route_band == "enterprise" and gate == "passed"


def quarantine_reasons(signals: LeadSignals) -> List[str]:
    """Risk signals that hold a lead for human review, no alerts.

    Any one signal quarantines: a disposable email domain (small,
    conservative list above), missing organization *and* role (no
    accountable identity to route on), or repeat spam velocity
    (QUARANTINE_SPAM_PRIORS_24H+ prior briefs from the same email
    inside 24h, server-observed). Score is unchanged; the pre-
    quarantine route is preserved so an admin approve restores it.
    """
    reasons: List[str] = []
    email = (signals.contact_email or "").strip().lower()
    if email and email.rsplit("@", 1)[-1] in _DISPOSABLE_DOMAINS:
        reasons.append("disposable_email")
    if not (signals.organization or "").strip() and not (signals.role or "").strip():
        reasons.append("missing_org_and_role")
    if max(0, int(signals.prior_submissions_24h or 0)) >= (QUARANTINE_SPAM_PRIORS_24H):
        reasons.append("repeat_spam_velocity")
    return reasons


def score_lead(signals: LeadSignals) -> Dict[str, Any]:
    """Score one lead and return the full routing decision.

    The returned dict is JSON-serializable and safe to persist and to return
    to the submitter: it contains no contact details, only rule outcomes.
    """
    breakdown = _Breakdown()
    query = (signals.query or "").strip()
    topic = (signals.topic or "").strip()
    context = (signals.context or "").strip()

    breakdown.add(
        "intent.brief_submitted",
        "intent",
        25,
        "Consultation brief submitted",
    )
    _score_identity(signals, breakdown)
    _score_brief(signals, breakdown, query, topic, context)

    breakdown.add(
        "intent.timeline",
        "intent",
        _timeline_points(signals.timeline),
        f"Timeline: {signals.timeline}",
    )
    breakdown.add(
        "intent.estimated_value",
        "intent",
        _value_points(signals.estimated_value_usd),
        "Estimated engagement value tier",
    )

    velocity = max(0, min(int(signals.signals_24h or 0), 50))
    velocity_points = (
        15 if velocity >= 3 else 10 if velocity == 2 else 5 if velocity == 1 else 0
    )
    # Nurture re-score: a repeat brief from the same contact email is
    # server-observed velocity. It replaces (never stacks with) the
    # self-reported signal count, so velocity stays capped at 15.
    prior_24h = max(0, int(signals.prior_submissions_24h or 0))
    prior_30d = max(prior_24h, int(signals.prior_submissions_30d or 0))
    repeat_points = (
        15 if prior_24h >= 2 else 10 if prior_24h == 1 else 5 if prior_30d else 0
    )
    if repeat_points >= velocity_points and repeat_points:
        breakdown.add(
            "velocity.repeat_brief",
            "velocity",
            repeat_points,
            f"Repeat brief from same contact email "
            f"({prior_24h} prior in 24h, {prior_30d} prior in 30d)",
        )
    else:
        breakdown.add(
            "velocity.signals_24h",
            "velocity",
            velocity_points,
            f"{velocity} signal(s) in 24h (self-reported in v1, capped)",
        )

    progress = card_progress(signals)
    breakdown.add(
        "intent.card_progress",
        "intent",
        progress["card_progress_points"],
        f"HustleHack card progress: {progress['cards_implemented']} "
        f"card(s) implemented ("
        f"{'verified' if progress['card_progress_verified'] else 'self-reported'}"
        f", capped at {CARD_PROGRESS_POINTS_CAP} pts)",
    )

    raw_total = breakdown.total
    score = max(0, raw_total)
    if score != raw_total:
        breakdown.add(
            "risk.score_floor", "risk", score - raw_total, "Score floored at 0"
        )

    (
        lead_tier,
        route_track,
        route_band,
        route_url,
        escalation_queue,
        next_step_cta,
    ) = _route_for_score(score)
    multiplier, gate, proposal_draft_allowed = _multiplier_gate(signals, route_band)

    reasons = quarantine_reasons(signals)
    quarantined = bool(reasons)
    pre_quarantine = {
        "lead_tier": lead_tier,
        "route_track": route_track,
        "route_band": route_band,
        "route_url": route_url,
        "escalation_queue": escalation_queue,
        "next_step_cta": next_step_cta,
    }
    if quarantined:
        # Held for human review: no alerts, no proposal draft. The
        # submitter still gets the developer resources door; only
        # internal routing/escalation changes.
        lead_tier = "quarantine"
        route_track = "human-review"
        route_band = "quarantine"
        route_url = "/hustlehack/resources"
        escalation_queue = "human-review"
        proposal_draft_allowed = False
        next_step_cta = (
            "Thanks -- your brief is queued for human review. "
            "Meanwhile, work the HustleHack resources and matched "
            "cards; adding your organization and role on a return "
            "brief helps us route you faster."
        )

    return {
        "lead_tier": lead_tier,
        "priority_score": score,
        "next_step_cta": next_step_cta,
        "scoring_version": SCORING_VERSION,
        "score_breakdown": breakdown.events,
        "route_track": route_track,
        "route_band": route_band,
        "route_url": route_url,
        "enterprise_threshold": ENTERPRISE_THRESHOLD,
        "escalation_queue": escalation_queue,
        "value_multiplier": multiplier,
        "multiplier_gate": gate,
        "multiplier_gate_threshold": MULTIPLIER_GATE,
        "proposal_draft_allowed": proposal_draft_allowed,
        # Zero-trust canon: drafting may be automated, sending never is.
        "approval_required_for_outbound": True,
        "quarantine_status": "quarantined" if quarantined else "none",
        "quarantine_reasons": reasons,
        "quarantine_reason": ", ".join(reasons) or None,
        "pre_quarantine_route": pre_quarantine if quarantined else None,
        "cards_implemented": progress["cards_implemented"],
        "card_ids": progress["card_ids"],
        "card_progress_points": progress["card_progress_points"],
        "card_progress_points_cap": progress["card_progress_points_cap"],
        "card_progress_verified": progress["card_progress_verified"],
        "card_progress_verification_status": progress[
            "card_progress_verification_status"
        ],
    }


def scoring_rules() -> Dict[str, Any]:
    """Public, PII-free description of the live scoring contract."""
    return {
        "scoring_version": SCORING_VERSION,
        "enterprise_threshold": ENTERPRISE_THRESHOLD,
        "warm_threshold": WARM_THRESHOLD,
        "multiplier_gate_threshold": MULTIPLIER_GATE,
        "routes": [
            {
                "band": "enterprise",
                "min_score": ENTERPRISE_THRESHOLD,
                "track": "enterprise-b2b",
                "url": "/consult",
                "escalation_queue": "b2b-escalation",
            },
            {
                "band": "warm",
                "min_score": WARM_THRESHOLD,
                "track": "developer",
                "url": "/hustlehack/resources",
                "escalation_queue": "morning-priority",
            },
            {
                "band": "self-serve",
                "min_score": 0,
                "track": "developer",
                "url": "/hustlehack/resources",
                "escalation_queue": "none",
            },
        ],
        "rules": RULE_CATALOG,
        "nurture_rescore": {
            "identity": "contact_email",
            "window_days": 30,
            "repeat_brief_points": "5-15",
            "enterprise_alert": "once per first crossing to >=100",
        },
        "approval_required_for_outbound": True,
        "proposal_draft": {
            "eligibility": ">=100-pt enterprise leads clearing the "
            "4.50x multiplier gate, outside quarantine",
            "record": "draft-only proposal_draft on the lead, "
            "pending_approval, versioned",
            "decisions": "admin approve/revise/reject; revise "
            "regenerates a new version",
            "zero_trust": "approve only marks approved_to_send; "
            "nothing is sent outbound, Juice sends manually",
        },
        "card_progress": {
            "intake_fields": [
                "cards_implemented",
                "card_ids",
                "card_progress_proof",
            ],
            "card_ids": "HH001-HH138 canon; unknown or duplicate ids "
            "rejected (422)",
            "points": "5 at 1+ cards, 10 at 5+, 15 at 15+",
            "points_cap": CARD_PROGRESS_POINTS_CAP,
            "trust": "self-reported unless card_progress_proof is a "
            "valid HMAC signature (CARD_PROGRESS_PROOF_SECRET) over "
            "email + card_ids + count; unverified when the secret is "
            "unset. Verified earns no extra points; the Masterlist/XP "
            "sync that would issue proofs remains Planned",
            "nurture": "best prior progress carries into email-matched "
            "re-scores; verified only while the effective progress is "
            "covered by a verified claim",
        },
        "quarantine": {
            "tier": "quarantine",
            "escalation_queue": "human-review",
            "alerts": "suppressed until admin approve",
            "reasons": [
                "disposable_email",
                "missing_org_and_role",
                "repeat_spam_velocity",
            ],
            "spam_priors_24h_threshold": QUARANTINE_SPAM_PRIORS_24H,
            "review": "admin approve restores pre-quarantine route "
            "(and enterprise alert); reject keeps quarantine",
        },
    }
