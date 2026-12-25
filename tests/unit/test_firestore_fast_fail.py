"""Firestore must fail fast to in-memory when unconfigured.

Regression: production lead intake hung 15-90s+ because the ADC fallback
initialized lazily and every operation stalled on credential lookups.
"""

import time

import backend.config as config


def test_init_firebase_none_without_credentials(monkeypatch):
    monkeypatch.delenv("FIREBASE_CREDENTIALS_PATH", raising=False)
    monkeypatch.delenv("FIREBASE_USE_ADC", raising=False)
    config._init_firebase.cache_clear()
    start = time.time()
    assert config._init_firebase() is None
    assert time.time() - start < 2
    config._init_firebase.cache_clear()


def test_store_consultation_falls_back_on_any_firestore_error(monkeypatch):
    import backend.routes.v1 as v1

    class Boom:
        def __init__(self, *a):
            raise ConnectionError("metadata server unreachable")

    monkeypatch.setattr(v1, "FirestoreService", Boom)
    record = {"id": "c_test_fast_fail", "created_at": "2026-12-25T00:00:00Z"}
    start = time.time()
    stored = v1._store_consultation(record)
    assert stored["id"] == "c_test_fast_fail"
    assert v1.CONSULTATIONS["c_test_fast_fail"] is record
    assert time.time() - start < 2
