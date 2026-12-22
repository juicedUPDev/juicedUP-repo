"""FastMCP & Google GenAI synthesis routes for the AI Periodic Table (03.GENAI / BIB-710.PT72)."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:  # pragma: no cover - optional in minimal test envs
    genai = None  # type: ignore[assignment]
    genai_types = None  # type: ignore[assignment]

try:
    from backend.data.periodic_table_ai import (
        CATALOG_METADATA,
        COMPLEXITY_ROWS,
        FUNCTIONAL_FAMILIES,
        PERIODIC_TABLE_ELEMENTS,
        REACTION_PRESETS,
        build_reference_genai_blueprint,
        compute_catalog_sha256,
        evaluate_staged_stack,
        get_element_dossier,
        propose_elements_for_goal,
        synthesize_ai_compound,
    )
    from backend.routes.chat import (
        ALLOWED_MODELS,
        DEFAULT_CHAT_MODEL,
        LEGACY_MODEL_ALIASES,
        _enforce_chat_auth,
        _enforce_rate_limit,
        _get_gemini_api_key,
    )
except ImportError:
    from data.periodic_table_ai import (
        CATALOG_METADATA,
        COMPLEXITY_ROWS,
        FUNCTIONAL_FAMILIES,
        PERIODIC_TABLE_ELEMENTS,
        REACTION_PRESETS,
        build_reference_genai_blueprint,
        compute_catalog_sha256,
        evaluate_staged_stack,
        get_element_dossier,
        propose_elements_for_goal,
        synthesize_ai_compound,
    )
    from routes.chat import (
        ALLOWED_MODELS,
        DEFAULT_CHAT_MODEL,
        LEGACY_MODEL_ALIASES,
        _enforce_chat_auth,
        _enforce_rate_limit,
        _get_gemini_api_key,
    )

logger = logging.getLogger("ejesse.periodic_table_ai")

router = APIRouter(
    prefix="/api/v1/mcp",
    tags=["mcp", "periodic-table-ai", "genai"],
)


class PeriodicTableDispatchRequest(BaseModel):
    """Payload for validating and dispatching a staged AI Periodic Table stack to FastMCP."""

    elements: List[str] = Field(
        ...,
        min_length=1,
        max_length=17,
        description="List of AI Periodic Table element symbols (e.g. ['PR', 'RG', 'GR']).",
    )
    hh050_cleared: bool = Field(
        default=False,
        description="Whether the HH050 governance gate is cleared for f-Block elements.",
    )
    intent: str = Field(
        default="compile-skill-stack-plan",
        min_length=1,
        max_length=240,
        description="High-level architectural intent for the staged stack.",
    )
    target_ecosystem: str = Field(
        default="ejesse.com",
        min_length=1,
        max_length=64,
        description="Target ecosystem for FastMCP execution.",
    )


class PeriodicTableSynthesizeRequest(BaseModel):
    """Payload for GenAI-powered AI Periodic Table architecture synthesis."""

    elements: List[str] = Field(
        ...,
        min_length=1,
        max_length=17,
        description="Staged AI Periodic Table element symbols.",
    )
    hh050_cleared: bool = Field(
        default=False,
        description="Whether the HH050 governance gate is cleared for f-Block elements.",
    )
    use_case: str = Field(
        default="Enterprise citation-locked RAG and agent workflow",
        min_length=3,
        max_length=600,
        description="Target application or architectural problem statement.",
    )
    model: str = Field(
        default=DEFAULT_CHAT_MODEL,
        description="Gemini 4 model to route synthesis through.",
    )

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in ALLOWED_MODELS:
            raise ValueError(
                f"Model '{cleaned}' is not in the allowlist: {sorted(ALLOWED_MODELS)}"
            )
        return LEGACY_MODEL_ALIASES.get(cleaned, cleaned)


def _sign_payload(raw_bytes: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _post_upstream(
    url: str, body_bytes: bytes, signature: Optional[str]
) -> Dict[str, Any]:
    parsed_url = urllib.parse.urlparse(url)
    if parsed_url.scheme not in {"https", "http"} or not parsed_url.netloc:
        return {
            "ok": False,
            "http_status": 400,
            "error": "MAYPO_FASTMCP_URL must use http:// or https:// with a valid host",
        }

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "ejesse-periodic-table-ai/2026.4.0",
        "X-MPL-Call-Number": CATALOG_METADATA["call_number"],
    }
    if signature:
        headers["X-MPL-Signature-256"] = signature

    req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:  # nosec B310
            raw_resp = resp.read().decode("utf-8", errors="replace")
            try:
                parsed: Any = json.loads(raw_resp) if raw_resp else {}
            except json.JSONDecodeError:
                parsed = {"raw": raw_resp[:1024]}
            return {
                "ok": 200 <= resp.status < 300,
                "http_status": resp.status,
                "body": parsed,
            }
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")[:512]
        return {
            "ok": False,
            "http_status": exc.code,
            "error": err_text or str(exc),
        }
    except urllib.error.URLError as exc:
        return {
            "ok": False,
            "http_status": 502,
            "error": str(exc.reason),
        }


def _validate_and_evaluate(
    elements: List[str], hh050_cleared: bool
) -> tuple[Optional[JSONResponse], Dict[str, Any]]:
    """Validate element symbols and enforce HH050 f-Block governance gate."""
    evaluation = evaluate_staged_stack(symbols=elements, hh050_cleared=hh050_cleared)

    if evaluation["unknown_symbols"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "status": "INVALID_ELEMENTS",
                "unknown_symbols": evaluation["unknown_symbols"],
                "message": (
                    "Unknown AI Periodic Table element symbol(s): "
                    + ", ".join(evaluation["unknown_symbols"])
                ),
            },
        )

    if not evaluation["staged_symbols"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "status": "EMPTY_STACK",
                "message": "Stage at least one AI Periodic Table element before proceeding.",
            },
        )

    if evaluation["blocked"]:
        return (
            JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "status": "HH050_GATE_LOCKED",
                    "call_number": CATALOG_METADATA["call_number"],
                    "hh050_cleared": False,
                    "blocked_elements": evaluation["f_block_symbols"],
                    "message": (
                        "f-Block elements require HH050 clearance before GenAI synthesis "
                        "or FastMCP dispatch. Clear the HH050 governance gate and retry."
                    ),
                    "diagnostics": evaluation,
                },
            ),
            evaluation,
        )

    return None, evaluation


def _run_live_genai_synthesis(
    gemini_key: str,
    model_name: str,
    evaluation: Dict[str, Any],
    use_case: str,
) -> str:
    """Invoke google-genai synchronously (run inside asyncio.to_thread)."""
    if genai is None or genai_types is None:
        raise RuntimeError("google-genai SDK is not installed")
    client = genai.Client(api_key=gemini_key)
    prompt = (
        f"Synthesize a concise, production-ready AI architecture blueprint for the "
        f"Periodic Table of AI compound [{evaluation['reaction_formula']}] "
        f"({CATALOG_METADATA['call_number']}).\n"
        f"Use case: {use_case}\n"
        f"Deployment tier: {evaluation['deployment_tier']}\n"
        f"Active bonds: {', '.join(evaluation['active_bonds']) or 'none'}\n"
        f"Diagnostics warnings: {json.dumps(evaluation['warnings'])}\n"
        "Include: (1) Executive Architecture Summary, (2) Data & Control Flow, "
        "(3) Governance & HH050 Controls, and (4) Verification Checklist."
    )
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=genai_types.GenerateContentConfig(
            system_instruction=(
                "You are the ejesse.com AI Periodic Table Architect (03.GENAI / BIB-710.PT72). "
                "Enforce Zero-Trust governance and cite exact element symbols."
            ),
            temperature=0.2,
        ),
    )
    return str(getattr(response, "text", "") or "").strip()


@router.get("/periodic-table-ai")
async def get_periodic_table_ai_catalog() -> Dict[str, Any]:
    """Return the canonical 17-element AI Periodic Table catalog, presets, and GenAI/FastMCP state."""
    upstream_url = os.getenv("MAYPO_FASTMCP_URL", "").strip()
    hmac_secret = os.getenv("MPL_WEBHOOK_HMAC_SECRET", "").strip()
    gemini_configured = bool(_get_gemini_api_key())
    return {
        "metadata": CATALOG_METADATA,
        "catalog_sha256": compute_catalog_sha256(),
        "rows": COMPLEXITY_ROWS,
        "families": FUNCTIONAL_FAMILIES,
        "elements": PERIODIC_TABLE_ELEMENTS,
        "reaction_presets": REACTION_PRESETS,
        "genai": {
            "sdk": "google-genai",
            "live_configured": gemini_configured,
            "mode": "live_genai" if gemini_configured else "reference_synthesis",
            "default_model": DEFAULT_CHAT_MODEL,
        },
        "fastmcp": {
            "upstream_configured": bool(upstream_url),
            "hmac_configured": bool(hmac_secret),
            "mode": "live_upstream" if upstream_url else "dry_run",
        },
    }


@router.get("/periodic-table-ai/elements/{symbol}")
async def get_periodic_table_ai_element(symbol: str) -> Dict[str, Any]:
    """Return full element dossier, chemical bonds, antipatterns, and compatible presets."""
    dossier = get_element_dossier(symbol)
    if not dossier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"AI Periodic Table element '{symbol}' not found.",
        )
    return dossier


@router.post("/periodic-table-ai/synthesize")
async def synthesize_periodic_table_ai_stack(
    request: Request,
    payload: PeriodicTableSynthesizeRequest,
):
    """Synthesize a full AI Periodic Table architecture blueprint using google-genai (or reference mode)."""
    _enforce_rate_limit(request)
    _enforce_chat_auth(request)

    blocked_resp, evaluation = _validate_and_evaluate(
        payload.elements, payload.hh050_cleared
    )
    if blocked_resp is not None:
        return blocked_resp

    use_case = payload.use_case.strip()
    blueprint = build_reference_genai_blueprint(evaluation, use_case, payload.model)
    gemini_key = _get_gemini_api_key()
    generated_narrative: Optional[str] = None
    mode = "reference_synthesis"

    if gemini_key:
        try:
            generated_narrative = await asyncio.to_thread(
                _run_live_genai_synthesis,
                gemini_key,
                payload.model,
                evaluation,
                use_case,
            )
            if generated_narrative:
                mode = "live_genai"
        except Exception as exc:
            logger.warning(
                "Live google-genai synthesis fell back to reference: %s", exc
            )

    return {
        "status": "SYNTHESIZED",
        "mode": mode,
        "model": payload.model,
        "call_number": CATALOG_METADATA["call_number"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "diagnostics": evaluation,
        "blueprint": blueprint,
        "genai_narrative": generated_narrative or blueprint["executive_summary"],
    }


@router.post("/periodic-table-ai/synthesize/stream")
async def stream_synthesize_periodic_table_ai_stack(
    request: Request,
    payload: PeriodicTableSynthesizeRequest,
):
    """Stream GenAI Periodic Table architecture synthesis over Server-Sent Events (SSE)."""
    _enforce_rate_limit(request)
    _enforce_chat_auth(request)

    blocked_resp, evaluation = _validate_and_evaluate(
        payload.elements, payload.hh050_cleared
    )
    if blocked_resp is not None:
        return blocked_resp

    use_case = payload.use_case.strip()
    blueprint = build_reference_genai_blueprint(evaluation, use_case, payload.model)
    gemini_key = _get_gemini_api_key()

    async def event_stream() -> AsyncIterator[str]:
        mode = "live_genai" if gemini_key else "reference_synthesis"
        yield (
            "data: "
            + json.dumps(
                {
                    "type": "meta",
                    "mode": mode,
                    "model": payload.model,
                    "formula": evaluation["reaction_formula"],
                    "deployment_tier": evaluation["deployment_tier"],
                }
            )
            + "\n\n"
        )

        if gemini_key:
            try:
                narrative = await asyncio.to_thread(
                    _run_live_genai_synthesis,
                    gemini_key,
                    payload.model,
                    evaluation,
                    use_case,
                )
                for chunk in narrative.splitlines(keepends=True):
                    yield "data: " + json.dumps(
                        {"type": "chunk", "text": chunk}
                    ) + "\n\n"
            except Exception as exc:
                logger.warning("Streaming google-genai fallback triggered: %s", exc)
                yield (
                    "data: "
                    + json.dumps(
                        {
                            "type": "chunk",
                            "text": blueprint["executive_summary"] + "\n",
                        }
                    )
                    + "\n\n"
                )
        else:
            sections = [
                f"## Compound: {blueprint['reaction_formula']}\n",
                f"{blueprint['executive_summary']}\n\n",
                "### Recommended Protocols\n"
                + "\n".join(f"- {p}" for p in blueprint["recommended_protocols"])
                + "\n\n",
                "### Governance Checklist\n"
                + "\n".join(f"- {c}" for c in blueprint["governance_checklist"])
                + "\n",
            ]
            for sec in sections:
                yield "data: " + json.dumps({"type": "chunk", "text": sec}) + "\n\n"
                await asyncio.sleep(0.01)

        yield (
            "data: "
            + json.dumps(
                {
                    "type": "done",
                    "status": "SYNTHESIZED",
                    "blueprint": blueprint,
                    "diagnostics": evaluation,
                }
            )
            + "\n\n"
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/periodic-table-ai")
async def dispatch_periodic_table_ai_mcp(payload: PeriodicTableDispatchRequest):
    """Validate HH050 f-Block gates, run diagnostics, and dispatch to FastMCP (or DRY_RUN_VALIDATED)."""
    blocked_resp, evaluation = _validate_and_evaluate(
        payload.elements, payload.hh050_cleared
    )
    if blocked_resp is not None:
        return blocked_resp

    timestamp = datetime.now(timezone.utc).isoformat()
    envelope = {
        "call_number": CATALOG_METADATA["call_number"],
        "blueprint_id": CATALOG_METADATA["blueprint_id"],
        "intent": payload.intent.strip(),
        "target_ecosystem": payload.target_ecosystem.strip(),
        "hh050_cleared": payload.hh050_cleared,
        "elements": evaluation["staged_symbols"],
        "reaction_formula": evaluation["reaction_formula"],
        "active_bonds": evaluation["active_bonds"],
        "deployment_tier": evaluation["deployment_tier"],
        "skill_stack_plan": evaluation["skill_stack_plan"],
        "dispatched_at": timestamp,
    }
    raw_bytes = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    payload_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    upstream_url = os.getenv("MAYPO_FASTMCP_URL", "").strip()
    hmac_secret = os.getenv("MPL_WEBHOOK_HMAC_SECRET", "").strip()
    signature = _sign_payload(raw_bytes, hmac_secret) if hmac_secret else None

    if not upstream_url:
        return {
            "status": "DRY_RUN_VALIDATED",
            "mode": "dry_run",
            "call_number": CATALOG_METADATA["call_number"],
            "upstream_configured": False,
            "hmac_signed": bool(signature),
            "payload_sha256": payload_sha256,
            "dispatched_at": timestamp,
            "message": (
                "FastMCP payload validated in dry-run mode. Set MAYPO_FASTMCP_URL and "
                "MPL_WEBHOOK_HMAC_SECRET in Vercel to enable live upstream dispatch."
            ),
            "diagnostics": evaluation,
            "envelope": envelope,
        }

    upstream_result = await asyncio.to_thread(
        _post_upstream, upstream_url, raw_bytes, signature
    )
    if not upstream_result["ok"]:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "status": "UPSTREAM_DISPATCH_FAILED",
                "mode": "live_upstream",
                "call_number": CATALOG_METADATA["call_number"],
                "upstream_configured": True,
                "hmac_signed": bool(signature),
                "payload_sha256": payload_sha256,
                "upstream_http_status": upstream_result["http_status"],
                "error": upstream_result.get("error", "Upstream FastMCP error"),
                "diagnostics": evaluation,
            },
        )

    return {
        "status": "UPSTREAM_DISPATCHED",
        "mode": "live_upstream",
        "call_number": CATALOG_METADATA["call_number"],
        "upstream_configured": True,
        "hmac_signed": bool(signature),
        "payload_sha256": payload_sha256,
        "dispatched_at": timestamp,
        "upstream_http_status": upstream_result["http_status"],
        "upstream_response": upstream_result.get("body", {}),
        "diagnostics": evaluation,
    }


MAX_SYNTHESIZED_COMPOUNDS = 64
_COMPOUND_REGISTRY: Dict[str, Dict[str, Any]] = {}


class CompoundSynthesizeRequest(BaseModel):
    """Request payload to synthesize a brand-new Generative AI Compound from elements or a goal."""

    goal: str = Field(
        ...,
        min_length=3,
        max_length=600,
        description="Natural-language description of the Generative AI compound to synthesize.",
    )
    elements: Optional[List[str]] = Field(
        default=None,
        max_length=17,
        description="Optional explicit element symbols; omit to let GenAI auto-select optimal elements.",
    )
    hh050_cleared: bool = Field(
        default=False,
        description="Whether HH050 clearance is active for f-Block elements.",
    )
    model: str = Field(
        default=DEFAULT_CHAT_MODEL,
        description="Gemini 4 model to route compound synthesis through.",
    )
    custom_name: Optional[str] = Field(
        default=None,
        max_length=120,
        description="Optional custom name for the synthesized Generative AI compound.",
    )

    @field_validator("model")
    @classmethod
    def validate_compound_model(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in ALLOWED_MODELS:
            raise ValueError(
                f"Model '{cleaned}' is not in the allowlist: {sorted(ALLOWED_MODELS)}"
            )
        return LEGACY_MODEL_ALIASES.get(cleaned, cleaned)


def _store_compound(compound: Dict[str, Any]) -> None:
    """Persist synthesized compound in bounded LIFO/FIFO in-memory lab registry."""
    cid = compound["id"]
    if (
        cid not in _COMPOUND_REGISTRY
        and len(_COMPOUND_REGISTRY) >= MAX_SYNTHESIZED_COMPOUNDS
    ):
        oldest = next(iter(_COMPOUND_REGISTRY))
        _COMPOUND_REGISTRY.pop(oldest, None)
    _COMPOUND_REGISTRY[cid] = compound


def _run_live_genai_compound_invention(
    gemini_key: str,
    model_name: str,
    compound: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Ask google-genai to invent a novel compound name, emergent thesis, and rationale."""
    if genai is None or genai_types is None:
        return None
    client = genai.Client(api_key=gemini_key)
    prompt = (
        "You are an AI Periodic Table Chemist (03.GENAI / BIB-710.PT72). "
        f"Given elements {compound['elements']} ({compound['molecular_formula']}) for goal "
        f"'{compound['goal']}', return JSON with keys: "
        '"name" (short evocative compound name), '
        '"emergent_thesis" (2-sentence explanation of the emergent AI behavior), '
        'and "novel_capabilities" (array of 3 concise capability strings).'
    )
    resp = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.35,
        ),
    )
    raw = str(getattr(resp, "text", "") or "").strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, dict) else None


