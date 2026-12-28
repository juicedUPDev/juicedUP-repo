"""Proposal draft approval loop: draft-only, zero-trust, never sent.

Canon (docs/LEAD_SCORING.md): an automated enterprise proposal
*draft* is allowed only for >=100-pt enterprise leads whose value
multiplier clears the 4.50x gate. Drafting may be automated;
sending never is. This module builds the deterministic draft record
and the approve/revise/reject state machine Juice drives through
the admin API:

- ``pending_approval`` -- draft generated, awaiting Juice's call.
- ``approved_to_send`` -- Juice approved; this only *marks* the
  draft. No outbound message is sent by this code, ever
  (``outbound_sent`` stays False; Juice sends manually).
- ``rejected`` -- Juice rejected the draft.
- ``revise`` regenerates the draft (version + 1, revision note
  folded in) and returns it to ``pending_approval`` from any state.

Every version's body is kept in ``versions`` (capped) and every
decision in ``history`` (capped), so the loop is auditable.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

ENTERPRISE_THRESHOLD = 100
MULTIPLIER_GATE = 4.5
DRAFT_DECISIONS = frozenset({"approve", "revise", "reject"})
_MAX_VERSIONS = 20
_MAX_HISTORY = 20


def draft_eligible(record: Dict[str, Any]) -> bool:
    """True only behind both gates and outside quarantine.

    Requires the scorer's own ``proposal_draft_allowed`` flag plus
    the raw thresholds re-checked here, so a stale or hand-edited
    record cannot talk its way into a draft. Quarantined leads get
    no draft until a human approves them out of quarantine (the
    review endpoint re-checks eligibility then).
    """
    if record.get("quarantine_status") == "quarantined":
        return False
    if not record.get("proposal_draft_allowed"):
        # A quarantine-approved lead keeps proposal_draft_allowed
        # False from scoring time; allow the raw gates to speak when
        # a human has approved it out of quarantine.
        if record.get("quarantine_status") != "approved":
            return False
    if int(record.get("priority_score") or 0) < ENTERPRISE_THRESHOLD:
        return False
    if record.get("route_band") != "enterprise":
        return False
    multiplier = record.get("value_multiplier")
    return multiplier is not None and float(multiplier) >= MULTIPLIER_GATE


def _money(value: Any) -> Optional[str]:
    if value is None:
        return None
    return f"${float(value):,.0f}"


def _draft_body(record: Dict[str, Any], revision_note: Optional[str]) -> str:
    """Deterministic draft text from the lead record; no model call."""
    org = (record.get("organization") or "your team").strip()
    topic = (record.get("topic") or "AI architecture").strip()
    query = " ".join(str(record.get("query") or "").split())[:400]
    lines = [
        f"Hi {org} team,",
        "",
        f"Thanks for the brief on {topic}. Based on what you shared"
        + (f' -- "{query}"' if query else "")
        + ", here is the shape of an engagement:",
        "",
        "1. Audit: map the current workflow, data boundaries, and "
        "approval gates before anything is automated.",
        "2. Architecture sprint: governed design with human approval "
        "on every outbound step (zero-trust by default).",
        "3. Build sprint: ship the smallest live slice, verify it in "
        "production, then expand.",
        "",
    ]
    value = _money(record.get("estimated_value_usd"))
    if value:
        lines.append(
            f"Your brief estimated {value} of value; final scope and "
            "price are confirmed on a call before any commitment."
        )
        lines.append("")
    cards = record.get("recommended_cards") or []
    names = [
        str(card.get("name") or card.get("id"))
        for card in cards
        if isinstance(card, dict) and (card.get("name") or card.get("id"))
    ]
    if names:
        lines.append(
            "Relevant HustleHack cards for your team: " + ", ".join(names[:3]) + "."
        )
        lines.append("")
    if revision_note:
        lines.append(f"Revision guidance applied: {revision_note}")
        lines.append("")
    lines += [
        "Open to a 30-minute scoping call this week?",
        "",
        "-- Jesse (Juice), ejesse.com",
        "",
        "[DRAFT -- not sent. Human approval required before any "
        "outbound send.]",
    ]
    return "\n".join(lines)


def _draft_subject(record: Dict[str, Any]) -> str:
    org = (record.get("organization") or "").strip()
    topic = (record.get("topic") or "AI architecture").strip()
    return f"Proposal draft: {topic}" + (f" for {org}" if org else "")


def build_proposal_draft(
    record: Dict[str, Any], created_at: str
) -> Dict[str, Any]:
    """Version-1 draft record for an eligible enterprise lead."""
    body = _draft_body(record, revision_note=None)
    return {
        "status": "pending_approval",
        "version": 1,
        "subject": _draft_subject(record),
        "body": body,
        "created_at": created_at,
        "updated_at": created_at,
        "decision_note": None,
        "approved_at": None,
        # Zero-trust: approval marks the draft; nothing here sends.
        "outbound_sent": False,
        "send_status": "not_sent_manual_only",
        "gate": {
            "priority_score": record.get("priority_score"),
            "enterprise_threshold": ENTERPRISE_THRESHOLD,
            "value_multiplier": record.get("value_multiplier"),
            "multiplier_gate_threshold": MULTIPLIER_GATE,
        },
        "versions": [
            {
                "version": 1,
                "subject": _draft_subject(record),
                "body": body,
                "revision_note": None,
                "created_at": created_at,
            }
        ],
        "history": [
            {
                "action": "created",
                "version": 1,
                "note": None,
                "recorded_at": created_at,
            }
        ],
    }


def apply_draft_decision(
    record: Dict[str, Any],
    draft: Dict[str, Any],
    decision: str,
    note: Optional[str],
    decided_at: str,
) -> Dict[str, Any]:
    """Apply approve/revise/reject; returns the updated draft.

    Raises ValueError on an unknown decision, a revise without a
    note, or approve/reject from a non-pending state. Revise is
    allowed from any state and regenerates the body with the note
    folded in; prior versions stay in ``versions``.
    """
    if decision not in DRAFT_DECISIONS:
        raise ValueError("decision must be one of: approve, reject, revise")
    updated = {
        **draft,
        "versions": list(draft.get("versions") or []),
        "history": list(draft.get("history") or []),
        "outbound_sent": False,
        "send_status": "not_sent_manual_only",
        "updated_at": decided_at,
        "decision_note": note,
    }
    if decision == "revise":
        if not note:
            raise ValueError("revise requires a note saying what to change")
        version = int(draft.get("version") or 1) + 1
        body = _draft_body(record, revision_note=note)
        updated.update(
            {
                "status": "pending_approval",
                "version": version,
                "subject": _draft_subject(record),
                "body": body,
                "approved_at": None,
            }
        )
        updated["versions"] = (
            updated["versions"]
            + [
                {
                    "version": version,
                    "subject": updated["subject"],
                    "body": body,
                    "revision_note": note,
                    "created_at": decided_at,
                }
            ]
        )[-_MAX_VERSIONS:]
    else:
        if draft.get("status") != "pending_approval":
            raise ValueError(
                "draft is not pending_approval; revise it before "
                "another approve/reject decision"
            )
        if decision == "approve":
            # Marks approved_to_send only. Juice sends manually;
            # this code has no outbound path.
            updated.update(
                {"status": "approved_to_send", "approved_at": decided_at}
            )
        else:
            updated.update({"status": "rejected", "approved_at": None})
    updated["history"] = (
        updated["history"]
        + [
            {
                "action": decision,
                "version": updated["version"],
                "note": note,
                "recorded_at": decided_at,
            }
        ]
    )[-_MAX_HISTORY:]
    return updated


def draft_fields(draft: Dict[str, Any]) -> Dict[str, Any]:
    """Lead-record fields carrying the draft and its headline state."""
    return {
        "proposal_draft": draft,
        "proposal_draft_status": draft.get("status"),
        "proposal_draft_version": draft.get("version"),
        "proposal_draft_updated_at": draft.get("updated_at"),
    }
