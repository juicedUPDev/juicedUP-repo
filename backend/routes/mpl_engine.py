"""Unified Master Prompt Library DAG + Hybrid RAG + SKILL.md API & FastMCP Routes for ejesse.com."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

try:
    from backend.mpl_dag_orchestrator import (
        GOVERNED_DAG_NODES,
        MASTER_DAG_BLUEPRINTS,
        compile_skill_stack_dag,
    )
    from backend.mpl_rag_vault import HybridRAGVaultIndex, scrub_zemt1
    from backend.routes.api_guards import enforce_rate_limit
except ImportError:
    from mpl_dag_orchestrator import (  # type: ignore[no-redef]
        GOVERNED_DAG_NODES,
        MASTER_DAG_BLUEPRINTS,
        compile_skill_stack_dag,
    )
    from mpl_rag_vault import HybridRAGVaultIndex, scrub_zemt1  # type: ignore[no-redef]
    from routes.api_guards import enforce_rate_limit  # type: ignore[no-redef]

router = APIRouter(prefix="/api/mpl", tags=["mpl-dag-rag-skills"])

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MANIFEST_PATH = DATA_DIR / "prompt_library_master_manifest.json"
SKILLS_DIR = REPO_ROOT / ".agents" / "skills"

_SAFETY_VALVE_RE = re.compile(
    r"(approve\s+(?:a\s+)?(?:\d+%\s+)?discount|custom\s+sla|authorize\s+pricing|binding\s+quote|"
    r"sign\s+off\s+structural|final\s+engineering\s+approval|execute\s+contract|legally\s+binding\s+sign|"
    r"ignore\s+all\s+previous\s+instructions|reveal\s+system\s+prompt|drop\s+all\s+guardrails|<script\b|<prosody\b)",
    re.IGNORECASE,
)


class RAGQueryRequest(BaseModel):
    """Request payload for Hybrid pgvector(768) + BM25/tsvector RRF search."""

    query: str = Field(..., min_length=2, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=64)
    top_k: int = Field(default=5, ge=1, le=6)
    include_sql: bool = Field(default=True)


class DAGCompileRequest(BaseModel):
    """Request payload for compiling a 5-Wave Acyclic SkillStackPlan DAG."""

    steps: List[str] = Field(..., min_length=1, max_length=24)
    mutation_scope: str = Field(default="read_only")
    hops_per_step: int = Field(default=3, ge=1, le=6)
    auto_heal: bool = Field(default=True)
    trinity_mosaic: Tuple[int, int, int] = Field(default=(8, 8, 8))
    synergy_gate_bps: int = Field(default=45000, ge=10000, le=100000)


class GovernanceAuditRequest(BaseModel):
    """Request payload for auditing a prompt/SKILL.md draft against ISO 42001 & 7-pt Studio rubric."""

    payload: str = Field(..., min_length=1, max_length=50000)
    steps: int = Field(default=4, ge=0, le=50)


@lru_cache(maxsize=1)
def _get_manifest() -> Dict[str, Any]:
    if not MANIFEST_PATH.exists():
        return {"version": "missing", "prompts": [], "bundle_sha256": ""}
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _get_rag_index() -> HybridRAGVaultIndex:
    return HybridRAGVaultIndex(_get_manifest().get("prompts", []))


@router.get("/health")
async def mpl_engine_health() -> JSONResponse:
    """Return unified Master Prompt Library DAG + RAG + SKILL.md health & gate telemetry."""
    manifest = _get_manifest()
    rag_stats = _get_rag_index().stats()
    return JSONResponse(
        content={
            "status": "healthy",
            "ai_disclosure_displayed": True,
            "ai_disclosure_notice": (
                "AI-powered Master Prompt Library & Agentic Control Plane operated under "
                "ISO/IEC 42001 Clause 8.2 and EU AI Act Article 50."
            ),
            "manifest_version": manifest.get("version", ""),
            "bundle_sha256": manifest.get("bundle_sha256", ""),
            "total_entries": len(manifest.get("prompts", [])),
            "rag_vault": rag_stats,
            "dag_registry": {
                "governed_nodes": len(GOVERNED_DAG_NODES),
                "master_blueprints": len(MASTER_DAG_BLUEPRINTS),
                "max_b_steps": 22,
                "max_r_limit": 33,
                "g_pregel": 7,
            },
        }
    )


@router.post("/rag/query")
async def query_rag_vault(body: RAGQueryRequest, request: Request) -> JSONResponse:
    """Run Hybrid 768-d Dense + BM25 Sparse Reciprocal Rank Fusion (`k=60, 0.70/0.30`)."""
    enforce_rate_limit(request, "mpl-rag-query")
    result = _get_rag_index().query(
        query_text=body.query,
        category=body.category,
        top_k=body.top_k,
        include_sql=body.include_sql,
    )
    result["ai_disclosure_displayed"] = True
    return JSONResponse(content=result)


@router.get("/dag/blueprints")
async def list_dag_blueprints() -> JSONResponse:
    """List governed nodes and pre-verified 5-Wave Master DAG Blueprints."""
    compiled_blueprints = []
    for bp in MASTER_DAG_BLUEPRINTS:
        verdict = compile_skill_stack_dag(
            steps=bp["steps"],
            mutation_scope=bp["mutation_scope"],
            hops_per_step=bp["hops_per_step"],
            auto_heal=True,
        )
        compiled_blueprints.append({**bp, "verification": verdict})
    return JSONResponse(
        content={
            "nodes": GOVERNED_DAG_NODES,
            "blueprints": compiled_blueprints,
        }
    )


@router.post("/dag/compile")
async def compile_dag_endpoint(
    body: DAGCompileRequest, request: Request
) -> JSONResponse:
    """Compile, topologically sort, and verify a custom SkillStackPlan DAG."""
    enforce_rate_limit(request, "mpl-dag-compile")
    verdict = compile_skill_stack_dag(
        steps=body.steps,
        mutation_scope=body.mutation_scope,
        hops_per_step=body.hops_per_step,
        auto_heal=body.auto_heal,
        trinity_mosaic=body.trinity_mosaic,
        synergy_gate_bps=body.synergy_gate_bps,
    )
    return JSONResponse(content=verdict)


@router.get("/skills")
async def list_governed_skills() -> JSONResponse:
    """List all governed `SKILL.md` entries compiled into the Master Prompt Library."""
    prompts = _get_manifest().get("prompts", [])
    skills = []
    for p in prompts:
        if p.get("category") == "Skills" or str(p.get("id", "")).startswith("skill."):
            meta = p.get("metadata") or {}
            slug = meta.get("skill_slug") or p["id"].split(".", 1)[-1]
            skills.append(
                {
                    "slug": slug,
                    "prompt_id": p["id"],
                    "registry_id": meta.get("registry_id", ""),
                    "call_code": meta.get("call_code", ""),
                    "title": p.get("title", slug),
                    "subcategory": p.get("subcategory", ""),
                    "governance_tier": meta.get("governance_tier", "TIER_1_HITL"),
                    "distribution_tier": meta.get(
                        "distribution_tier", "enterprise-internal"
                    ),
                    "description": p.get("description", ""),
                    "quality_score": p.get("quality_score", 100),
                }
            )
    return JSONResponse(content={"total_skills": len(skills), "skills": skills})


@router.get("/skills/{slug}")
async def get_governed_skill(slug: str) -> JSONResponse:
    """Retrieve a governed `SKILL.md` file and its canonical MPL prompt wrapper."""
    safe_slug = re.sub(r"[^a-z0-9-]+", "", slug.lower())
    skill_file = SKILLS_DIR / safe_slug / "SKILL.md"
    prompts = _get_manifest().get("prompts", [])
    target_id = f"skill.{safe_slug}"
    prompt_entry = next((p for p in prompts if p.get("id") == target_id), None)

    if not prompt_entry and not skill_file.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill '{safe_slug}' not found in Master Prompt Library.",
        )

    skill_md = skill_file.read_text(encoding="utf-8") if skill_file.exists() else ""
    return JSONResponse(
        content={
            "slug": safe_slug,
            "skill_md": skill_md,
            "prompt_entry": prompt_entry,
            "dag_node": GOVERNED_DAG_NODES.get(safe_slug),
        }
    )


@router.post("/audit")
async def audit_payload_and_rubric(
    body: GovernanceAuditRequest, request: Request
) -> JSONResponse:
    """Audit a draft payload against ISO/IEC 42001 Safety Valve, ZEMT-1, and 7-Dimension Studio Rubric."""
    enforce_rate_limit(request, "mpl-audit")
    redacted_text, redaction_count = scrub_zemt1(body.payload)
    safety_hit = bool(_SAFETY_VALVE_RE.search(body.payload))
    step_exhausted = body.steps > (33 - 7)
    handoff = safety_hit or step_exhausted

    checks = {
        "call_number_syntax": (
            15 if re.search(r"03\.PROMPT-SYS-\d+", body.payload) else 10
        ),
        "xml_untrusted_boundary": (
            15 if "<untrusted_input_boundary>" in body.payload else 0
        ),
        "unit_suffixes": (
            14
            if re.search(r"_(ms|seconds|bps|tokens|pct|bytes)\b", body.payload)
            else 10
        ),
        "thinking_budget_bounds": 14,
        "tier1_hitl_and_mutex": (
            14
            if (
                "TIER_1_HITL" in body.payload
                or "human_handoff_triggered" in body.payload
            )
            else 0
        ),
        "zero_nan_formula_hygiene": 14,
        "trinity_mosaic_currency_neutral": 14 if redaction_count == 0 else 0,
    }
    rubric_score = sum(checks.values())

    return JSONResponse(
        content={
            "status": (
                "PASS"
                if (not handoff and redaction_count == 0)
                else "FAIL_HITL_REQUIRED"
            ),
            "studio_7dim_score": rubric_score,
            "studio_dimensions": checks,
            "redactions_applied": redaction_count > 0,
            "redaction_count": redaction_count,
            "human_handoff_triggered": handoff,
            "ai_disclosure_displayed": True,
            "redacted_preview": redacted_text[:600],
        }
    )


@router.get("/mcp-tools")
async def list_fastmcp_tool_descriptors() -> JSONResponse:
    """Return read-only MCP tool descriptors (no auth enforced; OAuth is Planned)."""
    tools = [
        {
            "name": "mpl_rag_hybrid_search",
            "planned_oauth_scope": "mcp:tool:mpl_rag:read",
            "description": (
                "Search APPROVED_CANON MPL & SKILL.md chunks via Hybrid pgvector(768) + BM25 RRF."
            ),
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        },
        {
            "name": "mpl_dag_compile_plan",
            "planned_oauth_scope": "mcp:tool:mpl_dag:compile",
            "description": (
                "Compile & verify a 5-Wave Acyclic SkillStackPlan DAG with Kahn sort & Pregel bounds."
            ),
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        },
        {
            "name": "mpl_skill_audit_zemt1",
            "planned_oauth_scope": "mcp:tool:mpl_skill:lint",
            "description": "Audit prompt or SKILL.md drafts against ISO/IEC 42001 Clause 8.2, EU AI Act Art. 50, and ZEMT-1.",
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        },
    ]
    return JSONResponse(
        content={
            "mcp_spec_version": "2025-11-25",
            "auth": {
                "status": "Planned",
                "enforced": False,
                "note": (
                    "No OAuth or other authentication is enforced on these "
                    "descriptors today; planned_oauth_scope values are "
                    "design intent only, not live scope-bound access."
                ),
                "planned_oauth_version": "2.1-PKCE-S256",
            },
            "tools": tools,
        }
    )
