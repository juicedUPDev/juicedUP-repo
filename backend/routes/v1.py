"""V1 API routes for ejesse.com with RESTful design, bounded inputs, and honest telemetry."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, FrozenSet, List, Optional, Tuple
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

try:
    from backend import lead_store
    from backend.admin_console import build_admin_console_summary
    from backend.canvas_bundle import build_render_bundle
    from backend.canvas_render import render_preview
    from backend.card_progress_proof import verify_card_progress_proof
    from backend.config import FirestoreService
    from backend.lead_alerts import configured_channels, dispatch_alert
    from backend.lead_learn import build_learn_report, build_tuning_proposals
    from backend.lead_nurture import apply_nurture_decision, build_nurture_queue
    from backend.lead_proposals import (
        apply_draft_decision,
        build_proposal_draft,
        draft_eligible,
        draft_fields,
    )
    from backend.lead_scoring import (
        LeadSignals,
        normalize_card_ids,
        score_lead,
        scoring_rules,
        validate_card_ids,
    )
    from backend.lead_sheets_log import append_lead_to_sheet
    from backend.lead_sheets_log import idempotency_key as sheets_idempotency_key
    from backend.lead_sheets_log import initial_status as sheets_initial_status
    from backend.lead_summary import build_lead_summary
except ImportError:  # pragma: no cover - flat backend/ import layout
    import lead_store
    from admin_console import build_admin_console_summary
    from canvas_bundle import build_render_bundle
    from canvas_render import render_preview
    from card_progress_proof import verify_card_progress_proof
    from config import FirestoreService
    from lead_alerts import configured_channels, dispatch_alert
    from lead_learn import build_learn_report, build_tuning_proposals
    from lead_nurture import apply_nurture_decision, build_nurture_queue
    from lead_proposals import (
        apply_draft_decision,
        build_proposal_draft,
        draft_eligible,
        draft_fields,
    )
    from lead_scoring import (
        LeadSignals,
        normalize_card_ids,
        score_lead,
        scoring_rules,
        validate_card_ids,
    )
    from lead_sheets_log import append_lead_to_sheet
    from lead_sheets_log import idempotency_key as sheets_idempotency_key
    from lead_sheets_log import initial_status as sheets_initial_status
    from lead_summary import build_lead_summary

v1_router = APIRouter(prefix="/api/v1", tags=["v1"])
logger = logging.getLogger(__name__)


def _log_store_fallback(operation: str, exc: Exception) -> None:
    """Make a Postgres fallback visible; never silent again.

    Logs operation + error class/message only (no record, no email,
    no connection string), so Render logs show why mode demoted.
    """
    logger.warning(
        "lead_store %s failed, falling back: %s: %s",
        operation,
        type(exc).__name__,
        str(exc)[:300],
    )


MAX_SUBMISSION_KEYS = 50
MAX_SUBMISSION_BYTES = 32_768
MAX_IN_MEMORY_RECORDS = 256
REFERENCE_MODEL_NAME = "ejesse-reference-router"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SEED_CONSULTATION_IDS: FrozenSet[str] = frozenset({"c_101", "c_102"})
SEED_SUBMISSION_IDS: FrozenSet[str] = frozenset({"sub_123"})


class ConsultationRequest(BaseModel):
    """Request payload for creating a consultation."""

    query: str = Field(
        ..., min_length=3, max_length=2000, description="Consultation query"
    )
    topic: str = Field(
        "general", min_length=1, max_length=120, description="Topic of consultation"
    )
    context: str = Field("", max_length=4000, description="Additional context")
    contact_email: Optional[str] = Field(
        default=None, max_length=254, description="Optional contact email"
    )
    organization: Optional[str] = Field(
        default=None, max_length=160, description="Optional team or organization"
    )
    source_prompt_id: Optional[str] = Field(
        default=None,
        max_length=120,
        description="Optional prompt ID escalated from Prompt Studio",
    )
    # Optional lead-scoring signals (self-reported in v1; see
    # backend/lead_scoring.py). All optional so existing clients keep working.
    role: Optional[str] = Field(
        default=None, max_length=80, description="Submitter role/title"
    )
    company_size: Optional[str] = Field(
        default=None,
        max_length=32,
        description="Company size band, e.g. '51-200' or '1000+'",
    )
    timeline: Optional[str] = Field(
        default=None,
        max_length=40,
        description="Decision timeline, e.g. 'immediate' or 'this quarter'",
    )
    source_channel: Optional[str] = Field(
        default=None,
        max_length=60,
        description="Intake channel, e.g. 'consult-form', 'youtube', 'gmail'",
    )
    signals_24h: int = Field(
        default=0,
        ge=0,
        le=50,
        description="Known signals from this lead in the last 24 hours",
    )
    estimated_value_usd: Optional[float] = Field(
        default=None, ge=0, le=10_000_000, description="Estimated engagement value"
    )
    estimated_delivery_cost_usd: Optional[float] = Field(
        default=None, ge=0, le=10_000_000, description="Estimated delivery cost"
    )
    # Self-reported HustleHack card progress. Scored with a hard cap
    # (see backend/lead_scoring.py); ids must be HH001-HH138.
    cards_implemented: int = Field(
        default=0,
        ge=0,
        le=138,
        description="HustleHack cards implemented (self-reported, capped)",
    )
    card_ids: List[str] = Field(
        default_factory=list,
        max_length=138,
        description="Implemented HustleHack card ids, e.g. ['HH001', 'HH050']",
    )
    card_progress_proof: Optional[str] = Field(
        default=None,
        max_length=200,
        description="Optional HMAC proof of card progress (v1.<hex>); "
        "verified server-side, earns no extra points",
    )

    @field_validator("cards_implemented", mode="before")
    @classmethod
    def normalize_blank_cards_implemented(cls, value: Any) -> Any:
        # Blank optional form fields may arrive as null/""; treat as
        # no card progress instead of rejecting the whole brief.
        if value is None or (isinstance(value, str) and not value.strip()):
            return 0
        return value

    @field_validator("card_ids", mode="before")
    @classmethod
    def normalize_blank_card_ids(cls, value: Any) -> Any:
        if value is None:
            return []
        return value

    @field_validator("card_ids")
    @classmethod
    def validate_card_ids_field(cls, value: List[str]) -> List[str]:
        # Strict canon check: unknown or duplicate ids are a 422.
        return validate_card_ids(value)

    @field_validator("card_progress_proof", mode="before")
    @classmethod
    def normalize_blank_proof(cls, value: Any) -> Any:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value

    @field_validator("contact_email")
    @classmethod
    def validate_optional_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format")
        return cleaned


class SubmitRequest(BaseModel):
    """Request payload for submitting structured data."""

    data: Dict[str, Any] = Field(..., description="Bounded structured data payload")
    type: Optional[str] = Field(
        "general", max_length=64, description="Type of submission"
    )

    @field_validator("data")
    @classmethod
    def validate_data_bounds(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        if len(value) > MAX_SUBMISSION_KEYS:
            raise ValueError(
                f"Submission data may contain at most {MAX_SUBMISSION_KEYS} keys"
            )
        encoded = json.dumps(value, default=str).encode("utf-8")
        if len(encoded) > MAX_SUBMISSION_BYTES:
            raise ValueError("Submission data payload exceeds 32 KB limit")
        return value


class PaginationResponse(BaseModel):
    """Pagination metadata returned by list endpoints."""

    skip: int
    limit: int
    total: int


class ConsultationResponse(BaseModel):
    """Response model for consultations."""

    id: str
    topic: str
    query: str
    recommendation: str
    model: str
    confidence: float
    mode: str = "reference"
    status: str = "completed"
    created_at: str
    recommended_cards: List[Dict[str, Any]] = Field(default_factory=list)
    recommended_loadout: Optional[Dict[str, Any]] = None
    lead_tier: str = "self-serve-starter"
    priority_score: int = 0
    scoring_version: str = "lead-scoring-v1"
    score_breakdown: List[Dict[str, Any]] = Field(default_factory=list)
    route_track: str = "developer"
    route_band: str = "self-serve"
    route_url: str = "/hustlehack/resources"
    enterprise_threshold: int = 100
    escalation_queue: str = "none"
    value_multiplier: Optional[float] = None
    multiplier_gate: str = "not_evaluated"
    multiplier_gate_threshold: float = 4.5
    proposal_draft_allowed: bool = False
    approval_required_for_outbound: bool = True
    alert_status: str = "not_required"
    sheets_log_status: str = "not_configured"
    submission_count: int = 1
    is_returning_lead: bool = False
    previous_priority_score: Optional[int] = None
    outcome_status: Optional[str] = None
    outcome_at: Optional[str] = None
    outcome_note: Optional[str] = None
    outcome_value_usd: Optional[float] = None
    outcome_history: List[Dict[str, Any]] = Field(default_factory=list)
    quarantine_status: str = "none"
    quarantine_reasons: List[str] = Field(default_factory=list)
    quarantine_reason: Optional[str] = None
    pre_quarantine_route: Optional[Dict[str, Any]] = None
    cards_implemented: int = 0
    card_ids: List[str] = Field(default_factory=list)
    card_progress_points: int = 0
    card_progress_points_cap: int = 15
    card_progress_verified: bool = False
    card_progress_verification_status: str = "self_reported"
    proposal_draft_status: Optional[str] = None
    proposal_draft_version: Optional[int] = None
    review_decision: Optional[str] = None
    review_note: Optional[str] = None
    reviewed_at: Optional[str] = None
    next_step_cta: str = (
        "Install `pip install mpl-starter` (MIT) or request a dedicated architecture sprint."
    )
    source_prompt_id: Optional[str] = None


class ConsultationListResponse(BaseModel):
    """Response payload for listing consultations."""

    data: List[ConsultationResponse]
    pagination: PaginationResponse


OUTCOME_STATUSES = frozenset({"won", "lost", "override"})


class LeadOutcomeRequest(BaseModel):
    """Manual outcome recorded by Juice for one lead (admin-only).

    ``won``/``lost`` close the revenue loop; ``override`` logs that
    Juice overrode the router's accept/route decision. Recording is
    manual by design -- nothing auto-tunes scoring from outcomes yet
    (the Learn loop stays Planned).
    """

    status: str
    note: Optional[str] = Field(default=None, max_length=500)
    value_usd: Optional[float] = Field(default=None, ge=0, le=10_000_000)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if cleaned not in OUTCOME_STATUSES:
            raise ValueError("status must be one of: lost, override, won")
        return cleaned

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: Optional[str]) -> Optional[str]:
        cleaned = (value or "").strip()
        return cleaned or None


class LeadOutcomeResponse(BaseModel):
    """Outcome recording result; persisted_to names the stores written."""

    lead_id: str
    outcome_status: str
    outcome_at: str
    outcome_note: Optional[str] = None
    outcome_value_usd: Optional[float] = None
    outcome_history: List[Dict[str, Any]] = Field(default_factory=list)
    persisted_to: List[str] = Field(default_factory=list)


REVIEW_DECISIONS = frozenset({"approve", "reject"})


class LeadReviewRequest(BaseModel):
    """Human-review decision on a quarantined lead (admin-only).

    ``approve`` restores the pre-quarantine route (firing the
    enterprise alert if that route is enterprise); ``reject`` keeps
    the lead quarantined with alerts suppressed.
    """

    decision: str
    note: Optional[str] = Field(default=None, max_length=500)

    @field_validator("decision")
    @classmethod
    def validate_decision(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if cleaned not in REVIEW_DECISIONS:
            raise ValueError("decision must be one of: approve, reject")
        return cleaned

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: Optional[str]) -> Optional[str]:
        cleaned = (value or "").strip()
        return cleaned or None


class LeadReviewResponse(BaseModel):
    """Review result; persisted_to names the stores written."""

    lead_id: str
    quarantine_status: str
    quarantine_reasons: List[str] = Field(default_factory=list)
    review_decision: str
    review_note: Optional[str] = None
    reviewed_at: str
    lead_tier: str
    route_band: str
    route_url: str
    escalation_queue: str
    alert_status: str
    persisted_to: List[str] = Field(default_factory=list)


DRAFT_DECISIONS = frozenset({"approve", "revise", "reject"})


class ProposalDraftDecisionRequest(BaseModel):
    """Juice's call on a proposal draft (admin-only, zero-trust).

    ``approve`` only marks the draft ``approved_to_send`` -- nothing
    is sent outbound; Juice sends manually. ``revise`` regenerates
    the draft with the note folded in (note required). ``reject``
    closes the draft. Revise is allowed from any state.
    """

    decision: str
    note: Optional[str] = Field(default=None, max_length=500)

    @field_validator("decision")
    @classmethod
    def validate_decision(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if cleaned not in DRAFT_DECISIONS:
            raise ValueError("decision must be one of: approve, reject, revise")
        return cleaned

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: Optional[str]) -> Optional[str]:
        cleaned = (value or "").strip()
        return cleaned or None


class ProposalDraftResponse(BaseModel):
    """Draft read-back / decision result (admin-only).

    ``outbound_sent`` is always False: approval marks the draft for
    Juice to send manually, it never triggers a send.
    """

    lead_id: str
    proposal_draft: Dict[str, Any]
    proposal_draft_status: str
    proposal_draft_version: int
    outbound_sent: bool = False
    persisted_to: List[str] = Field(default_factory=list)


NURTURE_DECISIONS = frozenset({"approve", "reject"})


class NurtureDecisionRequest(BaseModel):
    """Juice's call on a warm-lead nurture draft (admin-only).

    ``approve`` only marks the draft ``approved_to_send`` --
    nothing is sent outbound; Juice sends manually. ``reject``
    closes the draft. Either removes the lead from the queue.
    """

    decision: str
    note: Optional[str] = Field(default=None, max_length=500)

    @field_validator("decision")
    @classmethod
    def validate_decision(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if cleaned not in NURTURE_DECISIONS:
            raise ValueError("decision must be one of: approve, reject")
        return cleaned

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: Optional[str]) -> Optional[str]:
        cleaned = (value or "").strip()
        return cleaned or None


class NurtureDecisionResponse(BaseModel):
    """Nurture decision result; ``outbound_sent`` is always False."""

    lead_id: str
    nurture_status: str
    nurture_decision: str
    nurture_note: Optional[str] = None
    nurture_decided_at: str
    nurture_draft: Dict[str, Any]
    outbound_sent: bool = False
    persisted_to: List[str] = Field(default_factory=list)


class CanvasValidateRequest(BaseModel):
    """Admin canvas validation: scene spec plus optional claim sources.

    Returns the render bundle manifest only -- nothing is rendered,
    stored, or published, and ``publishable`` is always False.
    """

    scene: Dict[str, Any]
    claim_sources: Optional[Dict[str, str]] = None

    @field_validator("scene")
    @classmethod
    def validate_scene_bounds(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        if len(json.dumps(value)) > 20000:
            raise ValueError("scene spec too large")
        return value

    @field_validator("claim_sources")
    @classmethod
    def validate_claim_sources(
        cls, value: Optional[Dict[str, str]]
    ) -> Optional[Dict[str, str]]:
        if value is not None and len(value) > 50:
            raise ValueError("too many claim sources")
        return value


class SubmissionResponse(BaseModel):
    """Response model for submissions."""

    id: str
    status: str
    type: str
    data_keys: List[str]
    message: str
    mode: str = "reference"
    created_at: str
    result: Optional[str] = None
    completed_at: Optional[str] = None


class PromptResponse(BaseModel):
    """Response model for v1 sample prompt objects."""

    id: str
    name: str
    version: str
    description: Optional[str] = None
    content: Optional[str] = None
    created_at: Optional[str] = None


class PromptListResponse(BaseModel):
    """Response payload for listing v1 prompts."""

    prompts: List[PromptResponse]
    total: int


class UsageAnalyticsResponse(BaseModel):
    """Response model for reference usage analytics."""

    period: str
    mode: str = "reference"
    total_requests: int
    total_tokens_used: int
    peak_hour: str
    top_models: List[str]
    average_response_time_ms: Optional[int] = None


CONSULTATIONS: Dict[str, Dict[str, Any]] = {
    "c_101": {
        "id": "c_101",
        "topic": "Prompt Engineering",
        "query": "How to optimize LLM prompts?",
        "recommendation": (
            "Standardize templates with explicit XML/Markdown sections, governed variables, "
            "and automated offline evaluation rubrics before wiring live model calls."
        ),
        "model": REFERENCE_MODEL_NAME,
        "confidence": 0.9,
        "mode": "reference",
        "status": "completed",
        "created_at": "2026-08-28T12:00:00Z",
    },
    "c_102": {
        "id": "c_102",
        "topic": "System Architecture",
        "query": "Design patterns for scalable APIs",
        "recommendation": (
            "Separate static/cached edges from stateful APIs, enforce strict input bounds "
            "and auth on LLM endpoints, and keep immutable release tags for instant rollback."
        ),
        "model": REFERENCE_MODEL_NAME,
        "confidence": 0.9,
        "mode": "reference",
        "status": "completed",
        "created_at": "2026-08-29T10:30:00Z",
    },
}

SUBMISSIONS: Dict[str, Dict[str, Any]] = {
    "sub_123": {
        "id": "sub_123",
        "status": "completed",
        "type": "general",
        "data_keys": ["payload"],
        "message": "Reference submission recorded",
        "mode": "reference",
        "result": "Processing completed successfully",
        "created_at": "2026-08-29T11:00:00Z",
        "completed_at": "2026-08-29T11:05:00Z",
    }
}

PROMPTS: Dict[str, Dict[str, Any]] = {
    "p_1": {
        "id": "p_1",
        "name": "System Architecture Expert",
        "version": "1.0.0",
        "description": "Reference prompt for system design and architecture reviews",
        "content": "You are an expert in system architecture...",
        "created_at": "2026-01-15T10:00:00Z",
    },
    "p_2": {
        "id": "p_2",
        "name": "Cost Optimization Advisor",
        "version": "1.1.0",
        "description": "Reference prompt for evaluating cloud and model spend",
        "content": "You are an expert in cost optimization...",
        "created_at": "2026-01-15T10:30:00Z",
    },
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _new_consultation_id() -> str:
    return f"c_{uuid4().hex[:8]}"


def _new_submission_id() -> str:
    return f"sub_{uuid4().hex[:8]}"


def _evict_bounded(store: Dict[str, Dict[str, Any]], protected: FrozenSet[str]) -> None:
    while len(store) >= MAX_IN_MEMORY_RECORDS:
        victim = next((k for k in store if k not in protected), None)
        if victim is None:
            break
        store.pop(victim, None)


def _prior_card_progress(priors: List[Dict[str, Any]]) -> Tuple[int, List[str]]:
    """Best card progress reported on prior leads from this email.

    Progress only moves forward: the nurture re-score takes the max
    claimed count and the union of valid card ids across priors, so a
    return brief that omits card fields keeps its progress points.
    Still self-reported and still capped in the scorer.
    """
    best = 0
    ids: List[str] = []
    for record in priors:
        best = max(best, int(record.get("cards_implemented") or 0))
        ids.extend(record.get("card_ids") or [])
    return best, normalize_card_ids(ids)


def _prior_verified_card_progress(
    priors: List[Dict[str, Any]],
) -> Tuple[int, List[str]]:
    """Progress covered by a verified claim on prior leads from this email."""
    best = 0
    ids: List[str] = []
    for record in priors:
        if record.get("card_progress_verified"):
            best = max(best, int(record.get("cards_implemented") or 0))
            ids.extend(record.get("card_ids") or [])
    return best, normalize_card_ids(ids)


def _score_consultation_lead(
    req: ConsultationRequest,
    prior_submissions_24h: int = 0,
    prior_submissions_30d: int = 0,
    priors: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Run the explainable lead-scoring router (see backend/lead_scoring.py)."""
    prior_cards, prior_ids = _prior_card_progress(priors or [])
    effective_cards = max(req.cards_implemented, prior_cards)
    effective_ids = normalize_card_ids([*req.card_ids, *prior_ids])
    proof = verify_card_progress_proof(
        req.contact_email,
        req.card_ids,
        req.cards_implemented,
        req.card_progress_proof,
    )
    verified_cards, verified_ids = _prior_verified_card_progress(priors or [])
    if proof["verified"]:
        verified_cards = max(verified_cards, req.cards_implemented, len(req.card_ids))
        verified_ids = normalize_card_ids([*verified_ids, *req.card_ids])
    # Verified only while a verified claim covers the effective
    # progress; a larger unverified claim on top demotes the label
    # (points are capped the same either way).
    effective = max(effective_cards, len(effective_ids))
    verified = (
        effective > 0
        and verified_cards >= effective
        and set(effective_ids).issubset(set(verified_ids))
    )
    if verified:
        verification_status = "verified"
    elif proof["status"] in ("invalid_proof", "not_configured"):
        verification_status = proof["status"]
    elif verified_cards or verified_ids:
        verification_status = "partially_verified"
    else:
        verification_status = "self_reported"
    return score_lead(
        LeadSignals(
            query=req.query,
            topic=req.topic,
            context=req.context,
            contact_email=req.contact_email,
            organization=req.organization,
            source_prompt_id=req.source_prompt_id,
            role=req.role,
            company_size=req.company_size,
            timeline=req.timeline,
            source_channel=req.source_channel,
            signals_24h=req.signals_24h,
            prior_submissions_24h=prior_submissions_24h,
            prior_submissions_30d=prior_submissions_30d,
            estimated_value_usd=req.estimated_value_usd,
            estimated_delivery_cost_usd=req.estimated_delivery_cost_usd,
            cards_implemented=effective_cards,
            card_ids=tuple(effective_ids),
            card_progress_verified=verified,
            card_progress_verification_status=verification_status,
        )
    )


