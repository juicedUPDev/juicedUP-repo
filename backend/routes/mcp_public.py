"""Public read-only MCP endpoint proof for ejesse.com.

Stateless Streamable-HTTP-style JSON-RPC at ``POST /mcp`` exposing only
read-only tools over already-public data: prompt catalog search/count,
the public lead-scoring rules contract, and Live/Planned process status.
No writes, no PII, no outbound calls. This is a partial proof: no SSE
stream, no sessions, no resources/prompts primitives, no auth (the data
is public), and automated/full MCP surface remains Planned.
"""

from __future__ import annotations

import json
import os
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse, Response

try:
    from backend.lead_scoring import scoring_rules
    from backend.routes.prompts import (
        _canonical_search_rows,
        _canonical_stats,
        _load_manifest,
        _summarize_prompt,
    )
except ImportError:  # pragma: no cover - flat backend/ runtime layout
    from lead_scoring import scoring_rules  # type: ignore
    from routes.prompts import (  # type: ignore
        _canonical_search_rows,
        _canonical_stats,
        _load_manifest,
        _summarize_prompt,
    )

router = APIRouter(tags=["mcp"])

PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "ejesse-public-mcp", "version": "0.1.0-proof"}
MAX_BODY_BYTES = 16_384
MAX_SEARCH_LIMIT = 20
RATE_WINDOW_SECONDS = 60.0
MAX_RATE_BUCKETS = 2048

_RATE_BUCKETS: Dict[str, Deque[float]] = {}

_ALLOWED_ORIGINS = frozenset(
    {
        "https://ejesse.com",
        "https://www.ejesse.com",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    }
)

# Mirrors /process + docs/PROCESS_DAG.md Live/Planned discipline. Partial
# items stay under "planned" with their built-in-code state spelled out.
PROCESS_STATUS: Dict[str, Any] = {
    "live": [
        "lead intake + scoring gates (>=100 enterprise, 60-99 warm, "
        "<60 self-serve, 4.50x proposal gate, zero-trust outbound)",
        "Neon Postgres durable lead store (in-memory fallback only)",
        "enterprise alerts via Resend + IFTTT push",
        "nurture re-score, quarantine/human review, proposal draft loop",
        "inference router in public consult chat + Prompt Finder",
        "446-entry SST catalog search (395 prompts + 51 governed SKILL.md packages)",
        "public read-only MCP endpoint proof (this endpoint, partial)",
    ],
    "planned": [
        "verified Masterlist/XP card-progress issuance (HMAC proof "
        "layer built in code, partial; no issuer, no sheet sync live)",
        "automatic Learn scoring-weight tuning (report + proposals "
        "built for human approval, partial; applies nothing)",
        "automated nurture sending/sequencing (manual draft-only "
        "queue built in code, partial; sending stays manual)",
        "canvas video renderer/publish adapters (SVG preview built; "
        "publishable stays false)",
        "direct Sheets lead logging verification (Apps Script webhook "
        "HTTP 401, no row landed; not live)",
        "full MCP surface (SSE/sessions, resources, prompts, auth) "
        "beyond this read-only proof",
        "pgvector/RRF RAG vault (migration not run; no vector store "
        "wired in production)",
    ],
    "note": "Planned means not live in production; partial items are "
    "built in code but not wired end to end.",
}


def _tool(name: str, description: str, properties: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    }


TOOLS: List[Dict[str, Any]] = [
    _tool(
        "prompt_search",
        "Search the public 446-entry SST catalog (395 prompts + "
        "51 governed SKILL.md packages; not 446 prompts) by keyword. Returns "
        "catalog summaries only (no template bodies). Read-only.",
        {
            "query": {"type": "string", "maxLength": 200},
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_SEARCH_LIMIT,
                "default": 5,
            },
        },
    ),
    _tool(
        "prompt_count",
        "Count canonical entries in the SST catalog (446 entries = "
        "395 prompts + 51 governed SKILL.md packages), with category "
        "totals. Read-only.",
        {},
    ),
    _tool(
        "lead_scoring_rules",
        "Public lead-scoring contract: gates, bands, routes, caps. "
        "No lead data, no PII. Read-only.",
        {},
    ),
    _tool(
        "process_status",
        "Live vs Planned process status, mirroring ejesse.com/process. "
        "Planned items are not live. Read-only.",
        {},
    ),
]


def reset_rate_limiter() -> None:
    """Reset in-memory rate-limit buckets (used by automated tests)."""
    _RATE_BUCKETS.clear()


def _get_rate_limit() -> int:
    raw = os.getenv("MCP_RATE_LIMIT_PER_MINUTE", "60").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 60


