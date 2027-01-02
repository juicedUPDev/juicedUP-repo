"""Verified card-progress proof: HMAC-gated label, points unchanged.

Progress verifies only with a valid signature over email + card_ids +
count under CARD_PROGRESS_PROOF_SECRET. Secret unset, proof missing,
or signature wrong all fail closed to self-reported. Verified earns
the same capped points -- it is a trust label, not a multiplier.
The Masterlist/XP sync that would issue proofs remains Planned.
"""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.card_progress_proof import (  # noqa: E402
    sign_card_progress_proof,
    verify_card_progress_proof,
)
from backend.lead_scoring import validate_card_ids  # noqa: E402

client = TestClient(app)
SECRET = "test-proof-secret"


@pytest.fixture(autouse=True)
def _memory_store(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("CARD_PROGRESS_PROOF_SECRET", raising=False)


def _payload(email, **overrides):
    base = {
        "query": "Architecture consultation for our agent workflow rollout",
        "topic": "AI architecture consultation",
        "contact_email": email,
        "organization": "Org",
        "role": "manager",
    }
    base.update(overrides)
    return base


def test_validate_card_ids_rejects_unknown_and_duplicate():
    assert validate_card_ids(["hh050", "HH001"]) == ["HH001", "HH050"]
    for bad in (["HH139"], ["HH000"], ["XX001"], ["HH001", "hh001"], [5]):
        with pytest.raises(ValueError):
            validate_card_ids(bad)


def test_verify_fails_closed_without_secret_or_proof(monkeypatch):
    proof = sign_card_progress_proof("a@corp.example", ["HH001"], 1, SECRET)
    # Secret unset: even a well-formed proof cannot verify.
    assert verify_card_progress_proof("a@corp.example", ["HH001"], 1, proof) == {
        "verified": False,
        "status": "not_configured",
    }
    monkeypatch.setenv("CARD_PROGRESS_PROOF_SECRET", SECRET)
    assert verify_card_progress_proof("a@corp.example", ["HH001"], 1, None) == {
        "verified": False,
        "status": "missing_proof",
    }
    assert verify_card_progress_proof(
        "a@corp.example", ["HH001"], 1, "v1." + "0" * 64
    ) == {"verified": False, "status": "invalid_proof"}
    # Proof binds email, ids, and count: changing any breaks it.
    assert not verify_card_progress_proof("b@corp.example", ["HH001"], 1, proof)[
        "verified"
    ]
    assert not verify_card_progress_proof(
        "a@corp.example", ["HH001", "HH002"], 1, proof
    )["verified"]
    assert verify_card_progress_proof("a@corp.example", ["HH001"], 1, proof) == {
        "verified": True,
        "status": "verified",
    }


def test_intake_verified_proof_labels_without_extra_points(monkeypatch):
    monkeypatch.setenv("CARD_PROGRESS_PROOF_SECRET", SECRET)
    email = f"proof-{uuid4().hex[:8]}@corp.example"
    ids = [f"HH{i:03d}" for i in range(1, 16)]
    proof = sign_card_progress_proof(email, ids, 15, SECRET)
    response = client.post(
        "/api/v1/consultations",
        json=_payload(
            email, cards_implemented=15, card_ids=ids, card_progress_proof=proof
        ),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["card_progress_verified"] is True
    assert body["card_progress_verification_status"] == "verified"
    assert body["card_progress_points"] == 15  # same cap as self-reported

    # Return brief without proof keeps the verified label via priors.
    again = client.post("/api/v1/consultations", json=_payload(email))
    assert again.json()["card_progress_verified"] is True

    # A larger unverified claim on top demotes the label, cap unchanged.
    inflated = client.post(
        "/api/v1/consultations", json=_payload(email, cards_implemented=138)
    )
    body = inflated.json()
    assert body["card_progress_verified"] is False
    assert body["card_progress_verification_status"] == "partially_verified"
    assert body["card_progress_points"] == 15


def test_intake_unverified_when_secret_unset_or_proof_bad(monkeypatch):
    email = f"proof-{uuid4().hex[:8]}@corp.example"
    proof = sign_card_progress_proof(email, ["HH001"], 1, SECRET)
    # No secret configured: fail closed, still scored self-reported.
    response = client.post(
        "/api/v1/consultations",
        json=_payload(
            email,
            cards_implemented=1,
            card_ids=["HH001"],
            card_progress_proof=proof,
        ),
    )
    body = response.json()
    assert body["card_progress_verified"] is False
    assert body["card_progress_verification_status"] == "not_configured"
    assert body["card_progress_points"] == 5

    monkeypatch.setenv("CARD_PROGRESS_PROOF_SECRET", SECRET)
    bad = client.post(
        "/api/v1/consultations",
        json=_payload(
            f"proof-{uuid4().hex[:8]}@corp.example",
            cards_implemented=1,
            card_ids=["HH001"],
            card_progress_proof="v1." + "f" * 64,
        ),
    )
    assert bad.json()["card_progress_verified"] is False
    assert bad.json()["card_progress_verification_status"] == "invalid_proof"


def test_intake_rejects_duplicate_card_ids():
    response = client.post(
        "/api/v1/consultations",
        json=_payload(
            f"proof-{uuid4().hex[:8]}@corp.example",
            card_ids=["HH001", "hh001"],
        ),
    )
    assert response.status_code == 422