@router.get("/periodic-table-ai/compounds")
async def list_synthesized_compounds() -> Dict[str, Any]:
    """List newly synthesized Generative AI Compounds in the Lab Registry."""
    items = list(reversed(_COMPOUND_REGISTRY.values()))
    return {
        "total": len(items),
        "max_capacity": MAX_SYNTHESIZED_COMPOUNDS,
        "compounds": items,
    }


@router.post("/periodic-table-ai/compounds/synthesize")
async def synthesize_new_ai_compound(
    request: Request,
    payload: CompoundSynthesizeRequest,
):
    """Auto-select or combine Periodic Table elements into a new Generative AI Compound."""
    _enforce_rate_limit(request)
    _enforce_chat_auth(request)

    goal = payload.goal.strip()
    auto_selected = not payload.elements
    chosen_elements = (
        list(payload.elements)
        if payload.elements
        else propose_elements_for_goal(goal, hh050_cleared=payload.hh050_cleared)
    )

    blocked_resp, _ = _validate_and_evaluate(chosen_elements, payload.hh050_cleared)
    if blocked_resp is not None:
        return blocked_resp

    compound = synthesize_ai_compound(
        symbols=chosen_elements,
        hh050_cleared=payload.hh050_cleared,
        goal=goal,
        model_name=payload.model,
        custom_name=payload.custom_name,
    )
    compound["auto_selected_elements"] = auto_selected
    compound["synthesized_at"] = datetime.now(timezone.utc).isoformat()
    compound["synthesis_mode"] = "reference_chemistry"

    gemini_key = _get_gemini_api_key()
    if gemini_key:
        try:
            enrichment = await asyncio.to_thread(
                _run_live_genai_compound_invention,
                gemini_key,
                payload.model,
                compound,
            )
            if enrichment:
                if not payload.custom_name and enrichment.get("name"):
                    compound["name"] = str(enrichment["name"])[:120]
                if enrichment.get("emergent_thesis"):
                    compound["emergent_thesis"] = str(enrichment["emergent_thesis"])
                if isinstance(enrichment.get("novel_capabilities"), list):
                    compound["emergent_properties"] = [
                        str(x) for x in enrichment["novel_capabilities"][:5]
                    ]
                compound["synthesis_mode"] = "live_genai"
        except Exception as exc:
            logger.warning("Live GenAI compound invention fallback: %s", exc)

    _store_compound(compound)
    return {
        "status": "COMPOUND_SYNTHESIZED",
        "compound": compound,
    }
