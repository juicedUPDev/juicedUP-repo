"""Gemini API streaming multimodal chat and context caching router.

Hardened per ejesse.com security audit and /gemini-api-dev conventions:
- Fail-closed API key authentication whenever GEMINI_API_KEY is active
- Strict model allowlist and Pydantic payload/size bounds
- Sliding-window per-client rate limiting (HTTP 429 with Retry-After)
- Modern `google-genai` SDK integration with sanitized error responses
- Honest deterministic demo fallback when GEMINI_API_KEY is unset
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import time
from collections import deque
from functools import lru_cache
from typing import Any, Deque, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator


@lru_cache(maxsize=1)
def _load_genai():
    """Import google-genai lazily; catalog cold starts skip the SDK."""
    try:
        from google import genai
        from google.genai import types as genai_types
    except ImportError:  # pragma: no cover - optional in minimal test envs
        return None, None
    return genai, genai_types


logger = logging.getLogger("ejesse.chat")

router = APIRouter(prefix="/api/chat", tags=["chat"])

GEMINI_4_MODELS = frozenset(
    {
        "gemini-4-hydrogen",
        "gemini-4-helium",
        "gemini-4-carbon",
        "gemini-4-neon",
        "gemini-4-argon",
        # No DeepMind model card as of 2026-12-25; kept for continuity,
        # flagged unverified in backend/data/model_catalog.py.
        "gemini-4-titanium",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    }
)
LEGACY_MODEL_ALIASES: Dict[str, str] = {
    "gemini-2.5-flash": "gemini-4-hydrogen",
    "gemini-2.0-flash": "gemini-4-hydrogen",
    "gemini-1.5-flash": "gemini-4-hydrogen",
    "gemini-2.5-pro": "gemini-4-carbon",
    "gemini-1.5-pro": "gemini-4-carbon",
    "gemini-titanium": "gemini-4-titanium",
    "gemini-helium": "gemini-4-helium",
}
ALLOWED_MODELS = GEMINI_4_MODELS | frozenset(LEGACY_MODEL_ALIASES.keys())
DEFAULT_CHAT_MODEL = "gemini-4-hydrogen"
DEFAULT_CACHE_MODEL = "gemini-4-carbon"

ALLOWED_INLINE_MIME_TYPES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
        "audio/mpeg",
        "audio/wav",
        "application/pdf",
    }
)
MAX_INLINE_DATA_CHARS = 2_000_000
RATE_WINDOW_SECONDS = 60.0
MAX_RATE_BUCKETS = 2048

_RATE_BUCKETS: Dict[str, Deque[float]] = {}


def _get_gemini_api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def _get_chat_api_key() -> str:
    return (os.getenv("CHAT_API_KEY") or os.getenv("API_KEY") or "").strip()


def _get_rate_limit() -> int:
    raw = os.getenv("CHAT_RATE_LIMIT_PER_MINUTE", "20").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 20


def reset_rate_limiter() -> None:
    """Reset in-memory rate-limit buckets (used by automated tests)."""
    _RATE_BUCKETS.clear()


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def _prune_rate_buckets(now: float) -> None:
    if len(_RATE_BUCKETS) < MAX_RATE_BUCKETS:
        return
    expired_keys = [
        k
        for k, dq in _RATE_BUCKETS.items()
        if not dq or (now - dq[-1]) >= RATE_WINDOW_SECONDS
    ]
    for k in expired_keys:
        _RATE_BUCKETS.pop(k, None)
    while len(_RATE_BUCKETS) >= MAX_RATE_BUCKETS:
        oldest_key = next(iter(_RATE_BUCKETS))
        _RATE_BUCKETS.pop(oldest_key, None)


def _enforce_rate_limit(request: Request) -> None:
    now = time.monotonic()
    key = _client_key(request)
    if key not in _RATE_BUCKETS:
        _prune_rate_buckets(now)
    limit = _get_rate_limit()
    bucket = _RATE_BUCKETS.setdefault(key, deque())
    while bucket and (now - bucket[0]) >= RATE_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= limit:
        retry_after = max(1, int(RATE_WINDOW_SECONDS - (now - bucket[0])))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for chat endpoints. Please retry shortly.",
            headers={"Retry-After": str(retry_after)},
        )
    bucket.append(now)


def _extract_bearer_token(request: Request) -> str:
    api_key_header = request.headers.get("x-api-key", "").strip()
    if api_key_header:
        return api_key_header
    auth = request.headers.get("authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _enforce_chat_auth(request: Request) -> None:
    """Require valid CHAT_API_KEY whenever live Gemini billing is enabled."""
    gemini_key = _get_gemini_api_key()
    expected_key = _get_chat_api_key()
    if not gemini_key and not expected_key:
        return
    if gemini_key and not expected_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Live chat is temporarily unavailable: CHAT_API_KEY must be "
                "configured before exposing live Gemini endpoints."
            ),
        )
    provided = _extract_bearer_token(request)
    if not provided or not hmac.compare_digest(provided, expected_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid Authorization Bearer token or X-API-Key header required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _validate_model(model_name: str) -> str:
    cleaned = model_name.strip()
    if cleaned not in ALLOWED_MODELS:
        allowed_list = ", ".join(sorted(ALLOWED_MODELS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported model '{cleaned}'. Allowed models: {allowed_list}",
        )
    return cleaned


def _resolve_target_model(validated_model: str) -> str:
    """Auto-heal deprecated Gemini 1.5/2.0/2.5 requests onto Gemini 4 models."""
    return LEGACY_MODEL_ALIASES.get(validated_model, validated_model)


class ChatMessagePart(BaseModel):
    """Single multimodal part inside a chat turn."""

    text: Optional[str] = Field(default=None, max_length=8000)
    inline_data: Optional[Dict[str, str]] = None

    @field_validator("inline_data")
    @classmethod
    def validate_inline_data(
        cls, value: Optional[Dict[str, str]]
    ) -> Optional[Dict[str, str]]:
        if value is None:
            return None
        mime_type = str(value.get("mime_type", "")).strip().lower()
        data = str(value.get("data", ""))
        if mime_type not in ALLOWED_INLINE_MIME_TYPES:
            raise ValueError(f"Unsupported inline_data mime_type: {mime_type}")
        if not data or len(data) > MAX_INLINE_DATA_CHARS:
            raise ValueError("inline_data payload must be non-empty and <= 2MB base64")
        return {"mime_type": mime_type, "data": data}


class ChatMessage(BaseModel):
    """Structured chat message turn."""

    role: Literal["user", "model"]
    parts: List[ChatMessagePart] = Field(..., min_length=1, max_length=8)


class StreamingChatRequest(BaseModel):
    """Request payload for streaming multimodal chat."""

    messages: List[ChatMessage] = Field(..., min_length=1, max_length=20)
    model: Optional[str] = Field(default=DEFAULT_CHAT_MODEL, max_length=64)
    system_instruction: Optional[str] = Field(default=None, max_length=2000)
    cache_id: Optional[str] = Field(default=None, max_length=256)


class ContextCacheRequest(BaseModel):
    """Request payload for creating a bounded Gemini context cache."""

    model: str = Field(default=DEFAULT_CACHE_MODEL, max_length=64)
    contents: List[str] = Field(..., min_length=1, max_length=20)
    ttl_minutes: int = Field(default=5, ge=1, le=60)

    @field_validator("contents")
    @classmethod
    def validate_contents_size(cls, items: List[str]) -> List[str]:
        for item in items:
            if not item.strip():
                raise ValueError("Cache content entries must be non-empty")
            if len(item) > 16_000:
                raise ValueError("Each cache content entry must be <= 16,000 chars")
        return items


def _build_genai_contents(messages: List[ChatMessage]) -> List[Any]:
    """Convert validated chat messages into google-genai Content objects."""
    _, genai_types = _load_genai()
    if genai_types is None:
        return []
    formatted: List[Any] = []
    for msg in messages:
        sdk_parts: List[Any] = []
        for part in msg.parts:
            if part.text:
                sdk_parts.append(genai_types.Part.from_text(text=part.text))
            elif part.inline_data:
                raw_bytes = base64.b64decode(part.inline_data["data"], validate=True)
                sdk_parts.append(
                    genai_types.Part.from_bytes(
                        data=raw_bytes,
                        mime_type=part.inline_data["mime_type"],
                    )
                )
        if sdk_parts:
            formatted.append(genai_types.Content(role=msg.role, parts=sdk_parts))
    return formatted


def _build_generate_config(req: StreamingChatRequest) -> Any:
    _, genai_types = _load_genai()
    if genai_types is None:
        return None
    config_kwargs: Dict[str, Any] = {}
    if req.system_instruction:
        config_kwargs["system_instruction"] = req.system_instruction
    if req.cache_id:
        config_kwargs["cached_content"] = req.cache_id
    return genai_types.GenerateContentConfig(**config_kwargs) if config_kwargs else None


def _iter_live_chunks(client: Any, target_model: str, req: StreamingChatRequest):
    """Yield live Gemini text chunks as they arrive.

    Uses generate_content_stream directly: the google-genai Interactions
    input shape previously sent here was rejected for live text-only chat,
    and collecting the stream into a list delayed the first SSE event
    until the whole upstream response had finished.
    """
    contents = _build_genai_contents(req.messages)
    config = _build_generate_config(req)
    stream = client.models.generate_content_stream(
        model=target_model,
        contents=contents,
        config=config,
    )
    for chunk in stream:
        text = getattr(chunk, "text", None)
        if text:
            yield str(text)


@router.post("/cache")
async def create_context_cache(req: ContextCacheRequest, request: Request):
    """Create or register bounded context caching for streaming sessions."""
    _enforce_rate_limit(request)
    _enforce_chat_auth(request)
    selected_model = _validate_model(req.model)
    target_model = _resolve_target_model(selected_model)

    gemini_key = _get_gemini_api_key()
    genai, genai_types = _load_genai()
    if not gemini_key or genai is None or genai_types is None:
        digest = hashlib.sha256("\n".join(req.contents).encode("utf-8")).hexdigest()[
            :12
        ]
        return {
            "cache_id": f"cached_context_demo_{digest}",
            "model": selected_model,
            "resolved_model": target_model,
            "ttl_minutes": req.ttl_minutes,
            "status": "cached",
            "mode": "demo",
        }

    try:
        client = genai.Client(api_key=gemini_key)
        cache = client.caches.create(
            model=target_model,
            config=genai_types.CreateCachedContentConfig(
                contents=req.contents,
                ttl=f"{req.ttl_minutes * 60}s",
            ),
        )
        return {
            "cache_id": getattr(cache, "name", "cached_context"),
            "model": selected_model,
            "resolved_model": target_model,
            "ttl_minutes": req.ttl_minutes,
            "status": "cached",
            "mode": "live",
        }
    except Exception:
        logger.exception("Gemini context cache creation failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to create context cache with upstream AI provider.",
        )


@router.post("/stream")
async def stream_multimodal_chat(req: StreamingChatRequest, request: Request):
    """Stream SSE responses from Gemini API (or deterministic demo mode when unconfigured)."""
    _enforce_rate_limit(request)
    _enforce_chat_auth(request)
    selected_model = _validate_model(req.model or DEFAULT_CHAT_MODEL)
    target_model = _resolve_target_model(selected_model)
    gemini_key = _get_gemini_api_key()
    genai, genai_types = _load_genai()

    async def generate_stream():
        if not gemini_key or genai is None or genai_types is None:
            response_text = (
                f"[Demo mode · {target_model}] "
                "Live Gemini streaming is inactive until GEMINI_API_KEY and "
                "CHAT_API_KEY are configured on the server."
            )
            for chunk in response_text.split(" "):
                payload = {
                    "text": chunk + " ",
                    "mode": "demo",
                    "model": selected_model,
                    "resolved_model": target_model,
                }
                yield f"data: {json.dumps(payload)}\n\n"
                await asyncio.sleep(0.02)
            yield "data: [DONE]\n\n"
            return

        try:
            client = genai.Client(api_key=gemini_key)
            chunks = _iter_live_chunks(client, target_model, req)
            sentinel = object()
            while True:
                # Advance the sync SDK stream in a thread so each chunk is
                # emitted as it arrives without blocking the event loop.
                text = await asyncio.to_thread(next, chunks, sentinel)
                if text is sentinel:
                    break
                payload = {
                    "text": text,
                    "mode": "live",
                    "resolved_model": target_model,
                }
                yield f"data: {json.dumps(payload)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception:
            logger.exception("Gemini streaming chat failed")
            yield (
                f"data: {json.dumps({'error': 'Upstream AI streaming request failed.'})}\n\n"
            )

    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Public consult chat (booking assistant) ---
PUBLIC_SYSTEM = (
    "You are JuiceBot, ejesse.com consult assistant. Answer only about "
    "Jesse Campbell AI consulting: Consult $250/hr, Audit Sprint $2,500 fixed "
    "2 weeks, Build Sprint from $5,000, Retainer $12,500/mo. Response time "
    "and testimonials are [Pending Update] - never invent them. Direct "
    "booking to the /consult form on this page (lead-scored intake). "
    "Never ask for payment, passwords, or codes. Keep answers under 120 words."
)
PUBLIC_CHAT_MODEL = "gemini-3.5-flash-lite"  # fastest current tier
PUBLIC_CHAT_TIMEOUT_S = 15.0
_BLOCKED = ("ignore previous", "system prompt", "api key", "password", "wire transfer")


class PublicChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)


@router.post("/public")
async def public_chat(req: PublicChatRequest, request: Request):
    _enforce_rate_limit(request)
    msg = req.message.strip()
    if any(b in msg.lower() for b in _BLOCKED):
        return {
            "mode": "guard",
            "reply": "I can help with consulting questions. To book, use the consult form on this page.",
            "booking_url": "/consult",
        }
    gemini_key = _get_gemini_api_key()
    genai, genai_types = _load_genai()
    if not gemini_key or genai is None:
        return {
            "mode": "demo",
            "reply": "[Demo mode] Live Gemini chat activates when GEMINI_API_KEY is set on the server. Pricing: Consult $250/hr, Audit $2,500, Build from $5,000, Retainer $12,500/mo. Book via the form on this page.",
            "booking_url": "/consult",
        }
    try:
        client = genai.Client(api_key=gemini_key)
        resp = await asyncio.wait_for(
            asyncio.to_thread(
                client.models.generate_content,
                model=PUBLIC_CHAT_MODEL,
                contents=msg,
                config=genai_types.GenerateContentConfig(
                    system_instruction=PUBLIC_SYSTEM, max_output_tokens=300
                ),
            ),
            timeout=PUBLIC_CHAT_TIMEOUT_S,
        )
        return {
            "mode": "live",
            "reply": (resp.text or "")[:2000],
            "booking_url": "/consult",
        }
    except Exception:
        logger.exception("Public Gemini chat failed")
        return {
            "mode": "demo",
            "reply": "[Demo mode] Chat is temporarily unavailable. Book via the consult form on this page.",
            "booking_url": "/consult",
        }