def _client_key(request: Request) -> str:
    # X-Forwarded-For is caller-controlled unless a trusted proxy
    # overwrites it; keying on it lets a caller rotate buckets at
    # will. Only honor it when the operator opts in for a proxy
    # known to set it (MCP_TRUST_FORWARDED_FOR=true), and then use
    # the rightmost entry (appended by the nearest proxy).
    if os.getenv("MCP_TRUST_FORWARDED_FOR", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")
        last = forwarded[-1].strip() if forwarded else ""
        if last:
            return last
    return request.client.host if request.client else "unknown"


def _rate_limit_retry_after(request: Request) -> Optional[int]:
    """Record this request; return Retry-After seconds if over limit."""
    now = time.monotonic()
    key = _client_key(request)
    if key not in _RATE_BUCKETS and len(_RATE_BUCKETS) >= MAX_RATE_BUCKETS:
        expired = [
            k
            for k, dq in _RATE_BUCKETS.items()
            if not dq or (now - dq[-1]) >= RATE_WINDOW_SECONDS
        ]
        for k in expired:
            _RATE_BUCKETS.pop(k, None)
        while len(_RATE_BUCKETS) >= MAX_RATE_BUCKETS:
            _RATE_BUCKETS.pop(next(iter(_RATE_BUCKETS)), None)
    bucket = _RATE_BUCKETS.setdefault(key, deque())
    while bucket and (now - bucket[0]) >= RATE_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= _get_rate_limit():
        return max(1, int(RATE_WINDOW_SECONDS - (now - bucket[0])))
    bucket.append(now)
    return None


def _error(
    request_id: Any,
    code: int,
    message: str,
    http_status: int = status.HTTP_200_OK,
    headers: Optional[Dict[str, str]] = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        headers=headers or {},
        content={
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        },
    )


def _result(request_id: Any, result: Dict[str, Any]) -> JSONResponse:
    return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": result})


def _prompt_search(arguments: Dict[str, Any]) -> Dict[str, Any]:
    query = arguments.get("query", "")
    limit = arguments.get("limit", 5)
    if not isinstance(query, str) or len(query) > 200:
        raise ValueError("query must be a string of at most 200 characters")
    if not isinstance(limit, int) or isinstance(limit, bool):
        raise ValueError("limit must be an integer")
    limit = max(1, min(limit, MAX_SEARCH_LIMIT))
    terms = query.strip().lower().split()
    matches = [
        row[0]
        for row in _canonical_search_rows()
        if all(term in row[5] for term in terms)
    ]
    return {
        "query": query,
        "total": len(matches),
        "prompts": [_summarize_prompt(p) for p in matches[:limit]],
        "read_only": True,
    }


def _prompt_count() -> Dict[str, Any]:
    manifest = _load_manifest()
    entries = manifest.get("prompts", [])
    skill_entries = sum(
        1
        for p in entries
        if p.get("category") == "Skills" or str(p.get("id", "")).startswith("skill.")
    )
    return {
        # Legacy field name: value is the entry count (446), i.e.
        # 395 prompts + 51 governed SKILL.md packages, not 446 prompts.
        "canonical_prompts": len(entries),
        "canonical_entries": len(entries),
        "prompt_entries": len(entries) - skill_entries,
        "skill_entries": skill_entries,
        "catalog_status": manifest.get("catalog_status", ""),
        "bundle_sha256": manifest.get("bundle_sha256", ""),
        "categories": _canonical_stats()["categories"],
        "read_only": True,
    }


def _call_tool(name: Any, arguments: Any) -> Dict[str, Any]:
    if not isinstance(name, str):
        raise ValueError("tool name must be a string")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ValueError("tool arguments must be an object")
    if name == "prompt_search":
        payload = _prompt_search(arguments)
    elif name == "prompt_count":
        payload = _prompt_count()
    elif name == "lead_scoring_rules":
        payload = {**scoring_rules(), "read_only": True}
    elif name == "process_status":
        payload = {**PROCESS_STATUS, "read_only": True}
    else:
        raise KeyError(name)
    return {
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "structuredContent": payload,
        "isError": False,
    }


def _initialize(params: Dict[str, Any]) -> Dict[str, Any]:
    requested = params.get("protocolVersion")
    version = requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
    return {
        "protocolVersion": version,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": SERVER_INFO,
        "instructions": "Read-only proof endpoint over public ejesse.com "
        "data. No writes, no PII. Planned items are not live.",
    }


@router.get("/mcp", include_in_schema=False)
async def mcp_get() -> Response:
    """No SSE stream in this proof; clients must POST JSON-RPC."""
    return _error(
        None,
        -32000,
        "GET/SSE not supported; POST JSON-RPC to /mcp",
        http_status=status.HTTP_405_METHOD_NOT_ALLOWED,
        headers={"Allow": "POST"},
    )


def _preflight(request: Request) -> Optional[Response]:
    """Origin allowlist + rate limit; return an error response or None."""
    origin = request.headers.get("origin", "").strip()
    if origin and origin not in _ALLOWED_ORIGINS:
        return _error(
            None,
            -32000,
            "Origin not allowed",
            http_status=status.HTTP_403_FORBIDDEN,
        )
    retry_after = _rate_limit_retry_after(request)
    if retry_after is not None:
        return _error(
            None,
            -32000,
            "Rate limit exceeded for MCP endpoint. Please retry shortly.",
            http_status=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
        )
    return None


def _valid_request_id(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            return False
        return True
    return False


def _nesting_too_deep(body: bytes) -> bool:
    """True when JSON bracket nesting exceeds a safe bound.

    Deeply nested JSON can hit RecursionError in json.loads or
    downstream handling, so bound it before the parser.
    """
    depth = 0
    in_string = False
    escaped = False
    for byte in body:
        char = chr(byte)
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > 100:
                return True
        elif char in "]}":
            depth -= 1
    return False


def _parse_payload(body: bytes):
    """Return (payload, error_response); exactly one is not None.

    Payload may be one request object or a JSON-RPC batch list
    (MCP 2025-03-26 requires receiving batches).
    """
    if len(body) > MAX_BODY_BYTES:
        return None, _error(
            None,
            -32600,
            "Request body too large",
            http_status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    if _nesting_too_deep(body):
        return None, _error(None, -32700, "Parse error")
    try:
        payload = json.loads(body) if body else None
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, _error(None, -32700, "Parse error")
    items = payload if isinstance(payload, list) else [payload]
    if not items:
        return None, _error(None, -32600, "Invalid Request")
    for item in items:
        error = _validate_item(item)
        if error is not None:
            return None, error
    return payload, None


def _validate_item(item: Any) -> Optional[Response]:
    if not isinstance(item, dict) or item.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid Request")
    if "id" in item and not _valid_request_id(item["id"]):
        return _error(None, -32600, "Invalid Request id")
    request_id = item.get("id")
    if not isinstance(item.get("method"), str):
        return _error(request_id, -32600, "Invalid Request")
    # params, when supplied, must be an object: falsy non-objects
    # (false/0/"") are invalid, not an empty object.
    if "params" in item and not isinstance(item["params"], dict):
        return _error(request_id, -32602, "Invalid params")
    return None


def _dispatch(method: str, params: Dict[str, Any], request_id: Any) -> Response:
    if method == "initialize":
        return _result(request_id, _initialize(params))
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": TOOLS})
    if method == "tools/call":
        try:
            return _result(
                request_id,
                _call_tool(params.get("name"), params.get("arguments")),
            )
        except KeyError:
            return _error(request_id, -32602, "Unknown tool")
        except ValueError as exc:
            return _error(request_id, -32602, str(exc))
    return _error(request_id, -32601, "Method not found")


async def _read_body_limited(request: Request) -> Optional[bytes]:
    """Stream the body with a hard byte cap; None when over cap."""
    chunks: List[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/mcp")
async def mcp_endpoint(request: Request) -> Response:
    """Stateless MCP-compatible JSON-RPC, read-only tools only."""
    preflight_error = _preflight(request)
    if preflight_error is not None:
        return preflight_error
    body = await _read_body_limited(request)
    if body is None:
        return _error(
            None,
            -32600,
            "Request body too large",
            http_status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    payload, parse_error = _parse_payload(body)
    if parse_error is not None:
        return parse_error
    items = payload if isinstance(payload, list) else [payload]
    # Each contained request counts toward the rate limit (the
    # preflight already counted the first).
    for _ in items[1:]:
        retry_after = _rate_limit_retry_after(request)
        if retry_after is not None:
            return _error(
                None,
                -32000,
                "Rate limit exceeded for MCP endpoint. Please retry shortly.",
                http_status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
            )
    responses = []
    for item in items:
        # Notifications (no id) get no response entry, per MCP.
        if "id" not in item:
            continue
        result = _dispatch(item["method"], item.get("params") or {}, item["id"])
        responses.append(json.loads(result.body))
    if not responses:
        return Response(status_code=status.HTTP_202_ACCEPTED)
    if isinstance(payload, list):
        return JSONResponse(content=responses)
    return JSONResponse(content=responses[0])
