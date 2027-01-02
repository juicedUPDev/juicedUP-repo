"""Inference Model API: POST /api/route[/batch] over the 446-entry catalog
(395 prompts + 51 governed SKILL.md packages; not 446 prompts).

Deterministic TF-IDF routing (see backend/inference_router.py). No
storage, no PII: the query is scored in memory and not logged.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

try:
    from backend.inference_router import DEFAULT_WEIGHTS, get_index
except ImportError:  # pragma: no cover - running inside backend/ directly
    from inference_router import DEFAULT_WEIGHTS, get_index

router = APIRouter(prefix="/api", tags=["inference"])


class RouteWeights(BaseModel):
    title: Optional[float] = Field(default=None, ge=0, le=10)
    description: Optional[float] = Field(default=None, ge=0, le=10)
    id: Optional[float] = Field(default=None, ge=0, le=10)


class RouteRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    weights: Optional[RouteWeights] = None
    limit: int = Field(default=5, ge=1, le=20)
    # Absolute TF-IDF floor; below it results=[] and clarify=True.
    min_score: float = Field(default=0.0, ge=0, le=100)


class RouteBatchRequest(BaseModel):
    queries: List[str] = Field(..., min_length=1, max_length=50)
    weights: Optional[RouteWeights] = None
    limit: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.0, ge=0, le=100)


@router.post("/route")
async def route_query(body: RouteRequest) -> Dict[str, Any]:
    """Rank catalog prompts for an intent query with explanations."""
    started = time.perf_counter()
    index = get_index()
    weights = body.weights.model_dump() if body.weights else None
    results = index.route(
        body.query, weights=weights, limit=body.limit, min_score=body.min_score
    )
    merged = dict(DEFAULT_WEIGHTS)
    if weights:
        merged.update({k: v for k, v in weights.items() if v is not None})
    return JSONResponse(
        content={
            "query": body.query,
            "catalog_prompts": len(index.prompts),
            "weights": merged,
            "results": results,
            "clarify": not results,
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
        }
    )


@router.post("/route/batch")
async def route_batch(body: RouteBatchRequest) -> Dict[str, Any]:
    """Route up to 50 queries against the shared index/cache."""
    started = time.perf_counter()
    index = get_index()
    weights = body.weights.model_dump() if body.weights else None
    queries = [q[:500] for q in body.queries]
    batches = index.route_batch(
        queries, weights=weights, limit=body.limit, min_score=body.min_score
    )
    return JSONResponse(
        content={
            "catalog_prompts": len(index.prompts),
            "batch": [
                {"query": q, "results": r, "clarify": not r}
                for q, r in zip(queries, batches)
            ],
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
        }
    )


@router.get("/route/metrics")
async def route_metrics() -> Dict[str, Any]:
    """Router counters/latency only; no queries are stored or returned."""
    return JSONResponse(content=get_index().metrics())
