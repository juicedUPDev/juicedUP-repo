"""PR #114 follow-up: leads stay visible/consistent across stores.

Postgres (DATABASE_URL), Firestore, and memory can each hold accepted
leads. Admin reads merge all three, alert outcomes write to all
three, and idempotent intake never overwrites an accepted original.
"""

import pytest

import backend.routes.v1 as v1


class FakeFirestore:
    store = {}

    def __init__(self, collection_name):
        self.collection_name = collection_name

    def create(self, document_id, payload):
        FakeFirestore.store[document_id] = dict(payload)
        return payload

    def get(self, document_id):
        found = FakeFirestore.store.get(document_id)
        return dict(found) if found else None

    def list(self, skip=0, limit=10):
        rows = sorted(
            FakeFirestore.store.values(),
            key=lambda item: item["created_at"],
            reverse=True,
        )
        return [dict(row) for row in rows[skip : skip + limit]]

    def count(self):
        return len(FakeFirestore.store)


def _lead(lead_id, created_at, **extra):
    return {
        "id": lead_id,
        "created_at": created_at,
        "alert_status": "queued",
        **extra,
    }


@pytest.fixture
def stores(monkeypatch):
    FakeFirestore.store = {}
    monkeypatch.setattr(v1, "FirestoreService", FakeFirestore)
    monkeypatch.setattr(v1, "CONSULTATIONS", {})
    monkeypatch.setattr(v1.lead_store, "configured", lambda: True)
    return monkeypatch


def test_merged_list_count_get_include_fallback_only_leads(stores):
    # Accepted into Firestore during a Postgres outage / pre-DATABASE_URL.
    FakeFirestore.store["c_fs"] = _lead("c_fs", "2026-12-26T10:00:00Z")
    v1.CONSULTATIONS["c_mem"] = _lead("c_mem", "2026-12-26T11:00:00Z")
    stores.setattr(
        v1.lead_store,
        "list_consultations",
        lambda skip=0, limit=10: [_lead("c_pg", "2026-12-26T12:00:00Z")],
    )
    stores.setattr(v1.lead_store, "get_consultation", lambda lead_id: None)

    ids = [row["id"] for row in v1._list_consultations(skip=0, limit=10)]
    assert ids == ["c_pg", "c_mem", "c_fs"]
    assert v1._count_consultations() == 3
    assert v1._get_consultation_by_id("c_fs")["id"] == "c_fs"


def test_terminal_alert_status_wins_over_queued_copy(stores):
    FakeFirestore.store["c_1"] = _lead(
        "c_1", "2026-12-26T10:00:00Z", alert_status="sent", alert_attempts=1
    )
    stores.setattr(
        v1.lead_store,
        "list_consultations",
        lambda skip=0, limit=10: [_lead("c_1", "2026-12-26T10:00:00Z")],
    )
    merged = v1._list_consultations(skip=0, limit=10)
    assert len(merged) == 1
    assert merged[0]["alert_status"] == "sent"
    assert merged[0]["alert_attempts"] == 1


def test_alert_outcome_writes_to_every_store(stores):
    record = _lead("c_1", "2026-12-26T10:00:00Z", priority_score=180)
    FakeFirestore.store["c_1"] = dict(record)
    v1.CONSULTATIONS["c_1"] = dict(record)
    written = {}
    stores.setattr(
        v1.lead_store,
        "update_alert_outcome",
        lambda rec, outcome: written.update(outcome),
    )
    stores.setattr(
        v1,
        "dispatch_alert",
        lambda rec: {
            "alert_status": "sent",
            "alert_channels": ["email"],
            "alert_attempts": 1,
            "alerted_at": "2026-12-26T10:01:00Z",
            "alert_detail": None,
        },
    )

    v1._dispatch_enterprise_alert(dict(record))

    assert written["alert_status"] == "sent"
    assert FakeFirestore.store["c_1"]["alert_status"] == "sent"
    assert FakeFirestore.store["c_1"]["priority_score"] == 180
    assert v1.CONSULTATIONS["c_1"]["alert_status"] == "sent"


def test_idempotent_store_returns_original_without_overwrite(stores):
    original = _lead("c_1", "2026-12-26T10:00:00Z", idempotency_fingerprint="abc")
    stores.setattr(
        v1.lead_store,
        "insert_consultation_if_absent",
        lambda record: (original, False),
    )
    stored, created = v1._store_consultation_idempotent(
        _lead("c_1", "2026-12-26T11:00:00Z", idempotency_fingerprint="abc")
    )
    assert created is False
    assert stored is original


def test_idempotent_store_fails_closed_when_postgres_down(stores):
    def boom(record):
        raise ConnectionError("postgres unreachable")

    stores.setattr(v1.lead_store, "insert_consultation_if_absent", boom)
    with pytest.raises(v1.LeadStoreUnavailable):
        v1._store_consultation_idempotent(_lead("c_1", "2026-12-26T10:00:00Z"))
    # Nothing was accepted into a fallback store on a guess.
    assert FakeFirestore.store == {}
    assert v1.CONSULTATIONS == {}
