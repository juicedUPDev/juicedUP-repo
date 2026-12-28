"""Scaled Python prompt router: inverted index, cache, batch, metrics.

Synthetic catalog only -- no dependence on the live manifest count.
"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "inference_router", ROOT / "backend/inference_router.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

PROMPTS = [
    {
        "id": "coding.debug",
        "title": "Debug root cause",
        "description": "debug a bug from logs",
        "category": "coding",
        "tags": ["debug"],
        "variables": [{"name": "logs"}],
    },
    {
        "id": "business.swot",
        "title": "SWOT analysis",
        "description": "strengths weaknesses opportunities threats",
        "category": "business",
        "tags": [],
        "variables": [],
    },
    {
        "id": "writing.story",
        "title": "Story draft",
        "description": "write a narrative fiction story",
        "category": "writing",
        "tags": [],
        "variables": [],
    },
]


def test_inverted_index_candidates_only():
    index = mod.RouterIndex(PROMPTS)
    assert index.postings["debug"] == [0]
    results = index.route("debug a bug")
    assert results[0]["id"] == "coding.debug"
    assert results[0]["matched_terms"]


def test_synonym_expansion_and_min_score_clarify():
    index = mod.RouterIndex(PROMPTS)
    assert index.route("fix this bug")[0]["id"] == "coding.debug"
    assert index.route("debug", min_score=999) == []
    assert index.metrics()["clarifies"] == 1


def test_batch_cache_and_metrics():
    index = mod.RouterIndex(PROMPTS)
    batches = index.route_batch(["swot strengths", "story narrative", "swot strengths"])
    assert [b[0]["id"] for b in batches] == [
        "business.swot",
        "writing.story",
        "business.swot",
    ]
    metrics = index.metrics()
    assert metrics["catalog_prompts"] == 3
    assert metrics["cache_hits"] == 1
    assert metrics["routes"] == 3
    assert metrics["latency_ms"]["p95"] >= 0
    assert "swot strengths" not in str(metrics)  # queries never in metrics