def _require_leads_admin(
    x_api_key: Optional[str], authorization: Optional[str]
) -> None:
    """Fail closed on lead read-back: queries are private business data.

    Requires a dedicated LEADS_API_KEY (never a sync/chat/rollback key).
    Creating a consultation stays public; listing/reading them does not.
    """
    configured = (os.getenv("LEADS_API_KEY") or "").strip()
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Lead read-back is disabled until LEADS_API_KEY is configured.",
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


def _build_recommendation(topic: str, query: str) -> str:
    t = topic.lower()
    if "security" in t or "auth" in t:
        return (
            f"Security triage for '{topic}': enforce Bearer/API-key auth on AI endpoints, "
            "apply explicit CORS allowlists, set security response headers, and run Bandit in CI."
        )
    if "performance" in t or "latency" in t or "cost" in t:
        return (
            f"Performance & cost plan for '{topic}': cache HTML and read-only catalog responses "
            "at the CDN with s-maxage, route high-frequency tasks to Gemini 4 Hydrogen, and cap token payloads."
        )
    return (
        f"Structured recommendation for '{topic}': decompose '{query[:120]}' into versioned "
        "Master Prompt Library templates, validate inputs with Pydantic, and verify every deploy "
        "against automated smoke checks with instant rollback."
    )


