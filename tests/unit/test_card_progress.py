"""Card-progress re-score signal: capped, validated, carried forward.

HustleHack progress is self-reported at intake, so it is worth at
most 15 pts however it is claimed (count or card ids). Ids must be
HH001-HH138. Best prior progress carries into email-matched nurture
re-scores so progress reported once is not lost on a return brief.
Verified Masterlist/XP sync remains Planned -- nothing here trusts
the claim beyond the capped points.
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
from backend.lead_scoring import (  # noqa: E402
    CARD_PROGRESS_POINTS_CAP,
    LeadSignals,
    normalize_card_ids,
    score_lead,
    scoring_rules,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def _memory_store(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _signals(**overrides):
    base = dict(
        query="x" * 50,
        topic="general",
        contact_email="lead@corp.example",
        organization="Org",
        role="manager",
    )
    base.update(overrides)
    return LeadSignals(**base)


def _payload(**overrides):
    base = {
        "query": "Architecture consultation for our agent workflow rollout",
        "topic": "AI architecture consultation",
        "contact_email": f"cards-{uuid4().hex[:8]}@corp.example",
        "organization": "Org",
        "role": "manager",
    }
    base.update(overrides)
    return base


def test_normalize_card_ids_validates_canon_range():
    assert normalize_card_ids(
        ["hh001", "HH138", "HH139", "HH000", "XX001", "HH001", 5, None, " HH050 "]
    ) == ["HH001", "HH050", "HH138"]
    assert normalize_card_ids(None) == []
    assert normalize_card_ids([]) == []


def test_card_points_tier_and_cap():
    assert score_lead(_signals())["card_progress_points"] == 0
    assert score_lead(_signals(cards_implemented=1))["card_progress_points"] == 5
    assert score_lead(_signals(cards_implemented=4))["card_progress_points"] == 5
    assert score_lead(_signals(cards_implemented=5))["card_progress_points"] == 10
    assert score_lead(_signals(cards_implemented=14))["card_progress_points"] == 10
    full = score_lead(_signals(cards_implemented=138))
    assert full["card_progress_points"] == CARD_PROGRESS_POINTS_CAP == 15
    # Over-claiming cannot buy more than the cap, count or ids.
    over = score_lead(_signals(cards_implemented=9999))
    assert over["cards_implemented"] == 138
    assert over["card_progress_points"] == 15
    all_ids = tuple(f"HH{i:03d}" for i in range(1, 139))
    by_ids = score_lead(_signals(card_ids=all_ids))
    assert by_ids["cards_implemented"] == 138
    assert by_ids["card_progress_points"] == 15


def test_effective_count_is_max_of_claim_and_valid_ids():
    result = score_lead(
        _signals(cards_implemented=2, card_ids=("HH001", "HH002", "HH003", "bad"))
    )
    assert result["cards_implemented"] == 3
    assert result["card_ids"] == ["HH001", "HH002", "HH003"]
    breakdown = {e["rule_id"]: e["points"] for e in result["score_breakdown"]}
    assert breakdown["intent.card_progress"] == 5
    assert sum(breakdown.values()) == result["priority_score"]


def test_rules_publish_card_progress_contract():
    rules = scoring_rules()
    assert rules["card_progress"]["points_cap"] == 15
    assert "HH001-HH138" in rules["card_progress"]["card_ids"]
    assert any(r["rule_id"] == "intent.card_progress" for r in rules["rules"])


def test_intake_accepts_card_progress_and_caps_points():
    response = client.post(
        "/api/v1/consultations",
        json=_payload(cards_implemented=138, card_ids=["hh001", "HH050"]),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["cards_implemented"] == 138
    assert body["card_ids"] == ["HH001", "HH050"]
    assert body["card_progress_points"] == 15


def test_intake_rejects_invalid_card_ids_and_counts():
    for bad in (["HH139"], ["HH000"], ["nope"], ["HH001", "HH001"]):
        # Duplicates collapse in normalization but are not an error
        # unless an id itself is invalid; only invalid ids 422.
        response = client.post("/api/v1/consultations", json=_payload(card_ids=bad))
        if bad == ["HH001", "HH001"]:
            assert response.status_code == 201
            assert response.json()["card_ids"] == ["HH001"]
        else:
            assert response.status_code == 422
    response = client.post(
        "/api/v1/consultations", json=_payload(cards_implemented=139)
    )
    assert response.status_code == 422


def test_nurture_rescore_carries_prior_card_progress():
    email = f"cards-{uuid4().hex[:8]}@corp.example"
    first = client.post(
        "/api/v1/consultations",
        json=_payload(
            contact_email=email,
            card_ids=[f"HH{i:03d}" for i in range(1, 16)],
        ),
    )
    assert first.status_code == 201
    assert first.json()["card_progress_points"] == 15

    # Return brief omits card fields: progress carries forward.
    second = client.post("/api/v1/consultations", json=_payload(contact_email=email))
    assert second.status_code == 201
    body = second.json()
    assert body["is_returning_lead"] is True
    assert body["cards_implemented"] == 15
    assert body["card_progress_points"] == 15
    assert len(body["card_ids"]) == 15

    # A later, larger claim moves progress forward, never backward.
    third = client.post(
        "/api/v1/consultations",
        json=_payload(contact_email=email, cards_implemented=3),
    )
    assert third.json()["cards_implemented"] == 15


def test_intake_accepts_null_card_fields_as_no_progress():
    # Regression (PR #146): blank optional cards field sent null and
    # the whole brief 422'd. Null means no progress, not an error.
    response = client.post(
        "/api/v1/consultations",
        json=_payload(cards_implemented=None, card_ids=None),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["cards_implemented"] == 0
    assert body["card_ids"] == []
    assert body["card_progress_points"] == 0


def test_intake_accepts_blank_string_cards_implemented():
    response = client.post("/api/v1/consultations", json=_payload(cards_implemented=""))
    assert response.status_code == 201
    assert response.json()["cards_implemented"] == 0
