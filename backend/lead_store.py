"""Durable lead store: Postgres (Neon) when DATABASE_URL is set.

Leads were in-memory only in production and vanished on every restart
or redeploy. When DATABASE_URL is configured, consultation records are
stored in a `consultations` table (id + created_at + full JSONB
record) and read back from there. Postgres is not the sole source of
truth for readers: callers merge it with the Firestore/in-memory
fallback so records accepted by either store stay discoverable, and
alert outcomes are written to every configured store. Any database
failure raises to the caller, which falls back to Firestore/in-memory
so intake never blocks on the store -- except idempotent intake,
which fails closed rather than treating an unavailable Postgres as
proof a key was never accepted.

psycopg is imported lazily so environments without DATABASE_URL (and
tests) never pay for it.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

_TABLE_READY = False

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS consultations (
    id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    record JSONB NOT NULL
)
"""


def configured() -> bool:
    return bool((os.getenv("DATABASE_URL") or "").strip())


def _connect():
    import psycopg

    # No `options="-c statement_timeout=..."` startup parameter: Neon
    # pooled DATABASE_URLs go through PgBouncer in transaction mode,
    # which rejects untracked startup parameters ("unsupported startup
    # parameter in options: statement_timeout") and refuses the whole
    # connection. That silently demoted every lead to the in-memory
    # fallback after PR #118. Timeouts are set per transaction with
    # SET LOCAL in _session() instead.
    return psycopg.connect(
        os.environ["DATABASE_URL"].strip(),
        connect_timeout=5,
    )


@contextmanager
def _session():
    """One bounded transaction per store operation.

    SET LOCAL scopes statement/lock timeouts to this transaction, so
    they work through a transaction-mode pooler and never leak to the
    next client sharing the server connection. A lock wait or slow
    statement reaches the caller's fallback instead of hanging intake.
    """
    conn = _connect()
    try:
        with conn.transaction():
            conn.execute("SET LOCAL statement_timeout = '5s'")
            conn.execute("SET LOCAL lock_timeout = '5s'")
            yield conn
    finally:
        conn.close()


def _ensure_table(conn) -> None:
    global _TABLE_READY
    if not _TABLE_READY:
        conn.execute(_CREATE_TABLE)
        _TABLE_READY = True


def upsert_consultation(record: Dict[str, Any]) -> Dict[str, Any]:
    """Insert or replace one consultation record; returns it as stored."""
    stored = {**record, "mode": "postgres"}
    with _session() as conn:
        _ensure_table(conn)
        conn.execute(
            """
            INSERT INTO consultations (id, created_at, record)
            VALUES (%s, %s, %s::jsonb)
            ON CONFLICT (id) DO UPDATE SET record = EXCLUDED.record
            """,
            (
                stored["id"],
                stored.get("created_at"),
                json.dumps(stored, default=str),
            ),
        )
    return stored


def insert_consultation_if_absent(
    record: Dict[str, Any],
) -> Tuple[Dict[str, Any], bool]:
    """Atomically accept a record only if its id is unused.

    Returns (record, created). On conflict the existing row is returned
    untouched, so an idempotent retry can never overwrite the original
    lead, reset its alert status, or re-trigger delivery -- even when
    the earlier lookup raced or another store answered first.
    """
    stored = {**record, "mode": "postgres"}
    with _session() as conn:
        _ensure_table(conn)
        row = conn.execute(
            """
            INSERT INTO consultations (id, created_at, record)
            VALUES (%s, %s, %s::jsonb)
            ON CONFLICT (id) DO NOTHING
            RETURNING record
            """,
            (
                stored["id"],
                stored.get("created_at"),
                json.dumps(stored, default=str),
            ),
        ).fetchone()
        if row is not None:
            return row[0], True
        existing = conn.execute(
            "SELECT record FROM consultations WHERE id = %s", (stored["id"],)
        ).fetchone()
    if existing is None:  # row deleted between insert and select
        raise RuntimeError("consultation vanished during idempotent insert")
    return existing[0], False