ENTERPRISE_ALERT_THRESHOLD = 100


def _normalize_email(value: Optional[str]) -> Optional[str]:
    cleaned = (value or "").strip().lower()
    return cleaned or None


def _parse_created_at(record: Dict[str, Any]) -> Optional[datetime]:
    raw = str(record.get("created_at") or "").replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _prior_leads(contact_email: str, exclude_id: str) -> List[Dict[str, Any]]:
    """Earlier leads from the same contact email, newest first.

    Neon is queried by email directly; Firestore/in-memory copies are
    merged in too so a lead accepted by a fallback store during an
    outage still counts toward the nurture re-score.
    """
    email = _normalize_email(contact_email)
    if not email:
        return []
    by_id: Dict[str, List[Dict[str, Any]]] = {}
    sources: List[List[Dict[str, Any]]] = [_fallback_consultations(_MERGED_READ_CAP)]
    if lead_store.configured():
        try:
            sources.append(lead_store.find_consultations_by_email(email))
        except Exception as exc:
            _log_store_fallback("find_consultations_by_email", exc)
    for source in sources:
        for record in source:
            if not record or not record.get("id") or record["id"] == exclude_id:
                continue
            if _normalize_email(record.get("contact_email")) == email:
                by_id.setdefault(record["id"], []).append(record)
    priors = [_merge_consultation_copies(c) for c in by_id.values()]
    return sorted(
        priors, key=lambda item: str(item.get("created_at") or ""), reverse=True
    )


def _prior_windows(priors: List[Dict[str, Any]]) -> Tuple[int, int]:
    """(prior briefs in 24h, prior briefs in 30d) for velocity scoring."""
    now = datetime.now(timezone.utc)
    in_24h = in_30d = 0
    for record in priors:
        created = _parse_created_at(record)
        if created is None:
            continue
        if created >= now - timedelta(days=30):
            in_30d += 1
            if created >= now - timedelta(hours=24):
                in_24h += 1
    return in_24h, in_30d


