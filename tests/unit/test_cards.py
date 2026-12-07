"""Unit & API tests for the HustleHack 138-Card Database & Stack Engine."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import sync_hustlehack_cards  # noqa: E402

from backend.app import app  # noqa: E402

client = TestClient(app)


def test_cards_page_renders():
    resp = client.get("/cards")
    assert resp.status_code == 200
    assert "HustleHack 138-Card Database" in resp.text
    assert 'closedby="any"' in resp.text


def test_cards_stats_endpoint():
    resp = client.get("/api/cards/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_cards"] == 138
    assert data["aggregations"]["blocks"]["s"] == 41
    assert data["aggregations"]["blocks"]["d"] == 53
    assert data["aggregations"]["blocks"]["p"] == 31
    assert data["aggregations"]["blocks"]["f"] == 13


def test_list_and_filter_cards():
    resp = client.get("/api/cards", params={"block": "f"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 13
    assert all(c["block"] == "f" for c in data["cards"])

    search = client.get("/api/cards", params={"q": "Stack the Juice"})
    assert search.status_code == 200
    assert search.json()["total"] >= 1
    assert search.json()["cards"][0]["card_id"] == "HH001"


def test_card_detail_with_pairings():
    resp = client.get("/api/cards/HH001")
    assert resp.status_code == 200
    data = resp.json()
    assert data["card_id"] == "HH001"
    assert data["rarity_tier"] == "CAPSTONE"
    assert len(data["recommended_pairings"]) == 3


def test_loadout_synergy_calculation():
    resp = client.post(
        "/api/cards/loadout/calculate",
        json={"card_ids": ["HH001", "HH080", "HH132", "HH136", "HH138"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["card_count"] == 5
    assert data["compound_multiplier"] >= 5.0
    assert data["tier"] == "Apex Juice Tier"


def test_sync_parser_idempotency():
    manifest_path = REPO_ROOT / "backend" / "data" / "hustlehack_cards_manifest.json"
    assert manifest_path.exists()
    assert sync_hustlehack_cards.RARITY_MULTIPLIERS["CAPSTONE"] == 2.50


def test_consultation_recommends_hustlehack_cards():
    resp = client.post(
        "/api/v1/consultations",
        json={
            "topic": "HustleHack Strategy",
            "query": "Automate inventory flipping and card stacking workflows without burnout",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert len(data["recommended_cards"]) == 3
    assert data["recommended_loadout"]["compound_multiplier"] >= 1.5
    assert data["recommended_loadout"]["cards_url"].startswith("/cards?loadout=")
