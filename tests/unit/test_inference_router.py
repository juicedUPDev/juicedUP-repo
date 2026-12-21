"""Inference Model port: TF-IDF router, /api/route, /studio page.

The 10 labeled cases are the eval harness ported from the Space,
re-grounded on the real 386-prompt catalog. Release bar for the wider
30-case JuiceBot suite stays 26/30 overall, 8/9 adversarial clean;
this harness asserts top-1 at default weights for its 10 cases.
"""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

repo_root = Path(__file__).resolve().parents[2]
backend_path = repo_root / "backend"
for path in (str(repo_root), str(backend_path)):
    if path not in sys.path:
        sys.path.insert(0, path)

from backend.app import app  # noqa: E402
from backend.inference_router import get_index  # noqa: E402

client = TestClient(app)

LABELED_CASES = [
    (
        "plan a data analysis for a dataset and business question",
        "analysis.data-analysis-plan",
    ),
    (
        "swot strengths weaknesses opportunities threats strategy",
        "analysis.swot",
    ),
    (
        "find root cause of a business problem with 5 whys",
        "analysis.business-root-cause",
    ),
    (
        "compare options with a weighted decision matrix",
        "analysis.decision-matrix",
    ),
    (
        "turn meeting notes into action items with owners and deadlines",
        "business.meeting-action-items",
    ),
    (
        "review my code change for correctness and security",
        "coding.code-review",
    ),
    ("debug a bug from symptoms and logs", "coding.debug-root-cause"),
    ("write unit tests for edge cases", "coding.write-unit-tests"),
    (
        "refactor code for readability without changing behavior",
        "coding.refactor-readability",
    ),
    (
        "go to market launch strategy pricing channels",
        "business.go-to-market-strategy",
    ),
]


@pytest.mark.parametrize("query,expected_id", LABELED_CASES)
def test_router_top1_labeled_cases(query, expected_id):
    results = get_index().route(query, limit=5)
    assert results, f"no results for {query!r}"
    assert results[0]["id"] == expected_id
    assert results[0]["confidence"] == 1.0
    assert results[0]["matched_terms"]


def test_route_endpoint_shape_and_catalog_size():
    response = client.post(
        "/api/route", json={"query": "debug a bug from symptoms and logs"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["catalog_prompts"] == 386
    assert data["weights"] == {"title": 3.0, "description": 1.0, "id": 2.0}
    assert data["results"][0]["id"] == "coding.debug-root-cause"
    assert data["latency_ms"] >= 0
    for result in data["results"]:
        assert 0 < result["confidence"] <= 1.0
        assert result["matched_terms"]


def test_route_endpoint_custom_weights_and_limit():
    response = client.post(
        "/api/route",
        json={
            "query": "swot analysis",
            "weights": {"title": 5, "description": 0.5, "id": 1},
            "limit": 3,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["weights"]["title"] == 5
    assert len(data["results"]) <= 3
    assert data["results"][0]["id"] == "analysis.swot"


def test_route_endpoint_rejects_empty_query():
    assert client.post("/api/route", json={"query": ""}).status_code == 422


def test_router_no_match_returns_empty():
    assert get_index().route("zzqqxxyy nonexistentterm") == []


# Dec 20 adversarial port: negation + abstention (Space eval 9/9).
ADVERSARIAL_CASES = [
    ("not a code review critique the argument", "analysis.argument-critique"),
    (
        "skip the business plan strengths weaknesses opportunities threats",
        "analysis.swot",
    ),
    ("user stories not marketing copy", "business.product-requirements-doc"),
    ("pricing strategy channels", "business.go-to-market-strategy"),
    ("meeting notes dropped action items", "business.meeting-action-items"),
]


@pytest.mark.parametrize("query,expected_id", ADVERSARIAL_CASES)
def test_router_adversarial_cases(query, expected_id):
    results = get_index().route(query, limit=5)
    assert results and results[0]["id"] == expected_id


def test_router_abstains_on_generic_only():
    meta = get_index().route_with_meta("plan my wedding")
    assert meta["abstained"] is True
    assert meta["results"] == []


def test_route_endpoint_reports_negation_and_abstention():
    response = client.post(
        "/api/route",
        json={"query": "not a code review critique the argument"},
    )
    data = response.json()
    assert data["negated_terms"] == ["code", "review"]
    assert data["abstained"] is False
    response = client.post("/api/route", json={"query": "plan my wedding"})
    data = response.json()
    assert data["abstained"] is True
    assert data["results"] == []


def test_studio_page_renders_honest_labeling():
    response = client.get("/studio")
    assert response.status_code == 200
    assert "Prompt Studio" in response.text
    assert "386 catalog" in response.text
    assert "91 OMEGA verified canon" in response.text
    assert "jesse@ejesse.com" in response.text
    assert "spreadsheets" not in response.text


def test_sitemap_includes_studio():
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert "/studio" in response.text
    assert "/cards" in response.text
    assert "/docs" in response.text
