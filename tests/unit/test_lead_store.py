"""Postgres lead store: SQL shape + fallback wiring, no live DB."""

import json
import sys
import types

import backend.lead_store as lead_store


class FakeConn:
    def __init__(self, rows=None):
        self.calls = []
        self.rows = rows or []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        return self

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def _install_fake(monkeypatch, conn):
    fake = types.SimpleNamespace(connect=lambda *a, **k: conn)
    monkeypatch.setitem(sys.modules, "psycopg", fake)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host/db")
    lead_store._TABLE_READY = False


def test_upsert_writes_jsonb_with_postgres_mode(monkeypatch):
    conn = FakeConn()
    _install_fake(monkeypatch, conn)
    stored = lead_store.upsert_consultation(
        {"id": "c_1", "created_at": "2026-12-25T00:00:00Z", "priority_score": 180}
    )
    assert stored["mode"] == "postgres"
    insert = [c for c in conn.calls if "INSERT INTO consultations" in c[0]][0]
    assert insert[1][0] == "c_1"
    assert json.loads(insert[1][2])["priority_score"] == 180


def test_get_list_count(monkeypatch):
    conn = FakeConn(rows=[({"id": "c_1"},), ({"id": "c_2"},)])
    _install_fake(monkeypatch, conn)
    assert lead_store.get_consultation("c_1") == {"id": "c_1"}
    assert [r["id"] for r in lead_store.list_consultations()] == ["c_1", "c_2"]
    conn.rows = [(7,)]
    assert lead_store.count_consultations() == 7


def test_not_configured_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert lead_store.configured() is False