def _score_history(
    priors: List[Dict[str, Any]], current: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Append-only score events, oldest first, capped at the last 20."""
    events = [
        {
            "consultation_id": record.get("id"),
            "created_at": record.get("created_at"),
            "priority_score": record.get("priority_score"),
            "lead_tier": record.get("lead_tier"),
            "route_band": record.get("route_band"),
        }
        for record in reversed(priors)
    ]
    events.append(current)
    return events[-20:]


def _enterprise_alert_required(
    scoring: Dict[str, Any], priors: List[Dict[str, Any]]
) -> bool:
    """Alert once per first crossing to >=100, not on every repeat.

    A prior enterprise lead whose alert already queued/sent suppresses
    re-alerts; a failed/not-configured prior alert does not, so a
    repeat brief can still surface the lead.
    """
    if scoring.get("quarantine_status") == "quarantined":
        return False
    if scoring["route_band"] != "enterprise":
        return False
    for record in priors:
        if int(record.get("priority_score") or 0) >= ENTERPRISE_ALERT_THRESHOLD:
            if record.get("alert_status") in ("queued", "sent"):
                return False
    return True


def _update_prior_leads(priors: List[Dict[str, Any]], fields: Dict[str, Any]) -> None:
    """Write latest score/route/history onto prior leads, all stores."""
    for prior in priors:
        if prior.get("id") in CONSULTATIONS:
            CONSULTATIONS[prior["id"]].update(fields)
        if lead_store.configured():
            try:
                lead_store.update_record_fields(prior, fields)
            except Exception as exc:
                _log_store_fallback("update_record_fields", exc)
        try:
            service = FirestoreService("consultations")
            existing = service.get(prior["id"])
            if existing is not None:
                service.create(prior["id"], {**existing, **fields, "mode": "firestore"})
        except Exception:  # Firestore off: Postgres/memory copies updated
            pass


# Alert statuses that mean delivery already resolved; a copy still
# showing "queued" in another store must not mask them in merged reads.
_TERMINAL_ALERT_STATUSES = frozenset({"sent", "failed", "not_configured"})
_ALERT_OUTCOME_KEYS = (
    "alert_status",
    "alert_channels",
    "alert_attempts",
    "alerted_at",
    "alert_detail",
)
# Admin reads merge every store; cap each source so a merged list/count
# stays bounded. Well above the admin page/alert limits (100).
_OUTCOME_KEYS = (
    "outcome_status",
    "outcome_at",
    "outcome_note",
    "outcome_value_usd",
    "outcome_history",
)
_REVIEW_KEYS = (
    "quarantine_status",
    "review_decision",
    "review_note",
    "reviewed_at",
    "lead_tier",
    "route_track",
    "route_band",
    "route_url",
    "escalation_queue",
    "next_step_cta",
    "proposal_draft_allowed",
    "alert_status",
)
_PROPOSAL_KEYS = (
    "proposal_draft",
    "proposal_draft_status",
    "proposal_draft_version",
    "proposal_draft_updated_at",
)
_NURTURE_KEYS = (
    "nurture_status",
    "nurture_decision",
    "nurture_note",
    "nurture_decided_at",
    "nurture_draft",
)
_SHEETS_LOG_KEYS = (
    "sheets_log_status",
    "sheets_log_error",
    "sheets_log_attempts",
    "sheets_log_attempted_at",
    "sheets_log_idempotency_key",
)
_MERGED_READ_CAP = 1000


class LeadStoreUnavailable(RuntimeError):
    """A configured lead store could not answer an idempotent intake."""


def _merge_consultation_copies(copies: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge copies of one lead from different stores into one record.

    Later copies win for ordinary fields, except a terminal alert
    outcome always wins over a still-queued copy, whichever store
    recorded it -- that is what keeps alert status from splitting
    across stores after a partial write-back.
    """
    merged: Dict[str, Any] = {}
    terminal: Dict[str, Any] = {}
    latest_outcome: Dict[str, Any] = {}
    latest_review: Dict[str, Any] = {}
    latest_proposal: Dict[str, Any] = {}
    latest_sheets: Dict[str, Any] = {}
    latest_nurture: Dict[str, Any] = {}
    for copy in copies:
        if not copy:
            continue
        merged.update(copy)
        if copy.get("alert_status") in _TERMINAL_ALERT_STATUSES:
            terminal = {key: copy[key] for key in _ALERT_OUTCOME_KEYS if key in copy}
        # Newest recorded outcome wins, whichever store holds it, so a
        # stale copy cannot resurrect an older won/lost/override.
        if str(copy.get("outcome_at") or "") > str(
            latest_outcome.get("outcome_at") or ""
        ):
            latest_outcome = {key: copy[key] for key in _OUTCOME_KEYS if key in copy}
        # Newest human-review decision wins, so a stale quarantined
        # copy cannot resurrect quarantine after an approve/reject.
        if str(copy.get("reviewed_at") or "") > str(
            latest_review.get("reviewed_at") or ""
        ):
            latest_review = {key: copy[key] for key in _REVIEW_KEYS if key in copy}
        # Newest draft-loop state wins, so a stale copy cannot
        # resurrect a superseded draft version or decision.
        if str(copy.get("proposal_draft_updated_at") or "") > str(
            latest_proposal.get("proposal_draft_updated_at") or ""
        ):
            latest_proposal = {key: copy[key] for key in _PROPOSAL_KEYS if key in copy}
        # Newest Sheets-log attempt wins, so a stale queued copy
        # cannot mask a failed/sent outcome (or its error) recorded
        # by the dispatch thread or an admin retry in another store.
        if str(copy.get("sheets_log_attempted_at") or "") > str(
            latest_sheets.get("sheets_log_attempted_at") or ""
        ):
            latest_sheets = {key: copy[key] for key in _SHEETS_LOG_KEYS if key in copy}
        # Newest nurture decision wins, so a stale undecided copy
        # cannot re-queue a lead Juice already approved/rejected.
        if str(copy.get("nurture_decided_at") or "") > str(
            latest_nurture.get("nurture_decided_at") or ""
        ):
            latest_nurture = {key: copy[key] for key in _NURTURE_KEYS if key in copy}
    merged.update(terminal)
    merged.update(latest_outcome)
    merged.update(latest_review)
    merged.update(latest_proposal)
    merged.update(latest_sheets)
    merged.update(latest_nurture)
    return merged


def _fallback_consultations(cap: int) -> List[Dict[str, Any]]:
    """Firestore + in-memory copies; either may hold accepted leads."""
    records: List[Dict[str, Any]] = []
    try:
        records.extend(FirestoreService("consultations").list(skip=0, limit=cap))
    except Exception:  # Firestore off/unavailable: memory still counts
        pass
    records.extend(CONSULTATIONS.values())
    return records


def _merged_consultations(cap: int = _MERGED_READ_CAP) -> List[Dict[str, Any]]:
    """Every discoverable lead, deduped by id across all stores.

    Postgres answering successfully (even empty) must not hide leads
    Firestore or memory accepted before DATABASE_URL was set or during
    a Postgres outage, and vice versa after a rollback.
    """
    by_id: Dict[str, List[Dict[str, Any]]] = {}
    sources: List[List[Dict[str, Any]]] = [_fallback_consultations(cap)]
    if lead_store.configured():
        try:
            sources.append(lead_store.list_consultations(skip=0, limit=cap))
        except Exception as exc:
            _log_store_fallback("list_consultations", exc)
    for source in sources:
        for record in source:
            if record and record.get("id"):
                by_id.setdefault(record["id"], []).append(record)
    merged = [_merge_consultation_copies(c) for c in by_id.values()]
    return sorted(
        merged,
        key=lambda item: str(item.get("created_at") or ""),
        reverse=True,
    )


def _record_lead_outcome(
    record: Dict[str, Any], event: Dict[str, Any], fields: Dict[str, Any]
) -> List[str]:
    """Write one outcome event to every configured store.

    Postgres gets the append-only ``lead_outcomes`` row plus latest
    fields on the consultation record; Firestore/memory copies get the
    latest fields. Returns the stores actually written so the admin
    response never claims durability it did not get.
    """
    persisted: List[str] = []
    if record["id"] in CONSULTATIONS:
        CONSULTATIONS[record["id"]].update(fields)
        persisted.append("memory")
    if lead_store.configured():
        try:
            lead_store.record_outcome(record["id"], event, fields)
            persisted.append("postgres")
        except Exception as exc:
            _log_store_fallback("record_outcome", exc)
    try:
        service = FirestoreService("consultations")
        existing = service.get(record["id"])
        if existing is not None:
            service.create(record["id"], {**existing, **fields, "mode": "firestore"})
            persisted.append("firestore")
    except Exception:  # Firestore off: other stores already written
        pass
    if not persisted:
        # Lead was read from a store that now refuses the write; keep
        # the outcome discoverable in memory rather than dropping it.
        _evict_bounded(CONSULTATIONS, SEED_CONSULTATION_IDS)
        CONSULTATIONS[record["id"]] = {**record, **fields}
        persisted.append("memory")
    return persisted


def _record_proposal_event(
    record: Dict[str, Any], event: Dict[str, Any], fields: Dict[str, Any]
) -> List[str]:
    """Write one draft-loop event to every configured store.

    Postgres gets the append-only ``proposal_draft_events`` row plus
    latest draft fields on the consultation record; Firestore/memory
    copies get the latest fields. Returns stores actually written.
    Recording an approval sends nothing outbound.
    """
    persisted: List[str] = []
    if record["id"] in CONSULTATIONS:
        CONSULTATIONS[record["id"]].update(fields)
        persisted.append("memory")
    if lead_store.configured():
        try:
            lead_store.record_proposal_event(record["id"], event, fields)
            persisted.append("postgres")
        except Exception as exc:
            _log_store_fallback("record_proposal_event", exc)
    try:
        service = FirestoreService("consultations")
        existing = service.get(record["id"])
        if existing is not None:
            service.create(record["id"], {**existing, **fields, "mode": "firestore"})
            persisted.append("firestore")
    except Exception:  # Firestore off: other stores already written
        pass
    if not persisted:
        _evict_bounded(CONSULTATIONS, SEED_CONSULTATION_IDS)
        CONSULTATIONS[record["id"]] = {**record, **fields}
        persisted.append("memory")
    return persisted


def _persist_lead_fields(record: Dict[str, Any], fields: Dict[str, Any]) -> List[str]:
    """Write latest fields onto every store copy; return stores written."""
    persisted: List[str] = []
    if record["id"] in CONSULTATIONS:
        CONSULTATIONS[record["id"]].update(fields)
        persisted.append("memory")
    if lead_store.configured():
        try:
            lead_store.update_record_fields(record, fields)
            persisted.append("postgres")
        except Exception as exc:
            _log_store_fallback("persist_lead_fields", exc)
    try:
        service = FirestoreService("consultations")
        existing = service.get(record["id"])
        if existing is not None:
            service.create(record["id"], {**existing, **fields, "mode": "firestore"})
            persisted.append("firestore")
    except Exception:  # Firestore off: other stores already written
        pass
    if not persisted:
        _evict_bounded(CONSULTATIONS, SEED_CONSULTATION_IDS)
        CONSULTATIONS[record["id"]] = {**record, **fields}
        persisted.append("memory")
    return persisted


def _store_consultation_fallback(record: Dict[str, Any]) -> Dict[str, Any]:
    try:
        service = FirestoreService("consultations")
        record_with_mode = {**record, "mode": "firestore"}
        return service.create(record["id"], record_with_mode)
    except Exception:  # any Firestore failure falls back to in-memory
        _evict_bounded(CONSULTATIONS, SEED_CONSULTATION_IDS)
        CONSULTATIONS[record["id"]] = record
        return record


def _store_consultation(record: Dict[str, Any]) -> Dict[str, Any]:
    if lead_store.configured():
        try:
            return lead_store.upsert_consultation(record)
        except Exception as exc:  # DB failure must never block intake
            _log_store_fallback("upsert_consultation", exc)
    return _store_consultation_fallback(record)


def _store_consultation_idempotent(
    record: Dict[str, Any],
) -> Tuple[Dict[str, Any], bool]:
    """Accept an idempotent lead exactly once; return (record, created).

    With Postgres configured, acceptance is its atomic
    insert-if-absent, and an unreachable Postgres fails closed
    (LeadStoreUnavailable): a healthy Firestore/memory miss is not
    proof the key was never accepted into Postgres, and guessing
    could overwrite the original or re-alert. Without Postgres, the
    pre-existing check-then-write fallback applies.
    """
    if lead_store.configured():
        try:
            return lead_store.insert_consultation_if_absent(record)
        except Exception as exc:
            raise LeadStoreUnavailable(
                "durable lead store unavailable for idempotent intake"
            ) from exc
    existing = _get_consultation_by_id(record["id"])
    if existing is not None:
        return existing, False
    return _store_consultation_fallback(record), True


def _get_consultation_by_id(consultation_id: str) -> Optional[Dict[str, Any]]:
    copies: List[Dict[str, Any]] = []
    try:
        found = FirestoreService("consultations").get(consultation_id)
        if found is not None:
            copies.append(found)
    except Exception:
        pass
    if consultation_id in CONSULTATIONS:
        copies.append(CONSULTATIONS[consultation_id])
    if lead_store.configured():
        try:
            found = lead_store.get_consultation(consultation_id)
            if found is not None:
                copies.append(found)
        except Exception as exc:
            _log_store_fallback("get_consultation", exc)
    if not copies:
        return None
    return _merge_consultation_copies(copies)


def _list_consultations(skip: int = 0, limit: int = 10) -> List[Dict[str, Any]]:
    return _merged_consultations()[skip : skip + limit]


def _count_consultations() -> int:
    merged = _merged_consultations()
    if len(merged) < _MERGED_READ_CAP:
        return len(merged)
    # At the merge cap the unique count is a floor; report the largest
    # single-store count instead of understating the total.
    counts = [len(merged)]
    if lead_store.configured():
        try:
            counts.append(lead_store.count_consultations())
        except Exception as exc:
            _log_store_fallback("count_consultations", exc)
    try:
        counts.append(FirestoreService("consultations").count())
    except Exception:
        pass
    return max(counts)


def _store_submission(record: Dict[str, Any]) -> Dict[str, Any]:
    try:
        service = FirestoreService("submissions")
        record_with_mode = {**record, "mode": "firestore"}
        return service.create(record["id"], record_with_mode)
    except Exception:  # any Firestore failure falls back to in-memory
        _evict_bounded(SUBMISSIONS, SEED_SUBMISSION_IDS)
        SUBMISSIONS[record["id"]] = record
        return record


def _get_submission_by_id(submission_id: str) -> Optional[Dict[str, Any]]:
    try:
        return FirestoreService("submissions").get(submission_id)
    except Exception:  # any Firestore failure falls back to in-memory
        return SUBMISSIONS.get(submission_id)


def _store_prompt(record: Dict[str, Any]) -> Dict[str, Any]:
    try:
        service = FirestoreService("prompts")
        return service.create(record["id"], record)
    except Exception:  # any Firestore failure falls back to in-memory
        PROMPTS[record["id"]] = record
        return record


def _get_prompt_by_id(prompt_id: str) -> Optional[Dict[str, Any]]:
    try:
        return FirestoreService("prompts").get(prompt_id)
    except Exception:  # any Firestore failure falls back to in-memory
        return PROMPTS.get(prompt_id)


def _list_prompts() -> List[Dict[str, Any]]:
    try:
        return FirestoreService("prompts").list(skip=0, limit=100)
    except Exception:  # any Firestore failure falls back to in-memory
        return list(PROMPTS.values())


def _dispatch_enterprise_alert(record: Dict[str, Any]) -> None:
    """Background: alert on a >=100-pt lead and record the outcome.

    Never raises into intake. The outcome (sent/failed/not_configured)
    is written back onto the lead record so failure is visible to admins
    via GET /api/v1/lead-scoring/alerts, never silent.
    """
    try:
        outcome = dispatch_alert(record)
    except Exception as exc:  # dispatch_alert is designed not to raise
        outcome = {
            "alert_status": "failed",
            "alert_channels": [],
            "alert_attempts": 0,
            "alerted_at": None,
            "alert_detail": f"Alert dispatch error: {type(exc).__name__}",
        }
    # Write the outcome to every configured store, not just the first
    # that answers: whichever store accepted the lead, and whichever
    # store a later admin read or rollback consults, must show the
    # same terminal status. Each write merges outcome fields onto
    # that store's existing copy, never a stale full-record snapshot.
    if record.get("id") in CONSULTATIONS:
        CONSULTATIONS[record["id"]].update(outcome)
    if lead_store.configured():
        try:
            lead_store.update_alert_outcome(record, outcome)
        except Exception as exc:
            _log_store_fallback("update_alert_outcome", exc)
    try:
        service = FirestoreService("consultations")
        existing = service.get(record["id"]) or record
        service.create(record["id"], {**existing, **outcome, "mode": "firestore"})
    except Exception:  # Firestore off: Postgres/memory copies updated
        pass


# Serializes Sheets appends in-process: the intake dispatch thread
# and an admin retry must not append the same lead concurrently.
# Cross-process duplicates are prevented by the stable per-lead
# idempotency key the receiver dedupes on.
_SHEETS_LOG_LOCK = threading.Lock()


def _dispatch_sheets_log(record: Dict[str, Any]) -> None:
    """Background: append lead to Google Sheets log; never raises.

    Optional leg replacing the IFTTT Sheets applet. Unconfigured env
    is a no-op (status stays not_configured on the record). The
    outcome -- status, sanitized error, attempt count, timestamp,
    idempotency key -- is persisted to every store copy so a failure
    (e.g. webhook HTTP 401) is visible and retryable, never silent.
    """
    with _SHEETS_LOG_LOCK:
        outcome = append_lead_to_sheet(record)
        if outcome.get("sheets_log_status") == "not_configured":
            return
        _persist_lead_fields(record, outcome)


def _retry_sheets_log(limit: int, lead_id: Optional[str]) -> Dict[str, Any]:
    """Admin retry for failed/queued Sheets-log leads; never raises.

    Re-reads each candidate under the append lock and skips any lead
    whose status is no longer failed/queued (already sent by the
    dispatch thread or an earlier retry), so retry is idempotent
    in-process; the stable idempotency key covers the receiver.
    """
    if lead_id:
        found = _get_consultation_by_id(lead_id)
        candidates = [found] if found else []
    else:
        candidates = [
            record
            for record in _merged_consultations()
            if record.get("sheets_log_status") in ("failed", "queued")
        ][:limit]
    results: List[Dict[str, Any]] = []
    for candidate in candidates:
        with _SHEETS_LOG_LOCK:
            record = _get_consultation_by_id(candidate["id"]) or candidate
            previous = record.get("sheets_log_status")
            if previous not in ("failed", "queued"):
                results.append(
                    {
                        "lead_id": record["id"],
                        "previous_status": previous,
                        "sheets_log_status": previous,
                        "skipped": True,
                        "reason": "not_failed_or_queued",
                    }
                )
                continue
            outcome = append_lead_to_sheet(record)
            persisted = _persist_lead_fields(record, outcome)
            results.append(
                {
                    "lead_id": record["id"],
                    "previous_status": previous,
                    "sheets_log_status": outcome["sheets_log_status"],
                    "sheets_log_error": outcome.get("sheets_log_error"),
                    "sheets_log_attempts": outcome.get("sheets_log_attempts"),
                    "sheets_log_idempotency_key": outcome.get(
                        "sheets_log_idempotency_key"
                    ),
                    "persisted_to": persisted,
                    "skipped": False,
                }
            )
    return {
        "attempted": sum(1 for r in results if not r["skipped"]),
        "sent": sum(1 for r in results if r["sheets_log_status"] == "sent"),
        "failed": sum(1 for r in results if r["sheets_log_status"] == "failed"),
        "skipped": sum(1 for r in results if r["skipped"]),
        "data": results,
    }


async def _idempotent_replay(
    consultation_id: str, fingerprint: str
) -> Optional[Dict[str, Any]]:
    """Original record for a same-payload retry; 409 on changed payload."""
    existing = await asyncio.to_thread(_get_consultation_by_id, consultation_id)
    if existing is None:
        return None
    if existing.get("idempotency_fingerprint") != fingerprint:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key already used with a different payload.",
        )
    return existing


