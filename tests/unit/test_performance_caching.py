"""Performance caching regressions: featured data parsed once, public
read-only card/prompt payloads carry cache headers and stay correct."""

from fastapi.testclient import TestClient

from backend.app import (
    _load_cards_overview,
    _load_featured_cards,
    _load_featured_prompts,
    app,
)


def test_featured_prompts_cached_and_copied():
    first = _load_featured_prompts(12)
    second = _load_featured_prompts(12)
    assert first == second
    assert len(first) == 12
    first[0]["title"] = "mutated"
    assert _load_featured_prompts(12)[0]["title"] != "mutated"


def test_featured_cards_and_overview_cached_and_copied():
    assert _load_featured_cards(12) == _load_featured_cards(12)
    overview = _load_cards_overview()
    assert overview["card_count"] == 138
    assert overview["spreadsheet_url"] == ""
    overview["card_count"] = 0
    assert _load_cards_overview()["card_count"] == 138


def test_public_card_reads_have_cache_headers():
    with TestClient(app) as client:
        for path in ("/api/cards", "/api/cards/presets", "/api/cards/HH001"):
            response = client.get(path)
            assert response.status_code == 200
            assert "s-maxage=3600" in response.headers["cache-control"]


def test_prompt_stats_and_categories_cache_headers():
    with TestClient(app) as client:
        stats = client.get("/api/prompts/stats")
        assert stats.status_code == 200
        assert stats.json()["canonical_prompts"] == 386
        assert "s-maxage=3600" in stats.headers["cache-control"]
        categories = client.get("/api/prompts/categories")
        assert categories.status_code == 200
        assert categories.json()["categories"]
        assert "s-maxage=3600" in categories.headers["cache-control"]