def update_record_fields(
    record: Dict[str, Any], fields: Dict[str, Any]
) -> Dict[str, Any]:
    """Merge fields into the stored row, in place (JSONB ``||``).

    No schema migration: nurture re-score history/latest-score fields
    live in the record JSONB alongside the original lead fields.
    """
    updated = {**record, **fields, "mode": "postgres"}
    with _session() as conn:
        _ensure_table(conn)
        row = conn.execute(
            """
            UPDATE consultations
            SET record = record || %s::jsonb
            WHERE id = %s
            RETURNING record
            """,
            (json.dumps(fields, default=str), record["id"]),
        ).fetchone()
        if row is not None:
            return row[0]
        conn.execute(
            """
            INSERT INTO consultations (id, created_at, record)
            VALUES (%s, %s, %s::jsonb)
            ON CONFLICT (id) DO UPDATE
            SET record = consultations.record || EXCLUDED.record
            """,
            (
                updated["id"],
                updated.get("created_at"),
                json.dumps(updated, default=str),
            ),
        )
    return updated


def find_consultations_by_email(
    contact_email: str, limit: int = 50
) -> List[Dict[str, Any]]:
    """Prior leads for one contact email, newest first (nurture match)."""
    with _session() as conn:
        _ensure_table(conn)
        rows = conn.execute(
            """
            SELECT record FROM consultations
            WHERE lower(record->>'contact_email') = lower(%s)
            ORDER BY created_at DESC LIMIT %s
            """,
            (contact_email.strip(), limit),
        ).fetchall()
    return [row[0] for row in rows]


def update_alert_outcome(
    record: Dict[str, Any], outcome: Dict[str, Any]
) -> Dict[str, Any]:
    """Merge alert outcome fields into the stored row, in place.

    Only the outcome keys are written (JSONB ``||``), so a late alert
    worker holding a stale full-record snapshot cannot overwrite newer
    lead fields. If no row exists yet (the lead was accepted by a
    fallback store), the full updated record is inserted so Postgres
    readers also see the terminal status.
    """
    updated = {**record, **outcome, "mode": "postgres"}
    with _session() as conn:
        _ensure_table(conn)
        row = conn.execute(
            """
            UPDATE consultations
            SET record = record || %s::jsonb
            WHERE id = %s
            RETURNING record
            """,
            (json.dumps(outcome, default=str), record["id"]),
        ).fetchone()
        if row is not None:
            return row[0]
        conn.execute(
            """
            INSERT INTO consultations (id, created_at, record)
            VALUES (%s, %s, %s::jsonb)
            ON CONFLICT (id) DO UPDATE
            SET record = consultations.record || EXCLUDED.record
            """,
            (
                updated["id"],
                updated.get("created_at"),
                json.dumps(updated, default=str),
            ),
        )
    return updated


def get_consultation(consultation_id: str) -> Optional[Dict[str, Any]]:
    with _session() as conn:
        _ensure_table(conn)
        row = conn.execute(
            "SELECT record FROM consultations WHERE id = %s", (consultation_id,)
        ).fetchone()
    return row[0] if row else None


def list_consultations(skip: int = 0, limit: int = 10) -> List[Dict[str, Any]]:
    with _session() as conn:
        _ensure_table(conn)
        rows = conn.execute(
            """
            SELECT record FROM consultations
            ORDER BY created_at DESC LIMIT %s OFFSET %s
            """,
            (limit, skip),
        ).fetchall()
    return [row[0] for row in rows]


def count_consultations() -> int:
    with _session() as conn:
        _ensure_table(conn)
        row = conn.execute("SELECT COUNT(*) FROM consultations").fetchone()
    return int(row[0]) if row else 0


_CREATE_OUTCOMES_TABLE = """
CREATE TABLE IF NOT EXISTS lead_outcomes (
    id BIGSERIAL PRIMARY KEY,
    lead_id TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL,
    event JSONB NOT NULL
)
"""

