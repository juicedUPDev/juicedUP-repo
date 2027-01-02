"""Admin console summary over governed systems (pure, counts only).

One admin-only read that aggregates the governed queues Juice steers
by: quarantine review, manual nurture due, proposal drafts, Learn
tuning proposals, Sheets-log failures, canvas gate posture, and MCP
status. Counts and status labels only -- no contact email,
organization, topic, query, draft body, or any other PII ever leaves
this module, so the console summary is safe to quote in the daily
State of the Union. It applies nothing and sends nothing.
"""

from __future__ import annotations

import os
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

try:
    from backend.lead_learn import build_tuning_proposals
    from backend.lead_nurture import build_nurture_queue
    from backend.lead_summary import build_lead_summary
except ImportError:  # pragma: no cover - flat backend/ import layout
    from lead_learn import build_tuning_proposals  # type: ignore
    from lead_nurture import build_nurture_queue  # type: ignore
    from lead_summary import build_lead_summary  # type: ignore

# Sheets-log statuses an admin retry can replay (see #170 retry).
SHEETS_RETRYABLE = ("failed", "queued")


def _sheets_counts(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    statuses = Counter(str(r.get("sheets_log_status") or "unknown") for r in rows)
    return {
        "by_status": dict(statuses),
        "failed": statuses.get("failed", 0),
        "queued": statuses.get("queued", 0),
        "retryable": sum(statuses.get(s, 0) for s in SHEETS_RETRYABLE),
        # Honesty: retry/idempotency is live, logging itself is not
        # verified live until a row lands (Apps Script 401). A 2xx
        # "sent" status does not prove a row was appended, so this
        # is an explicit operator setting Juice turns on only after
        # confirming a row in the sheet -- never derived from status.
        "logging_verified_live": os.getenv("SHEETS_LOGGING_VERIFIED_LIVE", "")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"},
        "retry_endpoint": "/api/v1/lead-scoring/sheets-log/retry",
    }


def build_admin_console_summary(
    records: Iterable[Dict[str, Any]],
    *,
    now: Optional[datetime] = None,
    generated_at: Optional[str] = None,
    mcp_tool_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Counts-only governed-systems summary; ``now`` injectable."""
    rows = [r for r in records if isinstance(r, dict)]
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    stamp = generated_at or moment.astimezone(timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )

    summary = build_lead_summary(rows, now=moment, generated_at=stamp)
    nurture = build_nurture_queue(rows, now=moment, generated_at=stamp, limit=1)
    learn = build_tuning_proposals(rows, generated_at=stamp)
    proposals = learn.get("proposals") or []
    tool_names = sorted(str(name) for name in (mcp_tool_names or []))

    return {
        "generated_at": stamp,
        "pii_included": False,
        "leads_scanned": len(rows),
        "queues": {
            "quarantine_review": summary["pending"]["quarantine_review"],
            "nurture_due": nurture["total_due"],
            "proposal_drafts_pending": summary["pending"]["proposal_drafts"],
            "learn_proposals_pending": len(proposals),
        },
        "sheets_log": _sheets_counts(rows),
        "learn": {
            "mode": "report_only",
            "auto_tuning": False,
            "applies_nothing": True,
            "human_approval_required": True,
            "proposals_pending": len(proposals),
            "decided_scanned": learn.get("decided_scanned", 0),
        },
        "nurture": {
            "due": nurture["total_due"],
            "draft_only": True,
            "outbound_sent": False,
            "human_approval_required": True,
        },
        "canvas_gate": {
            "publishable": False,
            "human_approval_required": True,
            "svg_preview": "admin_only",
            "video_renderer": "planned",
            "publish_adapters": "planned",
        },
        "mcp": {
            "endpoint": "/mcp",
            "mode": "read_only",
            "partial": True,
            "tools": tool_names,
            "tool_count": len(tool_names),
        },
        "windows": summary["windows"],
        "outcomes": summary["outcomes"],
        "delivery": summary["delivery"],
        "next_actions": _next_actions(summary, nurture, proposals, rows),
    }


def _next_actions(
    summary: Dict[str, Any],
    nurture: Dict[str, Any],
    proposals: List[Any],
    rows: List[Dict[str, Any]],
) -> List[str]:
    """Concrete operator picks, only for queues that are non-empty."""
    actions: List[str] = []
    if summary["pending"]["quarantine_review"]:
        actions.append("Review quarantined leads (approve/reject).")
    if nurture["total_due"]:
        actions.append("Work the manual nurture queue (draft-only).")
    if summary["pending"]["proposal_drafts"]:
        actions.append("Decide pending proposal drafts (never auto-sent).")
    if proposals:
        actions.append("Review Learn tuning proposals (report-only).")
    sheets = _sheets_counts(rows)
    if sheets["retryable"]:
        actions.append(
            "Sheets log has retryable rows; redeploy Apps Script as a "
            "new version, then admin-retry."
        )
    return actions
