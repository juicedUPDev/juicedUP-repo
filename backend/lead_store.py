"""Durable lead store: Postgres (Neon) when DATABASE_URL is set.

Leads were in-memory only in production and vanished on every restart
or redeploy. When DATABASE_URL is configured, consultation records are
upserted into a `consultations` table (id + created_at + full JSONB
record) and read back from there; the alert outcome write-back updates
the same row. Any database failure raises to the caller, which falls
back to Firestore/in-memory so intake never blocks on the store.

psycopg is imported lazily so environments without DATABASE_URL (and
tests) never pay for it.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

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

    return psycopg.connect(
        os.environ["DATABASE_URL"].strip(), connect_timeout=5, autocommit=True
    )


def _ensure_table(conn) -> None:
    global _TABLE_READY
    if not _TABLE_READY:
        conn.execute(_CREATE_TABLE)
        _TABLE_READY = True


def upsert_consultation(record: Dict[str, Any]) -> Dict[str, Any]:
    """Insert or replace one consultation record; returns it as stored."""
    stored = {**record, "mode": "postgres"}
    with _connect() as conn:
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


def get_consultation(consultation_id: str) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        _ensure_table(conn)
        row = conn.execute(
            "SELECT record FROM consultations WHERE id = %s", (consultation_id,)
        ).fetchone()
    return row[0] if row else None


def list_consultations(skip: int = 0, limit: int = 10) -> List[Dict[str, Any]]:
    with _connect() as conn:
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
    with _connect() as conn:
        _ensure_table(conn)
        row = conn.execute("SELECT COUNT(*) FROM consultations").fetchone()
    return int(row[0]) if row else 0
