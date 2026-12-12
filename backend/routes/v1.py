"""V1 API routes for ejesse.com with RESTful design, bounded inputs, and honest telemetry."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, FrozenSet, List, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

try:
    from backend.config import FirestoreService
except ImportError:
    from config import FirestoreService

v1_router = APIRouter(prefix="/api/v1", tags=["v1"])

MAX_SUBMISSION_KEYS = 50
MAX_SUBMISSION_BYTES = 32_768
MAX_IN_MEMORY_RECORDS = 256
REFERENCE_MODEL_NAME = "ejesse-reference-router"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_FREEMAIL_DOMAINS = frozenset(
    {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com", "aol.com"}
)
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
    priority_score: int = 50
    next_step_cta: str = (
        "Install `pip install mpl-starter` (MIT) or request a dedicated architecture sprint."
    )
    source_prompt_id: Optional[str] = None


class ConsultationListResponse(BaseModel):
    """Response payload for listing consultations."""

    data: List[ConsultationResponse]
    pagination: PaginationResponse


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


def _tier_for_score(score: int) -> Dict[str, Any]:
    if score >= 80:
        return {
            "lead_tier": "enterprise-priority",
            "priority_score": score,
            "next_step_cta": (
                "Priority Enterprise Architecture Review: deploy private 386-prompt SST "
                "vault + Gemini 4 / Antigravity SDK governance sprint."
            ),
        }
    if score >= 65:
        return {
            "lead_tier": "team-growth",
            "priority_score": score,
            "next_step_cta": (
                "Team Growth Track: bootstrap with `mpl-starter` (MIT) and schedule "
                "a custom CI/CD prompt evaluation integration."
            ),
        }
    return {
        "lead_tier": "self-serve-starter",
        "priority_score": score,
        "next_step_cta": (
            "Self-Serve Open Core: install `pip install mpl-starter` from "
            "github.com/hockhocking/mpl-starter or add organization details to escalate."
        ),
    }


def _score_consultation_lead(req: ConsultationRequest) -> Dict[str, Any]:
    score = 50
    if (req.organization or "").strip():
        score += 15
    if req.contact_email:
        domain = req.contact_email.split("@", 1)[-1].lower()
        score += 20 if domain not in _FREEMAIL_DOMAINS else 8
    topic_lower = req.topic.lower()
    if (
        "security" in topic_lower
        or "architecture" in topic_lower
        or "governance" in topic_lower
        or "performance" in topic_lower
    ):
        score += 10
    if len(req.query.strip()) >= 80:
        score += 5
    if req.source_prompt_id:
        score += 5
    return _tier_for_score(min(100, score))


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


def _store_consultation(record: Dict[str, Any]) -> Dict[str, Any]:
    try:
        service = FirestoreService("consultations")
        record_with_mode = {**record, "mode": "firestore"}
        return service.create(record["id"], record_with_mode)
    except RuntimeError:
        _evict_bounded(CONSULTATIONS, SEED_CONSULTATION_IDS)
        CONSULTATIONS[record["id"]] = record
        return record


def _get_consultation_by_id(consultation_id: str) -> Optional[Dict[str, Any]]:
    try:
        return FirestoreService("consultations").get(consultation_id)
    except RuntimeError:
        return CONSULTATIONS.get(consultation_id)


def _list_consultations(skip: int = 0, limit: int = 10) -> List[Dict[str, Any]]:
    try:
        return FirestoreService("consultations").list(skip=skip, limit=limit)
    except RuntimeError:
        ordered = sorted(
            CONSULTATIONS.values(), key=lambda item: item["created_at"], reverse=True
        )
        return ordered[skip : skip + limit]


def _count_consultations() -> int:
    try:
        return FirestoreService("consultations").count()
    except RuntimeError:
        return len(CONSULTATIONS)


def _store_submission(record: Dict[str, Any]) -> Dict[str, Any]:
    try:
        service = FirestoreService("submissions")
        record_with_mode = {**record, "mode": "firestore"}
        return service.create(record["id"], record_with_mode)
    except RuntimeError:
        _evict_bounded(SUBMISSIONS, SEED_SUBMISSION_IDS)
        SUBMISSIONS[record["id"]] = record
        return record


def _get_submission_by_id(submission_id: str) -> Optional[Dict[str, Any]]:
    try:
        return FirestoreService("submissions").get(submission_id)
    except RuntimeError:
        return SUBMISSIONS.get(submission_id)


def _store_prompt(record: Dict[str, Any]) -> Dict[str, Any]:
    try:
        service = FirestoreService("prompts")
        return service.create(record["id"], record)
    except RuntimeError:
        PROMPTS[record["id"]] = record
        return record


def _get_prompt_by_id(prompt_id: str) -> Optional[Dict[str, Any]]:
    try:
        return FirestoreService("prompts").get(prompt_id)
    except RuntimeError:
        return PROMPTS.get(prompt_id)


def _list_prompts() -> List[Dict[str, Any]]:
    try:
        return FirestoreService("prompts").list(skip=0, limit=100)
    except RuntimeError:
        return list(PROMPTS.values())


@v1_router.post(
    "/consultations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConsultationResponse,
    summary="Create a new AI consultation",
    description="Submit a consulting query and receive a deterministic routing recommendation with matched HustleHack strategy cards.",
)
async def create_consultation(request: ConsultationRequest):
    """Create a new AI consultation (persisted to Firestore when configured, else in-memory)."""
    consultation_id = _new_consultation_id()
    recommended_cards: List[Dict[str, Any]] = []
    recommended_loadout: Optional[Dict[str, Any]] = None
    try:
        try:
            from backend.routes.cards import recommend_cards_for_consultation
        except ImportError:
            from routes.cards import recommend_cards_for_consultation
        card_match = recommend_cards_for_consultation(
            request.topic, request.query, limit=3
        )
        recommended_cards = card_match.get("cards", [])
        recommended_loadout = card_match.get("loadout")
    except Exception:
        pass

    scoring = _score_consultation_lead(request)
    consultation = {
        "id": consultation_id,
        "topic": request.topic,
        "query": request.query,
        "recommendation": _build_recommendation(request.topic, request.query),
        "model": REFERENCE_MODEL_NAME,
        "confidence": 0.9,
        "mode": "reference-memory",
        "status": "completed",
        "created_at": _utc_now_iso(),
        "recommended_cards": recommended_cards,
        "recommended_loadout": recommended_loadout,
        "source_prompt_id": (request.source_prompt_id or "").strip() or None,
        # Persist lead contact details for follow-up. ConsultationResponse
        # filters these out, so they are stored but never returned publicly.
        "contact_email": request.contact_email,
        "organization": (request.organization or "").strip() or None,
        "context": request.context,
        **scoring,
    }
    return _store_consultation(consultation)


@v1_router.get(
    "/consultations",
    status_code=status.HTTP_200_OK,
    response_model=ConsultationListResponse,
    summary="List consultations with pagination",
    description="Retrieve a paginated list of consultations.",
)
async def list_consultations(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(10, ge=1, le=100, description="Maximum records to return"),
):
    """List consultations with pagination."""
    return {
        "data": _list_consultations(skip=skip, limit=limit),
        "pagination": {
            "skip": skip,
            "limit": limit,
            "total": _count_consultations(),
        },
    }


@v1_router.get(
    "/consultations/{consultation_id}",
    status_code=status.HTTP_200_OK,
    response_model=ConsultationResponse,
    summary="Retrieve a specific consultation",
    description="Get details of a specific consultation by ID.",
)
async def get_consultation(consultation_id: str):
    """Retrieve a specific consultation by ID."""
    if not consultation_id.startswith("c_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid consultation ID format",
        )

    consultation = _get_consultation_by_id(consultation_id)
    if consultation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Consultation '{consultation_id}' not found",
        )

    return consultation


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
    description="Retrieve v1 reference prompt summaries (use /api/prompts/ for full 386-prompt SST).",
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
    return await create_consultation(request)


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
):
    """Backward-compatible alias for the old consultation history endpoint."""
    return await list_consultations(skip=skip, limit=limit)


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
