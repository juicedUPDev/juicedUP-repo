"""Shared admin-auth and rate-limit guards for MPL/AIPT public POST routes.

Admin gating follows the existing LEADS_API_KEY pattern in
``backend/routes/v1.py``: fail closed with 503 when the key is not
configured, 401 when the presented key does not match. The rate limiter
follows the public MCP pattern in ``backend/routes/mcp_public.py``:
in-memory per-client buckets, and ``X-Forwarded-For`` is only honored
when the operator explicitly opts in for a trusted proxy.
"""

from __future__ import annotations

import os
import secrets
import time
from collections import deque
from typing import Deque, Dict, Optional

from fastapi import HTTPException, Request, status

RATE_WINDOW_SECONDS = 60.0
MAX_RATE_BUCKETS = 2048
DEFAULT_RATE_LIMIT_PER_MINUTE = 30

_RATE_BUCKETS: Dict[str, Deque[float]] = {}


def reset_rate_limiter() -> None:
    """Reset in-memory rate-limit buckets (used by automated tests)."""
    _RATE_BUCKETS.clear()


def require_leads_admin(x_api_key: Optional[str], authorization: Optional[str]) -> None:
    """Fail closed: require LEADS_API_KEY via X-API-Key or Bearer.

    Mirrors ``_require_leads_admin`` in ``backend/routes/v1.py`` so the
    B2B orchestrate/underwrite endpoints share one admin credential and
    one failure mode (503 unconfigured, 401 mismatch).
    """
    configured = (os.getenv("LEADS_API_KEY") or "").strip()
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin endpoint is disabled until LEADS_API_KEY is configured.",
        )
    presented = (x_api_key or "").strip()
    if not presented and authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            presented = token.strip()
    if not presented or not secrets.compare_digest(presented, configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid X-API-Key or Authorization Bearer header required.",
        )


def _get_rate_limit() -> int:
    raw = os.getenv(
        "PUBLIC_POST_RATE_LIMIT_PER_MINUTE",
        str(DEFAULT_RATE_LIMIT_PER_MINUTE),
    ).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_RATE_LIMIT_PER_MINUTE


def _client_key(request: Request) -> str:
    # X-Forwarded-For is caller-controlled unless a trusted proxy
    # overwrites it; keying on it lets a caller rotate buckets at
    # will. Only honor it when the operator opts in for a proxy known
    # to set it (PUBLIC_POST_TRUST_FORWARDED_FOR=true, or the existing
    # MCP_TRUST_FORWARDED_FOR opt-in), and then use the rightmost
    # entry (appended by the nearest proxy).
    trust = os.getenv("PUBLIC_POST_TRUST_FORWARDED_FOR", "").strip().lower()
    if not trust:
        trust = os.getenv("MCP_TRUST_FORWARDED_FOR", "").strip().lower()
    if trust in {"1", "true", "yes", "on"}:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")
        last = forwarded[-1].strip() if forwarded else ""
        if last:
            return last
    return request.client.host if request.client else "unknown"


def _prune_buckets(now: float) -> None:
    expired = [
        key
        for key, bucket in _RATE_BUCKETS.items()
        if not bucket or (now - bucket[-1]) >= RATE_WINDOW_SECONDS
    ]
    for key in expired:
        _RATE_BUCKETS.pop(key, None)
    while len(_RATE_BUCKETS) >= MAX_RATE_BUCKETS:
        _RATE_BUCKETS.pop(next(iter(_RATE_BUCKETS)), None)


def enforce_rate_limit(request: Request, bucket_name: str) -> None:
    """Record this request; raise 429 with Retry-After if over limit."""
    now = time.monotonic()
    key = f"{bucket_name}:{_client_key(request)}"
    if key not in _RATE_BUCKETS and len(_RATE_BUCKETS) >= MAX_RATE_BUCKETS:
        _prune_buckets(now)
    bucket = _RATE_BUCKETS.setdefault(key, deque())
    while bucket and (now - bucket[0]) >= RATE_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= _get_rate_limit():
        retry_after = max(1, int(RATE_WINDOW_SECONDS - (now - bucket[0])))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry shortly.",
            headers={"Retry-After": str(retry_after)},
        )
    bucket.append(now)
