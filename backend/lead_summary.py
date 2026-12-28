"""Admin State-of-the-Union summary over lead records (pure, no PII).

Aggregates merged lead records (Neon Postgres is the durable store;
Firestore/in-memory fallback copies merge in upstream) into counts
only: last-24h / last-7d volume by tier, route, and quarantine
status, pending human-review and proposal-draft queues, recorded
outcomes, and alert / Sheets-log delivery status counts. No contact
email, organization, role, topic, query, note, or draft body ever
leaves this module -- the endpoint is admin-only *and* PII-free, so
the daily State of the Union can quote it safely.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, Optional


def _parse_created_at(record: Dict[str, Any]) -> Optional[datetime]:
    raw = str(record.get("created_at") or "").replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _bucket(record: Dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = record.get(key)
        if value:
            return str(value)
    return "unknown"


def _window(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    rows = list(records)
    return {
        "total": len(rows),
        "by_tier": dict(Counter(_bucket(r, "lead_tier") for r in rows)),
        "by_route": dict(
            Counter(_bucket(r, "route_band", "route") for r in rows)
        ),
        "by_quarantine_status": dict(
            Counter(
                _bucket(r, "quarantine_status") if r.get("quarantine_status")
                else "none"
                for r in rows
            )
        ),
    }


def build_lead_summary(
    records: Iterable[Dict[str, Any]],
    *,
    now: Optional[datetime] = None,
    generated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Counts-only summary; ``now`` is injectable for tests."""
    rows = [r for r in records if isinstance(r, dict)]
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    def _within(delta: timedelta) -> list:
        cutoff = moment - delta
        return [
            r
            for r in rows
            if (created := _parse_created_at(r)) is not None
            and cutoff <= created <= moment
        ]

    outcomes = Counter(
        str(r["outcome_status"])
        for r in rows
        if r.get("outcome_status") in ("won", "lost", "override")
    )
    decided = outcomes["won"] + outcomes["lost"]
    won_value = sum(
        float(r["outcome_value_usd"])
        for r in rows
        if r.get("outcome_status") == "won" and r.get("outcome_value_usd")
    )
    return {
        "generated_at": generated_at
        or moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "pii_included": False,
        "leads_scanned": len(rows),
        "windows": {
            "last_24h": _window(_within(timedelta(hours=24))),
            "last_7d": _window(_within(timedelta(days=7))),
        },
        "pending": {
            "quarantine_review": sum(
                1 for r in rows if r.get("quarantine_status") == "quarantined"
            ),
            "proposal_drafts": sum(
                1
                for r in rows
                if r.get("proposal_draft_status") == "pending_approval"
            ),
        },
        "outcomes": {
            "counts": {
                "won": outcomes["won"],
                "lost": outcomes["lost"],
                "override": outcomes["override"],
            },
            "decided": decided,
            "win_rate": round(outcomes["won"] / decided, 4) if decided else None,
            "won_value_usd": won_value,
        },
        "delivery": {
            "alert_status": dict(
                Counter(_bucket(r, "alert_status") for r in rows)
            ),
            "sheets_log_status": dict(
                Counter(_bucket(r, "sheets_log_status") for r in rows)
            ),
        },
    }