async def _accept_consultation(
    consultation: Dict[str, Any], fingerprint: Optional[str]
) -> Tuple[Dict[str, Any], bool]:
    """Store a new lead; (record, created), replay returns created=False."""
    if not fingerprint:
        stored = await asyncio.to_thread(_store_consultation, consultation)
        return stored, True
    try:
        stored, created = await asyncio.to_thread(
            _store_consultation_idempotent, consultation
        )
    except LeadStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Lead store temporarily unavailable; "
                "retry with the same Idempotency-Key."
            ),
        )
    if not created and stored.get("idempotency_fingerprint") != fingerprint:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key already used with a different payload.",
        )
    return stored, created


async def _consultation_identity(
    request: ConsultationRequest, idempotency_key: Optional[str]
) -> Tuple[str, Optional[str], Optional[Dict[str, Any]]]:
    """(consultation_id, fingerprint, replay) for an intake request."""
    if not idempotency_key:
        return _new_consultation_id(), None, None
    fingerprint = hashlib.sha256(
        json.dumps(request.model_dump(), sort_keys=True, default=str).encode()
    ).hexdigest()
    consultation_id = "c_" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:16]
    replay = await _idempotent_replay(consultation_id, fingerprint)
    return consultation_id, fingerprint, replay


def _recommended_cards(
    request: ConsultationRequest,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Best-effort HustleHack card match; empty on any failure."""
    try:
        try:
            from backend.routes.cards import recommend_cards_for_consultation
        except ImportError:
            from routes.cards import recommend_cards_for_consultation
        card_match = recommend_cards_for_consultation(
            request.topic, request.query, limit=3
        )
        return card_match.get("cards", []), card_match.get("loadout")
    except Exception:
        return [], None


def _initial_alert_status(alert_required: bool, scoring: Dict[str, Any]) -> str:
    """Alert status stamped on a new lead record at intake."""
    if alert_required:
        return "queued"
    if scoring.get("quarantine_status") == "quarantined":
        return "quarantined"
    if scoring["route_band"] == "enterprise":
        return "already_alerted"
    return "not_required"


@v1_router.post(
    "/consultations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConsultationResponse,
    summary="Create a new AI consultation",
    description="Submit a consulting query and receive a deterministic routing recommendation with matched HustleHack strategy cards.",
)
async def create_consultation(
    request: ConsultationRequest,
    background_tasks: BackgroundTasks,
    idempotency_key: Optional[str] = Header(
        default=None, alias="Idempotency-Key", max_length=200
    ),
):
    """Create a consultation and score/route the lead in one step.

    Persisted to Postgres (DATABASE_URL) or Firestore when configured, else bounded in-memory.
    An Idempotency-Key makes retries safe: the same key + payload returns
    the original record; the same key with a different payload is a 409.
    """
    consultation_id, fingerprint, replay = await _consultation_identity(
        request, idempotency_key
    )
    if replay is not None:
        return replay
    recommended_cards, recommended_loadout = _recommended_cards(request)

    contact_email = _normalize_email(request.contact_email)
    priors: List[Dict[str, Any]] = []
    if contact_email:
        priors = await asyncio.to_thread(_prior_leads, contact_email, consultation_id)
    prior_24h, prior_30d = _prior_windows(priors)
    scoring = _score_consultation_lead(request, prior_24h, prior_30d, priors)
    created_at = _utc_now_iso()
    history = _score_history(
        priors,
        {
            "consultation_id": consultation_id,
            "created_at": created_at,
            "priority_score": scoring["priority_score"],
            "lead_tier": scoring["lead_tier"],
            "route_band": scoring["route_band"],
            "cards_implemented": scoring["cards_implemented"],
            "card_progress_points": scoring["card_progress_points"],
        },
    )
    alert_required = _enterprise_alert_required(scoring, priors)
    consultation = {
        "id": consultation_id,
        "topic": request.topic,
        "query": request.query,
        "recommendation": _build_recommendation(request.topic, request.query),
        "model": REFERENCE_MODEL_NAME,
        "confidence": 0.9,
        "mode": "reference-memory",
        "status": "completed",
        "created_at": created_at,
        "recommended_cards": recommended_cards,
        "recommended_loadout": recommended_loadout,
        "source_prompt_id": (request.source_prompt_id or "").strip() or None,
        # Persist lead contact details for follow-up. ConsultationResponse
        # filters these out, so they are stored but never returned publicly.
        "contact_email": contact_email,
        "organization": (request.organization or "").strip() or None,
        "context": request.context,
        "role": (request.role or "").strip() or None,
        "company_size": (request.company_size or "").strip() or None,
        "timeline": (request.timeline or "").strip() or None,
        "source_channel": (request.source_channel or "").strip() or None,
        "signals_24h": request.signals_24h,
        "estimated_value_usd": request.estimated_value_usd,
        "estimated_delivery_cost_usd": request.estimated_delivery_cost_usd,
        "idempotency_fingerprint": fingerprint,
        **scoring,
        # Nurture re-score: email-matched return briefs carry history.
        "submission_count": len(priors) + 1,
        "is_returning_lead": bool(priors),
        "previous_priority_score": (
            int(priors[0].get("priority_score") or 0) if priors else None
        ),
        "score_history": history,
        # Enterprise leads alert in the background on first crossing to
        # >=100 only; repeats of an already-alerted lead do not re-alert.
        # Idempotent replays return above and never re-alert.
        "alert_status": _initial_alert_status(alert_required, scoring),
        "alert_channels": [],
        "alert_attempts": 0,
        "alerted_at": None,
        "alert_detail": None,
        "sheets_log_status": sheets_initial_status(),
        "sheets_log_error": None,
        "sheets_log_attempts": 0,
        "sheets_log_attempted_at": None,
        "sheets_log_idempotency_key": sheets_idempotency_key({"id": consultation_id}),
    }
    # Proposal draft loop: >=100-pt enterprise leads clearing the
    # 4.50x gate get a draft-only record awaiting Juice's
    # approve/revise/reject. Nothing is sent outbound, ever.
    if draft_eligible(consultation):
        consultation.update(
            draft_fields(build_proposal_draft(consultation, created_at))
        )
    stored, created = await _accept_consultation(consultation, fingerprint)
    if not created:
        return stored  # replay: original record, never re-alert
    if priors:
        await asyncio.to_thread(
            _update_prior_leads,
            priors,
            {
                "latest_priority_score": scoring["priority_score"],
                "latest_lead_tier": scoring["lead_tier"],
                "latest_route_band": scoring["route_band"],
                "latest_route_url": scoring["route_url"],
                "last_seen_at": created_at,
                "submission_count": len(priors) + 1,
                "score_history": history,
                "latest_cards_implemented": scoring["cards_implemented"],
            },
        )
    # Sheets log leg: daemon thread, off the request path, every lead.
    threading.Thread(
        target=_dispatch_sheets_log, args=(dict(stored),), daemon=True
    ).start()
    if alert_required:
        # Daemon thread, not BackgroundTasks: with the http middleware in
        # backend/app.py, background tasks delayed the intake response by
        # the full alert retry window (observed 38s in production).
        # Snapshot before dispatch: the alert thread records its outcome
        # on the stored record, which must not mutate this response.
        snapshot = dict(stored)
        threading.Thread(
            target=_dispatch_enterprise_alert, args=(dict(stored),), daemon=True
        ).start()
        return snapshot
    return stored


@v1_router.get(
    "/lead-scoring/rules",
    status_code=status.HTTP_200_OK,
    summary="Lead-scoring rules and routing thresholds",
    description=(
        "Public, PII-free scoring contract: >=100 pts enterprise B2B "
        "(/consult), <100 developer track (/hustlehack/resources), "
        "4.50x multiplier gate for automated proposal drafts."
    ),
)
async def get_lead_scoring_rules():
    """Return the versioned scoring rules so clients can explain a route."""
    return scoring_rules()


@v1_router.get(
    "/lead-scoring/alerts",
    status_code=status.HTTP_200_OK,
    summary="Enterprise lead alerts queue (admin)",
    description=(
        "Admin-only: >=100-pt leads with alert delivery status "
        "(queued/sent/failed/not_configured). Requires LEADS_API_KEY."
    ),
)
async def list_lead_alerts(
    limit: int = Query(50, ge=1, le=100, description="Max alerts to return"),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """List enterprise leads and whether their alert actually delivered."""
    _require_leads_admin(x_api_key, authorization)
    enterprise = [
        record
        for record in await asyncio.to_thread(_list_consultations, skip=0, limit=100)
        if int(record.get("priority_score") or 0)
        >= int(record.get("enterprise_threshold") or 100)
    ][:limit]
    return {
        "configured_channels": configured_channels(os.environ),
        "total": len(enterprise),
        "data": [
            {
                "lead_id": r.get("id"),
                "created_at": r.get("created_at"),
                "priority_score": r.get("priority_score"),
                "organization": r.get("organization"),
                "contact_email": r.get("contact_email"),
                "role": r.get("role"),
                "topic": r.get("topic"),
                "alert_status": r.get("alert_status", "unknown"),
                "alert_channels": r.get("alert_channels", []),
                "alert_attempts": r.get("alert_attempts", 0),
                "alerted_at": r.get("alerted_at"),
                "alert_detail": r.get("alert_detail"),
            }
            for r in enterprise
        ],
    }


@v1_router.post(
    "/lead-scoring/sheets-log/retry",
    status_code=status.HTTP_200_OK,
    summary="Retry failed/queued Sheets lead-log appends (admin)",
    description=(
        "Admin-only (LEADS_API_KEY): re-append leads whose "
        "sheets_log_status is failed or queued (one lead via lead_id, "
        "else up to limit, newest first). Each attempt persists "
        "status/error/attempts; the stable per-lead idempotency key "
        "prevents duplicate rows at the receiver. Sheets logging is "
        "not live until a row is verified in the sheet."
    ),
)
async def retry_sheets_log(
    lead_id: Optional[str] = Query(default=None, max_length=120),
    limit: int = Query(10, ge=1, le=50, description="Max leads to retry"),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Retry Sheets-log appends for failed/queued leads (admin-only)."""
    _require_leads_admin(x_api_key, authorization)
    if lead_id and await asyncio.to_thread(_get_consultation_by_id, lead_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found."
        )
    return await asyncio.to_thread(_retry_sheets_log, limit, lead_id)


@v1_router.get(
    "/consultations",
    status_code=status.HTTP_200_OK,
    response_model=ConsultationListResponse,
    summary="List consultations with pagination (admin)",
    description="Admin-only: requires LEADS_API_KEY via X-API-Key or Bearer.",
)
async def list_consultations(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(10, ge=1, le=100, description="Maximum records to return"),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """List consultations with pagination (admin-only, fail-closed)."""
    _require_leads_admin(x_api_key, authorization)
    data, total = await asyncio.gather(
        asyncio.to_thread(_list_consultations, skip=skip, limit=limit),
        asyncio.to_thread(_count_consultations),
    )
    return {
        "data": data,
        "pagination": {"skip": skip, "limit": limit, "total": total},
    }


@v1_router.get(
    "/consultations/{consultation_id}",
    status_code=status.HTTP_200_OK,
    response_model=ConsultationResponse,
    summary="Retrieve a specific consultation (admin)",
    description="Admin-only: requires LEADS_API_KEY via X-API-Key or Bearer.",
)
async def get_consultation(
    consultation_id: str,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Retrieve a specific consultation by ID (admin-only, fail-closed)."""
    _require_leads_admin(x_api_key, authorization)
    if not consultation_id.startswith("c_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid consultation ID format",
        )

    consultation = await asyncio.to_thread(_get_consultation_by_id, consultation_id)
    if consultation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Consultation '{consultation_id}' not found",
        )

    return consultation


@v1_router.post(
    "/leads/{lead_id}/outcome",
    status_code=status.HTTP_200_OK,
    response_model=LeadOutcomeResponse,
    summary="Record lead outcome won/lost/override (admin)",
    description=(
        "Admin-only (LEADS_API_KEY): append a manual won/lost/override "
        "outcome for one lead. Stored append-only in Neon "
        "lead_outcomes plus latest fields on the lead record; "
        "recording is manual, scoring is not auto-tuned from it."
    ),
)
async def record_lead_outcome(
    lead_id: str,
    request: LeadOutcomeRequest,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Record Juice's won/lost/override call on one lead."""
    _require_leads_admin(x_api_key, authorization)
    if not lead_id.startswith("c_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lead ID format",
        )
    record = await asyncio.to_thread(_get_consultation_by_id, lead_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead '{lead_id}' not found",
        )
    event = {
        "status": request.status,
        "note": request.note,
        "value_usd": request.value_usd,
        "recorded_at": _utc_now_iso(),
        "priority_score": record.get("priority_score"),
        "lead_tier": record.get("lead_tier"),
        "route_band": record.get("route_band"),
    }
    history = list(record.get("outcome_history") or []) + [event]
    fields = {
        "outcome_status": request.status,
        "outcome_at": event["recorded_at"],
        "outcome_note": request.note,
        "outcome_value_usd": request.value_usd,
        "outcome_history": history[-20:],
    }
    persisted = await asyncio.to_thread(_record_lead_outcome, record, event, fields)
    return {
        "lead_id": lead_id,
        "outcome_status": request.status,
        "outcome_at": event["recorded_at"],
        "outcome_note": request.note,
        "outcome_value_usd": request.value_usd,
        "outcome_history": fields["outcome_history"],
        "persisted_to": persisted,
    }


@v1_router.get(
    "/lead-scoring/outcomes",
    status_code=status.HTTP_200_OK,
    summary="Lead outcome summary (admin)",
    description=(
        "Admin-only (LEADS_API_KEY): won/lost/override counts and won "
        "value across leads with a recorded outcome. Manual recording "
        "only; Learn is a report-only suggestion list, never "
        "automatic scoring-weight tuning."
    ),
)
async def lead_outcome_summary(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Aggregate recorded outcomes so the revenue loop is readable."""
    _require_leads_admin(x_api_key, authorization)
    records = await asyncio.to_thread(_list_consultations, skip=0, limit=1000)
    counts = {"won": 0, "lost": 0, "override": 0}
    won_value = 0.0
    decided = 0
    for record in records:
        outcome = record.get("outcome_status")
        if outcome in counts:
            counts[outcome] += 1
            if outcome in ("won", "lost"):
                decided += 1
            if outcome == "won" and record.get("outcome_value_usd"):
                won_value += float(record["outcome_value_usd"])
    return {
        "counts": counts,
        "decided": decided,
        "win_rate": (counts["won"] / decided) if decided else None,
        "won_value_usd": won_value,
        "leads_scanned": len(records),
    }


@v1_router.get(
    "/lead-scoring/learn-report",
    status_code=status.HTTP_200_OK,
    summary="Learn feedback report (admin, report-only)",
    description=(
        "Admin-only (LEADS_API_KEY): recorded outcomes aggregated "
        "by tier, score band, and route, with override rate and "
        "suggested scoring-weight adjustments. Report only -- "
        "suggestions are never auto-applied."
    ),
)
async def lead_learn_report(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Learn v1: suggest weight changes, apply none of them."""
    _require_leads_admin(x_api_key, authorization)
    records = await asyncio.to_thread(_list_consultations, skip=0, limit=1000)
    return build_learn_report(records, generated_at=_utc_now_iso())


@v1_router.get(
    "/lead-scoring/learn-proposals",
    status_code=status.HTTP_200_OK,
    summary="Learn tuning proposals (admin, report-only)",
    description=(
        "Admin-only (LEADS_API_KEY): per-rule scoring-weight "
        "proposals from won/lost evidence, with counts, effect, "
        "and confidence. Report only -- gates 100/60/4.50x and "
        "caps are unchanged, human approval is required, and "
        "nothing is applied."
    ),
)
async def lead_learn_proposals(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Tuning proposals for Juice to approve by hand; applies none."""
    _require_leads_admin(x_api_key, authorization)
    records = await asyncio.to_thread(_list_consultations, skip=0, limit=1000)
    return build_tuning_proposals(records, generated_at=_utc_now_iso())


@v1_router.get(
    "/lead-scoring/summary",
    status_code=status.HTTP_200_OK,
    summary="Lead State-of-the-Union summary (admin, no PII)",
    description=(
        "Admin-only (LEADS_API_KEY): counts-only summary over merged "
        "lead records (Neon durable store plus fallback copies) -- "
        "last-24h / last-7d volume by tier, route, and quarantine "
        "status, pending quarantine-review and proposal-draft "
        "queues, recorded outcomes, and alert / Sheets-log delivery "
        "status counts. No PII is included."
    ),
)
async def lead_scoring_summary(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """State of the Union numbers, safe to quote: counts, never PII."""
    _require_leads_admin(x_api_key, authorization)
    records = await asyncio.to_thread(_list_consultations, skip=0, limit=1000)
    return build_lead_summary(records, generated_at=_utc_now_iso())


@v1_router.get(
    "/admin/console-summary",
    status_code=status.HTTP_200_OK,
    summary="Admin console summary (admin, counts only, no PII)",
    description=(
        "Admin-only (LEADS_API_KEY, fail-closed): one counts-only "
        "aggregate over the governed systems -- quarantine review, "
        "manual nurture due, proposal drafts pending, Learn tuning "
        "proposals pending, Sheets-log failed/queued, canvas gate "
        "posture (publishable always false), and public MCP "
        "read-only status. No PII; applies and sends nothing."
    ),
)
async def admin_console_summary(
    x_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
):
    """Juice's steering numbers in one read: counts, never PII."""
    _require_leads_admin(x_api_key, authorization)
    records = await asyncio.to_thread(_list_consultations, skip=0, limit=1000)
    try:
        from backend.routes.mcp_public import TOOLS as _mcp_tools
    except ImportError:  # pragma: no cover - flat layout
        from routes.mcp_public import TOOLS as _mcp_tools  # type: ignore
    return build_admin_console_summary(
        records,
        generated_at=_utc_now_iso(),
        mcp_tool_names=[tool["name"] for tool in _mcp_tools],
    )


@v1_router.get(
    "/lead-scoring/quarantine",
    status_code=status.HTTP_200_OK,
    summary="Quarantine human-review queue (admin)",
    description=(
        "Admin-only (LEADS_API_KEY): leads held in quarantine "
        "(disposable email, missing org+role, repeat spam velocity) "
        "awaiting approve/reject. Alerts are suppressed while held."
    ),
)
async def list_quarantined_leads(
    limit: int = Query(50, ge=1, le=100, description="Max leads to return"),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """List leads awaiting a human-review decision."""
    _require_leads_admin(x_api_key, authorization)
    held = [
        record
        for record in await asyncio.to_thread(_list_consultations, skip=0, limit=1000)
        if record.get("quarantine_status") == "quarantined"
    ][:limit]
    return {
        "total": len(held),
        "data": [
            {
                "lead_id": r.get("id"),
                "created_at": r.get("created_at"),
                "priority_score": r.get("priority_score"),
                "organization": r.get("organization"),
                "contact_email": r.get("contact_email"),
                "role": r.get("role"),
                "topic": r.get("topic"),
                "quarantine_reasons": r.get("quarantine_reasons", []),
                "quarantine_reason": r.get("quarantine_reason"),
                "pre_quarantine_route": r.get("pre_quarantine_route"),
                "alert_status": r.get("alert_status", "unknown"),
            }
            for r in held
        ],
    }


@v1_router.post(
    "/leads/{lead_id}/review",
    status_code=status.HTTP_200_OK,
    response_model=LeadReviewResponse,
    summary="Approve/reject a quarantined lead (admin)",
    description=(
        "Admin-only (LEADS_API_KEY): approve restores the "
        "pre-quarantine route and fires the enterprise alert if "
        "that route is enterprise; reject keeps the lead "
        "quarantined with alerts suppressed."
    ),
)
async def review_quarantined_lead(
    lead_id: str,
    request: LeadReviewRequest,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Record Juice's approve/reject call on a quarantined lead."""
    _require_leads_admin(x_api_key, authorization)
    if not lead_id.startswith("c_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lead ID format",
        )
    record = await asyncio.to_thread(_get_consultation_by_id, lead_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead '{lead_id}' not found",
        )
    if record.get("quarantine_status") != "quarantined":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lead is not quarantined; nothing to review.",
        )
    reviewed_at = _utc_now_iso()
    fields: Dict[str, Any] = {
        "review_decision": request.decision,
        "review_note": request.note,
        "reviewed_at": reviewed_at,
    }
    alert_after = False
    if request.decision == "approve":
        restored = record.get("pre_quarantine_route") or {}
        fields.update(
            {
                "quarantine_status": "approved",
                "lead_tier": restored.get("lead_tier", "self-serve-starter"),
                "route_track": restored.get("route_track", "developer"),
                "route_band": restored.get("route_band", "self-serve"),
                "route_url": restored.get("route_url", "/hustlehack/resources"),
                "escalation_queue": restored.get("escalation_queue", "none"),
                "next_step_cta": restored.get("next_step_cta", ""),
            }
        )
        if fields["route_band"] == "enterprise":
            fields["alert_status"] = "queued"
            alert_after = True
        else:
            fields["alert_status"] = "not_required"
    else:
        fields.update({"quarantine_status": "rejected", "alert_status": "quarantined"})
    if (
        request.decision == "approve"
        and not record.get("proposal_draft")
        and draft_eligible({**record, **fields})
    ):
        # Human approved an enterprise lead clearing the 4.50x
        # gate: create its draft-only proposal record now.
        fields["proposal_draft_allowed"] = True
        fields.update(
            draft_fields(build_proposal_draft({**record, **fields}, reviewed_at))
        )
    persisted = await asyncio.to_thread(_persist_lead_fields, record, fields)
    if alert_after:
        # Human approved an enterprise lead: fire the suppressed
        # alert now, off the request path like intake alerts.
        threading.Thread(
            target=_dispatch_enterprise_alert,
            args=({**record, **fields},),
            daemon=True,
        ).start()
    return {
        "lead_id": lead_id,
        "quarantine_status": fields["quarantine_status"],
        "quarantine_reasons": record.get("quarantine_reasons", []),
        "review_decision": request.decision,
        "review_note": request.note,
        "reviewed_at": reviewed_at,
        "lead_tier": fields.get("lead_tier", record.get("lead_tier", "quarantine")),
        "route_band": fields.get("route_band", record.get("route_band", "quarantine")),
        "route_url": fields.get("route_url", record.get("route_url", "")),
        "escalation_queue": fields.get(
            "escalation_queue", record.get("escalation_queue", "human-review")
        ),
        "alert_status": fields["alert_status"],
        "persisted_to": persisted,
    }


@v1_router.get(
    "/leads/{lead_id}/proposal-draft",
    status_code=status.HTTP_200_OK,
    response_model=ProposalDraftResponse,
    summary="Read proposal draft (admin, draft-only)",
    description=(
        "Admin-only (LEADS_API_KEY): the draft-only proposal record "
        "for a >=100-pt enterprise lead that cleared the 4.50x "
        "multiplier gate, with version and decision history. "
        "Reading or approving a draft never sends anything outbound."
    ),
)
async def get_proposal_draft(
    lead_id: str,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Read Juice's pending/approved/rejected draft for one lead."""
    _require_leads_admin(x_api_key, authorization)
    if not lead_id.startswith("c_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lead ID format",
        )
    record = await asyncio.to_thread(_get_consultation_by_id, lead_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead '{lead_id}' not found",
        )
    draft = record.get("proposal_draft")
    if not draft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "No proposal draft for this lead: drafts are created "
                "only for >=100-pt enterprise leads clearing the "
                "4.50x multiplier gate, outside quarantine."
            ),
        )
    return {
        "lead_id": lead_id,
        "proposal_draft": draft,
        "proposal_draft_status": draft.get("status"),
        "proposal_draft_version": draft.get("version"),
        "outbound_sent": False,
        "persisted_to": [],
    }


@v1_router.post(
    "/leads/{lead_id}/proposal-draft/decision",
    status_code=status.HTTP_200_OK,
    response_model=ProposalDraftResponse,
    summary="Approve/revise/reject proposal draft (admin)",
    description=(
        "Admin-only (LEADS_API_KEY), zero-trust: approve only marks "
        "the draft approved_to_send for Juice to send manually -- "
        "no outbound send happens here. Revise (note required) "
        "regenerates the draft as a new version and returns it to "
        "pending_approval; reject closes it. Approve/reject require "
        "pending_approval (409 otherwise)."
    ),
)
async def decide_proposal_draft(
    lead_id: str,
    request: ProposalDraftDecisionRequest,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Record Juice's approve/revise/reject call on one draft."""
    _require_leads_admin(x_api_key, authorization)
    if not lead_id.startswith("c_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lead ID format",
        )
    record = await asyncio.to_thread(_get_consultation_by_id, lead_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead '{lead_id}' not found",
        )
    draft = record.get("proposal_draft")
    if not draft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No proposal draft for this lead.",
        )
    decided_at = _utc_now_iso()
    try:
        updated = apply_draft_decision(
            record, draft, request.decision, request.note, decided_at
        )
    except ValueError as exc:
        detail = str(exc)
        code = (
            status.HTTP_422_UNPROCESSABLE_ENTITY
            if "requires a note" in detail
            else status.HTTP_409_CONFLICT
        )
        raise HTTPException(status_code=code, detail=detail)
    fields = draft_fields(updated)
    event = {
        "action": request.decision,
        "version": updated["version"],
        "note": request.note,
        "recorded_at": decided_at,
        "status": updated["status"],
        "outbound_sent": False,
    }
    persisted = await asyncio.to_thread(_record_proposal_event, record, event, fields)
    return {
        "lead_id": lead_id,
        "proposal_draft": updated,
        "proposal_draft_status": updated["status"],
        "proposal_draft_version": updated["version"],
        "outbound_sent": False,
        "persisted_to": persisted,
    }


# Serializes nurture read-check-write so overlapping decisions
# (double submit, two tabs) cannot both pass the undecided check.
_NURTURE_DECISION_LOCK = threading.Lock()


def _decide_nurture_sync(lead_id, decision, note, decided_at):
    with _NURTURE_DECISION_LOCK:
        record = _get_consultation_by_id(lead_id)
        if record is None:
            raise LookupError(lead_id)
        # A newer brief from the same contact supersedes this draft,
        # matching the queue's newest-per-email selection.
        email = str(record.get("contact_email") or "").strip().lower()
        if email:
            for other in _merged_consultations(20000):
                if other.get("id") == lead_id:
                    continue
                if str(other.get("contact_email") or "").strip().lower() != email:
                    continue
                if str(other.get("created_at") or "") > str(
                    record.get("created_at") or ""
                ):
                    raise ValueError(
                        "nurture draft superseded by a newer brief " "from this contact"
                    )
        fields = apply_nurture_decision(
            record,
            decision,
            note,
            decided_at,
            datetime.now(timezone.utc),
        )
        persisted = _persist_lead_fields(record, fields)
        return record, fields, persisted


@v1_router.get(
    "/lead-scoring/nurture-queue",
    status_code=status.HTTP_200_OK,
    summary="Manual nurture queue (admin, draft-only)",
    description=(
        "Admin-only (LEADS_API_KEY): warm 60-99 leads due manual "
        "follow-up (48h after brief, no won/lost outcome, outside "
        "quarantine, newest brief per email), each with a "
        "draft-only message and suggested branch. Nothing is sent."
    ),
)
async def list_nurture_queue(
    limit: int = Query(50, ge=1, le=100, description="Max leads to return"),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Warm leads awaiting Juice's manual nurture call."""
    _require_leads_admin(x_api_key, authorization)
    # Scan past the 1,000 newest: due leads are the oldest, so a
    # newest-first truncation would hide exactly the due queue.
    records = await asyncio.to_thread(_merged_consultations, 20000)
    now = datetime.now(timezone.utc)
    return build_nurture_queue(
        records, now=now, generated_at=_utc_now_iso(), limit=limit
    )


@v1_router.post(
    "/leads/{lead_id}/nurture-decision",
    status_code=status.HTTP_200_OK,
    response_model=NurtureDecisionResponse,
    summary="Approve/reject nurture draft (admin, draft-only)",
    description=(
        "Admin-only (LEADS_API_KEY), zero-trust: approve only marks "
        "the nurture draft approved_to_send for Juice to send "
        "manually -- no outbound send happens here. Reject closes "
        "it. Non-warm, not-yet-due, quarantined, outcome-decided, "
        "or already-decided leads return 409."
    ),
)
async def decide_nurture_draft(
    lead_id: str,
    request: NurtureDecisionRequest,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Record Juice's approve/reject call on one nurture draft."""
    _require_leads_admin(x_api_key, authorization)
    if not lead_id.startswith("c_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lead ID format",
        )
    decided_at = _utc_now_iso()
    try:
        record, fields, persisted = await asyncio.to_thread(
            _decide_nurture_sync,
            lead_id,
            request.decision,
            request.note,
            decided_at,
        )
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead '{lead_id}' not found",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return {
        "lead_id": lead_id,
        "nurture_status": fields["nurture_status"],
        "nurture_decision": fields["nurture_decision"],
        "nurture_note": fields["nurture_note"],
        "nurture_decided_at": fields["nurture_decided_at"],
        "nurture_draft": fields["nurture_draft"],
        "outbound_sent": False,
        "persisted_to": persisted,
    }


@v1_router.post(
    "/canvas/validate",
    status_code=status.HTTP_200_OK,
    summary="Canvas scene validation bundle (admin)",
    description=(
        "Admin-only (LEADS_API_KEY): validate a canvas scene spec and "
        "return its render bundle manifest (scene, captions, gate "
        "verdict, bundle_hash). Nothing is rendered, stored, or "
        "published; publishable is always False and human approval "
        "is required."
    ),
)
async def validate_canvas_scene(
    request: CanvasValidateRequest,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Return the bundle manifest for one scene; held scenes included."""
    _require_leads_admin(x_api_key, authorization)
    return build_render_bundle(
        request.scene,
        claim_sources=request.claim_sources,
        created_at=_utc_now_iso(),
    )


@v1_router.post(
    "/canvas/render-preview",
    status_code=status.HTTP_200_OK,
    summary="Canvas SVG preview frames (admin)",
    description=(
        "Admin-only (LEADS_API_KEY): render deterministic SVG preview "
        "frames for a scene spec (one per copy segment, safe-zone "
        "guides, captions). Preview only -- no video, nothing stored "
        "or published; the safety-gate verdict rides along (held "
        "scenes are watermarked), publishable is always False and "
        "human approval is required."
    ),
)
async def render_canvas_preview(
    request: CanvasValidateRequest,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Return SVG preview frames for one scene; held scenes included."""
    _require_leads_admin(x_api_key, authorization)
    return render_preview(
        request.scene,
        claim_sources=request.claim_sources,
    )


@v1_router.post(
    "/submissions",
    status_code=status.HTTP_201_CREATED,
    response_model=SubmissionResponse,
    summary="Submit data for processing",
    description="Submit a bounded structured JSON payload for intake.",
)
async def create_submission(request: SubmitRequest):
    """Submit bounded data for processing."""
    if not request.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Submission data cannot be empty",
        )

    submission_id = _new_submission_id()
    submission = {
        "id": submission_id,
        "status": "received",
        "type": request.type or "general",
        "data_keys": list(request.data.keys()),
        "message": "Data successfully queued for processing",
        "mode": "reference-memory",
        "created_at": _utc_now_iso(),
    }
    return _store_submission(submission)


@v1_router.get(
    "/submissions/{submission_id}",
    status_code=status.HTTP_200_OK,
    response_model=SubmissionResponse,
    summary="Retrieve submission status",
    description="Get the status and details of a submission by ID.",
)
async def get_submission(submission_id: str):
    """Retrieve submission details and status."""
    if not submission_id.startswith("sub_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid submission ID format",
        )

    submission = _get_submission_by_id(submission_id)
    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission '{submission_id}' not found",
        )

    return submission


@v1_router.get(
    "/prompts",
    status_code=status.HTTP_200_OK,
    response_model=PromptListResponse,
    summary="List v1 reference prompts",
    description="Retrieve v1 reference prompt summaries; see /api/prompts/ "
    "for the full 446-entry SST (395 prompts + 51 skills).",
)
async def list_prompts():
    """List v1 prompts."""
    prompts = _list_prompts()
    return {"prompts": prompts, "total": len(prompts)}


@v1_router.get(
    "/prompts/{prompt_id}",
    status_code=status.HTTP_200_OK,
    response_model=PromptResponse,
    summary="Retrieve specific v1 prompt",
    description="Get details of a specific v1 prompt by ID.",
)
async def get_prompt(prompt_id: str):
    """Retrieve details of a specific v1 prompt."""
    if not prompt_id.startswith("p_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid prompt ID format",
        )

    prompt = _get_prompt_by_id(prompt_id)
    if prompt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt '{prompt_id}' not found",
        )

    return prompt


@v1_router.get(
    "/usage-analytics",
    status_code=status.HTTP_200_OK,
    response_model=UsageAnalyticsResponse,
    summary="Get reference usage telemetry",
    description="Retrieve sample usage metrics (labeled as reference telemetry).",
)
async def get_usage_analytics(
    period: str = Query("7d", description="Analytics period: 7d, 30d, or 90d")
):
    """Get usage statistics (explicitly labeled as reference mode)."""
    valid_periods = ["7d", "30d", "90d"]
    if period not in valid_periods:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid period. Must be one of: {', '.join(valid_periods)}",
        )

    return {
        "period": period,
        "mode": "reference",
        "total_requests": len(CONSULTATIONS) + len(SUBMISSIONS),
        "total_tokens_used": 0,
        "peak_hour": "N/A",
        "top_models": [REFERENCE_MODEL_NAME],
        "average_response_time_ms": 12,
    }


@v1_router.get(
    "/consult",
    include_in_schema=False,
    status_code=status.HTTP_200_OK,
)
async def get_consult_legacy(
    query: Optional[str] = Query(
        None, max_length=2000, description="Consultation query"
    )
):
    """Backward-compatible alias for the original consultation endpoint."""
    q = query or "General Inquiry"
    return {
        "status": "success",
        "query": q,
        "recommendation": _build_recommendation("general", q),
        "model": REFERENCE_MODEL_NAME,
        "confidence": 0.9,
        "mode": "reference",
    }


@v1_router.post(
    "/consult",
    include_in_schema=False,
    status_code=status.HTTP_201_CREATED,
)
async def post_consult_legacy(request: ConsultationRequest):
    """Backward-compatible alias for the original consultation POST route."""
    background_tasks = BackgroundTasks()
    result = await create_consultation(request, background_tasks)
    await background_tasks()
    return result


@v1_router.post(
    "/submit",
    include_in_schema=False,
    status_code=status.HTTP_201_CREATED,
)
async def submit_data_legacy(request: SubmitRequest):
    """Backward-compatible alias for the original submission route."""
    return await create_submission(request)


@v1_router.get(
    "/history",
    include_in_schema=False,
    status_code=status.HTTP_200_OK,
)
async def consultation_history_legacy(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(10, ge=1, le=100, description="Maximum records to return"),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None),
):
    """Backward-compatible alias for the old consultation history endpoint."""
    return await list_consultations(
        skip=skip, limit=limit, x_api_key=x_api_key, authorization=authorization
    )


@v1_router.get(
    "/analytics/usage",
    include_in_schema=False,
    status_code=status.HTTP_200_OK,
)
async def legacy_usage_analytics(
    period: str = Query("7d", description="Analytics period: 7d, 30d, or 90d")
):
    """Backward-compatible alias for the old usage analytics endpoint."""
    return await get_usage_analytics(period=period)
