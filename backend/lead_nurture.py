"""Manual nurture branches: warm-lead queue, draft-only, never sent.

Canon (docs/LEAD_SCORING.md): 60-99 is the warm band, routed to
morning-priority follow-up. This module turns that band into a
manual queue Juice works through the admin API:

- A warm lead becomes due 48 hours after its brief if no outcome
  (won/lost) is recorded and it is not quarantined.
- Only the newest brief per contact email queues, so a nurture
  re-score supersedes the older record instead of double-queueing.
- Each queue entry carries a deterministic draft message and a
  suggested branch by score. Drafting is automated; sending never
  is (``outbound_sent`` stays False; Juice sends manually).
- ``approve`` only marks the draft ``approved_to_send``;
  ``reject`` closes it. Either decision removes the lead from
  the queue.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

WARM_MIN = 60
WARM_MAX = 99
DUE_AFTER_HOURS = 48
NURTURE_DECISIONS = frozenset({"approve", "reject"})
_DECIDED_OUTCOMES = frozenset({"won", "lost"})
_DECIDED_STATUSES = frozenset({"approved_to_send", "rejected"})


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def branch_for_score(score: int) -> str:
    """Suggested manual branch inside the warm band."""
    if score >= 85:
        return "consult_invite"
    if score >= 70:
        return "resource_plus_checkin"
    return "resource_nudge"


def nurture_due_at(record: Dict[str, Any]) -> Optional[datetime]:
    created = _parse_ts(record.get("created_at"))
    if created is None:
        return None
    return created + timedelta(hours=DUE_AFTER_HOURS)


def nurture_eligible(record: Dict[str, Any], now: datetime) -> bool:
    """True for a due, undecided warm lead outside quarantine."""
    score = int(record.get("priority_score") or 0)
    if not WARM_MIN <= score <= WARM_MAX:
        return False
    if record.get("route_band") not in (None, "warm"):
        return False
    if record.get("quarantine_status") in ("quarantined", "rejected"):
        return False
    if record.get("outcome_status") in _DECIDED_OUTCOMES:
        return False
    if record.get("nurture_status") in _DECIDED_STATUSES:
        return False
    due = nurture_due_at(record)
    return due is not None and due <= now


def _draft_body(record: Dict[str, Any], branch: str) -> str:
    org = (record.get("organization") or "your team").strip()
    topic = (record.get("topic") or "AI architecture").strip()
    lines = [
        f"Hi {org} team,",
        "",
        f"Following up on your brief about {topic}. "
        "A few HustleHack resources map to that work: "
        "https://ejesse.com/hustlehack/resources",
        "",
    ]
    if branch == "consult_invite":
        lines.append(
            "Your brief scored close to our enterprise track -- "
            "open to a 30-minute scoping call this week?"
        )
    elif branch == "resource_plus_checkin":
        lines.append(
            "If the resources raise questions for your workflow, "
            "reply here and we can scope a short consult."
        )
    else:
        lines.append(
            "Start with the cards there; when the use case firms "
            "up, a consult can scope the build."
        )
    lines += [
        "",
        "-- Jesse (Juice), ejesse.com",
        "",
        "[DRAFT -- not sent. Human approval required before any "
        "outbound send.]",
    ]
    return "\n".join(lines)


def build_nurture_draft(record: Dict[str, Any], generated_at: str) -> Dict[str, Any]:
    """Deterministic draft-only follow-up for one warm lead."""
    score = int(record.get("priority_score") or 0)
    branch = branch_for_score(score)
    topic = (record.get("topic") or "your brief").strip()
    return {
        "status": "pending_approval",
        "branch": branch,
        "subject": f"Following up: {topic}",
        "body": _draft_body(record, branch),
        "generated_at": generated_at,
        # Zero-trust: approval marks the draft; nothing here sends.
        "outbound_sent": False,
        "send_status": "not_sent_manual_only",
    }


def build_nurture_queue(
    records: Iterable[Dict[str, Any]],
    *,
    now: datetime,
    generated_at: str,
    limit: int = 50,
) -> Dict[str, Any]:
    """Due warm leads, newest brief per email, oldest due first."""
    latest_by_email: Dict[str, Dict[str, Any]] = {}
    for record in records:
        email = str(record.get("contact_email") or "").strip().lower()
        key = email or str(record.get("id") or "")
        if not key:
            continue
        prior = latest_by_email.get(key)
        if prior is None or str(record.get("created_at") or "") > str(
            prior.get("created_at") or ""
        ):
            latest_by_email[key] = record
    due = [
        record for record in latest_by_email.values() if nurture_eligible(record, now)
    ]
    due.sort(key=lambda r: str(r.get("created_at") or ""))
    entries: List[Dict[str, Any]] = []
    for record in due[:limit]:
        due_at = nurture_due_at(record)
        entries.append(
            {
                "lead_id": record.get("id"),
                "created_at": record.get("created_at"),
                "due_at": due_at.isoformat() if due_at else None,
                "priority_score": record.get("priority_score"),
                "organization": record.get("organization"),
                "contact_email": record.get("contact_email"),
                "role": record.get("role"),
                "topic": record.get("topic"),
                "route_band": record.get("route_band"),
                "draft": build_nurture_draft(record, generated_at),
                "outbound_sent": False,
            }
        )
    return {
        "generated_at": generated_at,
        "due_after_hours": DUE_AFTER_HOURS,
        "warm_band": {"min": WARM_MIN, "max": WARM_MAX},
        "total_due": len(due),
        "data": entries,
        "outbound_sent": False,
        "human_approval_required": True,
    }


def apply_nurture_decision(
    record: Dict[str, Any],
    decision: str,
    note: Optional[str],
    decided_at: str,
    now: datetime,
) -> Dict[str, Any]:
    """Fields persisting Juice's approve/reject call; sends nothing.

    Raises ValueError on an unknown decision, an already-decided
    lead, or a lead that is not a due warm lead.
    """
    if decision not in NURTURE_DECISIONS:
        raise ValueError("decision must be one of: approve, reject")
    if record.get("nurture_status") in _DECIDED_STATUSES:
        raise ValueError("nurture draft already decided")
    if not nurture_eligible(record, now):
        raise ValueError("lead is not a due warm (60-99) nurture lead")
    draft = build_nurture_draft(record, decided_at)
    status = "approved_to_send" if decision == "approve" else "rejected"
    draft["status"] = status
    return {
        "nurture_status": status,
        "nurture_decision": decision,
        "nurture_note": note,
        "nurture_decided_at": decided_at,
        "nurture_draft": draft,
        "outbound_sent": False,
    }
