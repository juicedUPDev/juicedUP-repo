"""Durable CubeUI console snapshot store: Neon Postgres when configured.

Operator Air-Gap snapshots were process-scoped selection-replay records
and vanished on every restart or redeploy. When DATABASE_URL is set
(the same Neon database the lead store uses), operator snapshots are
persisted in a ``console_snapshots`` table (id + bucket + owner hash +
full JSONB record) and read back across processes. Any database
failure raises to the caller, which keeps the in-memory copy and
labels it ``storage: memory`` / ``durable: False`` -- a silent
fallback must never look durable.

Scope honesty: a snapshot records a console *selection* (reactor,
allotrope, staged elements, bundle hashes). Restoring one replays
that selection only; it is not a data or hosting rollback. True
release rollback stays on the Layer 2 release path guarded by
ROLLBACK_API_KEY.

psycopg is imported lazily (via lead_store's session) so environments
without DATABASE_URL never pay for it.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

try:
    from backend import lead_store
except ImportError:  # pragma: no cover - direct backend/ on sys.path
    import lead_store  # type: ignore

_TABLE_READY = False

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS console_snapshots (
    id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    bucket TEXT NOT NULL,
    owner_hash TEXT NOT NULL DEFAULT '',
    record JSONB NOT NULL
)
"""


def configured() -> bool:
    return lead_store.configured()


def _ensure_table(conn) -> None:
    global _TABLE_READY
    if not _TABLE_READY:
        conn.execute(_CREATE_TABLE)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS console_snapshots_bucket_idx "
            "ON console_snapshots (bucket, owner_hash, created_at DESC)"
        )
        _TABLE_READY = True


def save_snapshot(
    record: Dict[str, Any], bucket: str, owner_hash: str = "", keep: int = 16
) -> Dict[str, Any]:
    """Persist one snapshot record; prune older rows past ``keep``.

    Retention is per bucket/owner, matching the in-memory buckets, so
    one owner can never evict another's durable records.
    """
    stored = {**record, "storage": "postgres", "durable": True}
    with lead_store._session() as conn:
        _ensure_table(conn)
        conn.execute(
            """
            INSERT INTO console_snapshots
                (id, created_at, bucket, owner_hash, record)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (id) DO UPDATE SET record = EXCLUDED.record
            """,
            (
                stored["id"],
                stored.get("created_at"),
                bucket,
                owner_hash,
                json.dumps(stored, default=str),
            ),
        )
        conn.execute(
            """
            DELETE FROM console_snapshots
            WHERE bucket = %s AND owner_hash = %s AND id NOT IN (
                SELECT id FROM console_snapshots
                WHERE bucket = %s AND owner_hash = %s
                ORDER BY created_at DESC, id DESC LIMIT %s
            )
            """,
            (bucket, owner_hash, bucket, owner_hash, keep),
        )
    return stored


def list_snapshots(bucket: str, limit: int = 16) -> List[Dict[str, Any]]:
    """Snapshot records for one bucket, newest first."""
    with lead_store._session() as conn:
        _ensure_table(conn)
        rows = conn.execute(
            """
            SELECT record FROM console_snapshots
            WHERE bucket = %s
            ORDER BY created_at DESC, id DESC LIMIT %s
            """,
            (bucket, limit),
        ).fetchall()
    return [row[0] for row in rows]


def get_snapshot(snapshot_id: str) -> Optional[Dict[str, Any]]:
    with lead_store._session() as conn:
        _ensure_table(conn)
        row = conn.execute(
            "SELECT record FROM console_snapshots WHERE id = %s",
            (snapshot_id,),
        ).fetchone()
    return row[0] if row else None
