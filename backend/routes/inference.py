"""Inference Model API: POST /api/route over the 386-prompt catalog.

Deterministic TF-IDF routing (see backend/inference_router.py). No
storage, no PII: the query is scored in memory and not logged.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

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


@router.post("/route")
async def route_query(body: RouteRequest) -> Dict[str, Any]:
    """Rank catalog prompts for an intent query with explanations."""
    started = time.perf_counter()
    index = get_index()
    weights = body.weights.model_dump() if body.weights else None
    routed = index.route_with_meta(body.query, weights=weights, limit=body.limit)
    results = routed["results"]
    merged = dict(DEFAULT_WEIGHTS)
    if weights:
        merged.update({k: v for k, v in weights.items() if v is not None})
    return JSONResponse(
        content={
            "query": body.query,
            "catalog_prompts": len(index.prompts),
            "weights": merged,
            "results": results,
            "negated_terms": routed["negated_terms"],
            "abstained": routed["abstained"],
            "abstain_reason": routed["abstain_reason"],
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
        }
    )
