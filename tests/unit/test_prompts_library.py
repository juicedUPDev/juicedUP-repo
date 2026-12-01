"""Unit tests for the merged Master Prompt Library routes on ejesse.com."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

backend_path = Path(__file__).resolve().parents[2] / "backend"
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

from app import app  # noqa: E402

client = TestClient(app)


def test_homepage_renders_ejesse_prompt_library():
    response = client.get("/")
    assert response.status_code == 200
    assert "ejesse.com" in response.text
    assert "Master Prompt Library" in response.text


def test_prompts_stats_endpoint():
    response = client.get("/api/prompts/stats")
    assert response.status_code == 200
    data = response.json()
    assert data["canonical_prompts"] == 382
    assert data["total_variables"] == 1311
    assert data["avg_quality_score"] == 100.0
    assert data["bundle_sha256"]
    assert "Coding" in data["categories"]
    assert "ejesse.com" in data["ecosystems"]


def test_prompts_list_search_and_filter():
    res_all = client.get("/api/prompts/?limit=10")
    assert res_all.status_code == 200
    body = res_all.json()
    assert body["total"] >= 382
    assert len(body["prompts"]) == 10
    assert body["has_more"] is True

    res_search = client.get("/api/prompts/?q=CARB-RTR-001")
    assert res_search.status_code == 200
    ids = [p["id"] for p in res_search.json()["prompts"]]
    assert "meta.carb-rtr-001" in ids

    res_eco = client.get("/api/prompts/?ecosystem=ejesse.com&limit=100")
    assert res_eco.status_code == 200
    assert res_eco.json()["total"] >= 40


def test_get_prompt_and_render():
    res = client.get("/api/prompts/meta.gem-arch-001")
    assert res.status_code == 200
    prompt = res.json()
    assert prompt["id"] == "meta.gem-arch-001"
    assert prompt["quality_score"] == 100
    assert "{{skill_name}}" in prompt["template"]

    render_res = client.post(
        "/api/prompts/meta.gem-arch-001/render",
        json={
            "variables": {
                "skill_name": "ejesse.com Consulting Router",
                "raw_skill_payload": "Route inbound AI architecture leads.",
            },
            "use_examples_as_fallback": True,
        },
    )
    assert render_res.status_code == 200
    rendered = render_res.json()
    assert rendered["complete"] is True
    assert "ejesse.com Consulting Router" in rendered["rendered"]
    assert "{{skill_name}}" not in rendered["rendered"]


def test_get_nonexistent_prompt_returns_404():
    res = client.get("/api/prompts/does.not-exist")
    assert res.status_code == 404