_OUTCOMES_READY = False


def _ensure_outcomes_table(conn) -> None:
    global _OUTCOMES_READY
    _ensure_table(conn)
    if not _OUTCOMES_READY:
        conn.execute(_CREATE_OUTCOMES_TABLE)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS lead_outcomes_lead_id_idx "
            "ON lead_outcomes (lead_id, recorded_at DESC)"
        )
        _OUTCOMES_READY = True


def record_outcome(lead_id: str, event: Dict[str, Any], fields: Dict[str, Any]) -> bool:
    """Append one outcome event and merge latest fields onto the lead.

    Append-only ``lead_outcomes`` rows are the audit trail (won/lost/
    override, manual admin recording); the latest outcome fields also
    merge into the consultation record JSONB so admin read-back shows
    them without a join. Returns True when a consultation row existed
    to update; the event row is written either way.
    """
    with _session() as conn:
        _ensure_outcomes_table(conn)
        conn.execute(
            """
            INSERT INTO lead_outcomes (lead_id, recorded_at, status, event)
            VALUES (%s, %s, %s, %s::jsonb)
            """,
            (
                lead_id,
                event.get("recorded_at"),
                event.get("status"),
                json.dumps(event, default=str),
            ),
        )
        row = conn.execute(
            """
            UPDATE consultations
            SET record = record || %s::jsonb
            WHERE id = %s
            RETURNING id
            """,
            (json.dumps(fields, default=str), lead_id),
        ).fetchone()
    return row is not None


_CREATE_PROPOSAL_EVENTS_TABLE = """
CREATE TABLE IF NOT EXISTS proposal_draft_events (
    id BIGSERIAL PRIMARY KEY,
    lead_id TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    action TEXT NOT NULL,
    event JSONB NOT NULL
)
"""

_PROPOSAL_EVENTS_READY = False


def _ensure_proposal_events_table(conn) -> None:
    global _PROPOSAL_EVENTS_READY
    _ensure_table(conn)
    if not _PROPOSAL_EVENTS_READY:
        conn.execute(_CREATE_PROPOSAL_EVENTS_TABLE)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS proposal_draft_events_lead_id_idx "
            "ON proposal_draft_events (lead_id, recorded_at DESC)"
        )
        _PROPOSAL_EVENTS_READY = True


def record_proposal_event(
    lead_id: str, event: Dict[str, Any], fields: Dict[str, Any]
) -> bool:
    """Append one draft-loop event and merge latest fields onto the lead.

    Append-only ``proposal_draft_events`` rows are the audit trail
    (created/approve/revise/reject); the draft itself plus headline
    status/version fields merge into the consultation record JSONB.
    Draft-only: recording an approval sends nothing outbound.
    Returns True when a consultation row existed to update.
    """
    with _session() as conn:
        _ensure_proposal_events_table(conn)
        conn.execute(
            """
            INSERT INTO proposal_draft_events
                (lead_id, recorded_at, action, event)
            VALUES (%s, %s, %s, %s::jsonb)
            """,
            (
                lead_id,
                event.get("recorded_at"),
                event.get("action"),
                json.dumps(event, default=str),
            ),
        )
        row = conn.execute(
            """
            UPDATE consultations
            SET record = record || %s::jsonb
            WHERE id = %s
            RETURNING id
            """,
            (json.dumps(fields, default=str), lead_id),
        ).fetchone()
    return row is not None


def list_outcomes(lead_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Outcome events for one lead, newest first."""
    with _session() as conn:
        _ensure_outcomes_table(conn)
        rows = conn.execute(
            """
            SELECT event FROM lead_outcomes
            WHERE lead_id = %s
            ORDER BY recorded_at DESC, id DESC LIMIT %s
            """,
            (lead_id, limit),
        ).fetchall()
    return [row[0] for row in rows]
