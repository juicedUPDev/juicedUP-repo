"""FastAPI routes for AIPT Paradigm Architect (03.PROMPT-SYS-310) & B2B Automation."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

try:
    from fastapi import APIRouter, Header, HTTPException, Request, status
except ImportError:  # pragma: no cover - minimal stdlib test environments
    APIRouter = None  # type: ignore[assignment]
    Header = None  # type: ignore[assignment]
    Request = None  # type: ignore[assignment]
    HTTPException = Exception  # type: ignore[assignment]
    status = None  # type: ignore[assignment]

try:
    from backend.aipt_paradigm_architect import (
        DEFAULT_EMBEDDING_DIMENSIONS,
        DEFAULT_MUTEX_TIMEOUT_MS,
        DEFAULT_RRF_K_CONSTANT,
        DEFAULT_SYNERGY_GATE_BPS,
        DIRECTIVE_ID,
        ECOSYSTEM_B2B_DAG_PILLARS,
        PROMPT_ID,
        REGISTRY_ID,
        audit_aipt_architecture,
        compile_acyclic_skill_stack_plan,
    )
    from backend.b2b_automation_orchestrator import (
        CANONICAL_SYNERGY_STACKS_BPS,
        DualFunnelSignals,
        orchestrate_b2b_lead_automation,
        underwrite_ld01_deal,
    )
    from backend.lead_scoring import LeadSignals
except ImportError:
    from aipt_paradigm_architect import (  # type: ignore[no-redef]
        DEFAULT_EMBEDDING_DIMENSIONS,
        DEFAULT_MUTEX_TIMEOUT_MS,
        DEFAULT_RRF_K_CONSTANT,
        DEFAULT_SYNERGY_GATE_BPS,
        DIRECTIVE_ID,
        ECOSYSTEM_B2B_DAG_PILLARS,
        PROMPT_ID,
        REGISTRY_ID,
        audit_aipt_architecture,
        compile_acyclic_skill_stack_plan,
    )
    from b2b_automation_orchestrator import (  # type: ignore[no-redef]
        CANONICAL_SYNERGY_STACKS_BPS,
        DualFunnelSignals,
        orchestrate_b2b_lead_automation,
        underwrite_ld01_deal,
    )
    from lead_scoring import LeadSignals  # type: ignore[no-redef]


class AIPTAuditRequest(BaseModel):
    """Request schema for `POST /api/v1/aipt/audit` (`03.PROMPT-SYS-310`)."""

    elements: List[str] = Field(
        ...,
        min_length=1,
        max_length=17,
        description="Staged AI Periodic Table element symbols.",
    )
    architecture_payload: str = Field(
        default="Unified ejesse.com B2B Lead Scoring & Multi-Agent RAG Architecture",
        max_length=4000,
    )
    target_complexity_row: str = Field(default="ALL", max_length=32)
    active_family_codes: str = Field(default="G1, G2, G3, G4, G5", max_length=64)
    embedding_dimensions: int = Field(
        default=DEFAULT_EMBEDDING_DIMENSIONS, ge=64, le=4096
    )
    rrf_k_constant: int = Field(default=DEFAULT_RRF_K_CONSTANT, ge=1, le=200)
    mutex_timeout_ms: int = Field(default=DEFAULT_MUTEX_TIMEOUT_MS, ge=1000, le=120000)
    synergy_gate_bps: int = Field(default=DEFAULT_SYNERGY_GATE_BPS, ge=10000, le=200000)
    hh050_cleared: bool = Field(default=True)
    tier_1_hitl: bool = Field(default=True)


class B2BOrchestrateRequest(BaseModel):
    """Request schema for `POST /api/v1/aipt/b2b-orchestrate`."""

    query: str = Field(..., min_length=3, max_length=2000)
    topic: str = Field(default="architecture", min_length=1, max_length=120)
    context: str = Field(default="", max_length=4000)
    contact_email: Optional[str] = Field(default=None, max_length=254)
    organization: Optional[str] = Field(default=None, max_length=160)
    source_prompt_id: Optional[str] = Field(default=None, max_length=120)
    role: Optional[str] = Field(default=None, max_length=120)
    company_size: Optional[str] = Field(default=None, max_length=64)
    timeline: Optional[str] = Field(default=None, max_length=64)
    source_channel: Optional[str] = Field(default="ejesse.com/consult", max_length=64)
    signals_24h: int = Field(default=0, ge=0, le=50)
    estimated_value_usd: Optional[float] = Field(default=None, ge=0)
    estimated_delivery_cost_usd: Optional[float] = Field(default=None, ge=0)
    org_staff: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    regulatory_mandate: bool = Field(default=False)
    monthly_reviews: Optional[int] = Field(default=None, ge=0, le=100_000)
    enterprise_stack: bool = Field(default=False)
    stack_preset_id: str = Field(default="LDT-HH-401", max_length=32)
    active_wip_count: int = Field(default=1, ge=0, le=10)
    aipt_elements: Optional[List[str]] = Field(default=None, max_length=17)
    hh050_cleared: bool = Field(default=True)
    tier_1_hitl: bool = Field(default=True)


class LD01DealRequest(BaseModel):
    """Request schema for `POST /api/v1/aipt/ld01-underwrite` (integer cents)."""

    buy_price_cents: int = Field(..., ge=0)
    expected_sale_cents: int = Field(..., gt=0)
    fees_cents: int = Field(..., ge=0)
    comps_count: int = Field(..., ge=0)
    max_loss_cents: int = Field(..., gt=0)


_IDEMPOTENCY_STORE: Dict[str, tuple[str, Dict[str, Any]]] = {}


def handle_ecosystem_dag_metadata() -> Dict[str, Any]:
    """Return the canonical 6-pillar B2B Lead Scoring & AIPT DAG catalog."""
    total_nodes = sum(len(p["nodes"]) for p in ECOSYSTEM_B2B_DAG_PILLARS)
    return {
        "directive_id": DIRECTIVE_ID,
        "registry_id": REGISTRY_ID,
        "prompt_id": PROMPT_ID,
        "pillar_count": len(ECOSYSTEM_B2B_DAG_PILLARS),
        "total_nodes": total_nodes,
        "synergy_stacks_bps": CANONICAL_SYNERGY_STACKS_BPS,
        "pillars": ECOSYSTEM_B2B_DAG_PILLARS,
    }


def handle_b2b_orchestration(
    payload: B2BOrchestrateRequest,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute idempotent B2B lead scoring + AIPT audit + DRAFT_ONLY staging."""
    body_hash = hashlib.sha256(
        json.dumps(payload.model_dump(), sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    if idempotency_key:
        clean_key = idempotency_key.strip()[:128]
        if clean_key in _IDEMPOTENCY_STORE:
            prev_hash, prev_resp = _IDEMPOTENCY_STORE[clean_key]
            if not hmac.compare_digest(prev_hash, body_hash):
                if APIRouter is not None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency-Key reused with different request payload.",
                    )
                raise ValueError("Idempotency-Key conflict")
            replay = dict(prev_resp)
            replay["idempotent_replay"] = True
            return replay

    result = orchestrate_b2b_lead_automation(
        LeadSignals(
            query=payload.query,
            topic=payload.topic,
            context=payload.context,
            contact_email=payload.contact_email,
            organization=payload.organization,
            source_prompt_id=payload.source_prompt_id,
            role=payload.role,
            company_size=payload.company_size,
            timeline=payload.timeline,
            source_channel=payload.source_channel,
            signals_24h=payload.signals_24h,
            estimated_value_usd=payload.estimated_value_usd,
            estimated_delivery_cost_usd=payload.estimated_delivery_cost_usd,
        ),
        dual_funnel_signals=DualFunnelSignals(
            org_staff=payload.org_staff,
            regulatory_mandate=payload.regulatory_mandate,
            monthly_reviews=payload.monthly_reviews,
            enterprise_stack=payload.enterprise_stack,
        ),
        stack_preset_id=payload.stack_preset_id,
        active_wip_count=payload.active_wip_count,
        aipt_elements=payload.aipt_elements,
        hh050_cleared=payload.hh050_cleared,
        tier_1_hitl=payload.tier_1_hitl,
    )
    result["idempotent_replay"] = False

    if idempotency_key:
        clean_key = idempotency_key.strip()[:128]
        if len(_IDEMPOTENCY_STORE) >= 256:
            oldest = next(iter(_IDEMPOTENCY_STORE))
            _IDEMPOTENCY_STORE.pop(oldest, None)
        _IDEMPOTENCY_STORE[clean_key] = (body_hash, result)

    return result


if APIRouter is not None:
    try:
        from backend.routes.api_guards import (
            enforce_rate_limit,
            require_leads_admin,
        )
    except ImportError:
        from routes.api_guards import (  # type: ignore[no-redef]
            enforce_rate_limit,
            require_leads_admin,
        )

    aipt_router = APIRouter(prefix="/api/v1/aipt", tags=["aipt", "b2b-automation"])

    @aipt_router.get("/ecosystem-dag")
    async def get_ecosystem_dag() -> Dict[str, Any]:
        return handle_ecosystem_dag_metadata()

    @aipt_router.post("/audit")
    async def post_aipt_audit(
        payload: AIPTAuditRequest, request: Request
    ) -> Dict[str, Any]:
        enforce_rate_limit(request, "aipt-audit")
        return audit_aipt_architecture(
            payload.elements,
            architecture_payload=payload.architecture_payload,
            target_complexity_row=payload.target_complexity_row,
            active_family_codes=payload.active_family_codes,
            embedding_dimensions=payload.embedding_dimensions,
            rrf_k_constant=payload.rrf_k_constant,
            mutex_timeout_ms=payload.mutex_timeout_ms,
            synergy_gate_bps=payload.synergy_gate_bps,
            hh050_cleared=payload.hh050_cleared,
            tier_1_hitl=payload.tier_1_hitl,
        )

    @aipt_router.post("/skill-stack-plan")
    async def post_skill_stack_plan(
        payload: AIPTAuditRequest, request: Request
    ) -> Dict[str, Any]:
        enforce_rate_limit(request, "aipt-skill-stack-plan")
        return compile_acyclic_skill_stack_plan(
            payload.elements,
            mutex_timeout_ms=payload.mutex_timeout_ms,
            synergy_gate_bps=payload.synergy_gate_bps,
            embedding_dimensions=payload.embedding_dimensions,
            rrf_k_constant=payload.rrf_k_constant,
            tier_1_hitl=payload.tier_1_hitl,
        )

    @aipt_router.post("/b2b-orchestrate")
    async def post_b2b_orchestrate(
        payload: B2BOrchestrateRequest,
        idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
        x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
        authorization: Optional[str] = Header(default=None),
    ) -> Dict[str, Any]:
        # Admin-only: lead scoring/orchestration over contact + org data.
        require_leads_admin(x_api_key, authorization)
        return handle_b2b_orchestration(payload, idempotency_key=idempotency_key)

    @aipt_router.post("/ld01-underwrite")
    async def post_ld01_underwrite(
        payload: LD01DealRequest,
        x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
        authorization: Optional[str] = Header(default=None),
    ) -> Dict[str, Any]:
        # Admin-only: deal underwriting is private business logic/data.
        require_leads_admin(x_api_key, authorization)
        return underwrite_ld01_deal(
            buy_price_cents=payload.buy_price_cents,
            expected_sale_cents=payload.expected_sale_cents,
            fees_cents=payload.fees_cents,
            comps_count=payload.comps_count,
            max_loss_cents=payload.max_loss_cents,
        )

else:  # pragma: no cover
    aipt_router = None

# Alias matching the `router` name app.py and sibling route modules use.
router = aipt_router
