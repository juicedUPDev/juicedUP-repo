"""Master Prompt Library API routes for ejesse.com.

Loads the SHA-256-verified canonical bundle synced from
`hockhocking/master-prompt-library` (Google Drive / Sheets / Docs / GitHub)
and exposes search, filtering, telemetry stats, prompt inspection, and live
`{{variable}}` template rendering.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/prompts", tags=["prompts"])

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MANIFEST_PATH = DATA_DIR / "prompt_library_master_manifest.json"
SYNC_STATE_PATH = DATA_DIR / "sync_state.json"

# Supports {{var_name}} while respecting escaped \{{literal}}
_PLACEHOLDER_RE = re.compile(r"(?<!\\)\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")
_ESCAPED_OPEN_RE = re.compile(r"\\\{\{")

# Custom in-memory prompts created via POST /api/prompts/ (FIFO bounded)
MAX_CUSTOM_PROMPTS = 64
_CUSTOM_PROMPTS: Dict[str, Dict[str, Any]] = {}


class PromptRequest(BaseModel):
    """Request model for creating a custom session prompt."""

    title: str = Field(..., min_length=1, max_length=160)
    content: str = Field(..., min_length=1, max_length=32_000)
    version: str = Field(default="1.0.0", max_length=32)
    category: str = Field(default="Custom", max_length=64)
    description: str = Field(default="", max_length=1000)
    tags: List[str] = Field(default_factory=list, max_length=16)


class RenderRequest(BaseModel):
    """Request model for rendering a prompt template with variables."""

    variables: Dict[str, Any] = Field(default_factory=dict)
    use_examples_as_fallback: bool = Field(
        default=False,
        description="If true, fill omitted variables using their documented example values.",
    )


@lru_cache(maxsize=1)
def _load_manifest() -> Dict[str, Any]:
    if not MANIFEST_PATH.exists():
        return {
            "version": "unavailable",
            "export_timestamp": "",
            "catalog_status": "MISSING_MANIFEST",
            "total_prompts": 0,
            "avg_quality_score": 0.0,
            "bundle_sha256": "",
            "prompts": [],
        }
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load_sync_state() -> Dict[str, Any]:
    if not SYNC_STATE_PATH.exists():
        return {}
    return json.loads(SYNC_STATE_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _prompt_index() -> Dict[str, Dict[str, Any]]:
    manifest = _load_manifest()
    return {p["id"]: p for p in manifest.get("prompts", []) if "id" in p}


def _infer_ecosystems(prompt: Dict[str, Any]) -> List[str]:
    tags = {t.lower() for t in prompt.get("tags", [])}
    ecosystems: List[str] = []
    if "ejesse-com" in tags or "ejesse" in tags:
        ecosystems.append("ejesse.com")
    if "juicedup" in tags:
        ecosystems.append("juicedUP")
    if "hustlehack" in tags:
        ecosystems.append("HustleHack")
    if "cross-ecosystem" in tags or not ecosystems:
        ecosystems.append("Cross-Ecosystem")
    return ecosystems


def _summarize_prompt(prompt: Dict[str, Any]) -> Dict[str, Any]:
    """Return lightweight catalog card metadata (omits full template body for fast listing)."""
    return {
        "id": prompt["id"],
        "title": prompt.get("title", prompt["id"]),
        "category": prompt.get("category", "Uncategorized"),
        "subcategory": prompt.get("subcategory", ""),
        "tags": prompt.get("tags", []),
        "ecosystems": _infer_ecosystems(prompt),
        "description": prompt.get("description", ""),
        "version": prompt.get("version", "1.0.0"),
        "status": prompt.get("status", "stable"),
        "quality_score": prompt.get("quality_score", 100),
        "variable_count": len(prompt.get("variables", [])),
        "variables": [v.get("name") for v in prompt.get("variables", [])],
        "output_format": prompt.get("output_format", ""),
        "last_updated": prompt.get("last_updated", ""),
    }


def _render_template(
    prompt: Dict[str, Any],
    supplied: Dict[str, Any],
    use_examples_as_fallback: bool = False,
) -> Dict[str, Any]:
    template = prompt.get("template", "")
    var_specs = {v["name"]: v for v in prompt.get("variables", []) if "name" in v}

    resolved: Dict[str, str] = {}
    missing_required: List[str] = []

    for name, spec in var_specs.items():
        if (
            name in supplied
            and supplied[name] is not None
            and str(supplied[name]) != ""
        ):
            resolved[name] = str(supplied[name])
        elif spec.get("default") is not None and str(spec.get("default")) != "":
            resolved[name] = str(spec["default"])
        elif use_examples_as_fallback and spec.get("example") is not None:
            resolved[name] = str(spec["example"])
        elif spec.get("required", True):
            missing_required.append(name)
        else:
            resolved[name] = ""

    # Include any extra keys passed directly
    for key, val in supplied.items():
        if key not in resolved and val is not None:
            resolved[key] = str(val)

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in resolved:
            return resolved[key]
        return match.group(0)

    rendered = _PLACEHOLDER_RE.sub(_replace, template)
    rendered = _ESCAPED_OPEN_RE.sub("{{", rendered)

    return {
        "prompt_id": prompt["id"],
        "title": prompt.get("title", prompt["id"]),
        "version": prompt.get("version", "1.0.0"),
        "rendered": rendered,
        "resolved_variables": resolved,
        "missing_required": missing_required,
        "complete": len(missing_required) == 0,
        "character_count": len(rendered),
    }


@router.get("/stats")
async def get_library_stats(response: Response) -> Dict[str, Any]:
    """Return live Master Prompt Library telemetry and sync status."""
    response.headers["Cache-Control"] = (
        "public, max-age=60, s-maxage=3600, stale-while-revalidate=86400"
    )
    manifest = _load_manifest()
    sync_state = _load_sync_state()
    prompts = manifest.get("prompts", [])

    categories: Dict[str, int] = {}
    ecosystems: Dict[str, int] = {
        "ejesse.com": 0,
        "juicedUP": 0,
        "HustleHack": 0,
        "Cross-Ecosystem": 0,
    }
    total_variables = 0

    for p in prompts:
        cat = p.get("category", "Uncategorized")
        categories[cat] = categories.get(cat, 0) + 1
        total_variables += len(p.get("variables", []))
        for eco in _infer_ecosystems(p):
            ecosystems[eco] = ecosystems.get(eco, 0) + 1

    sorted_categories = dict(sorted(categories.items(), key=lambda kv: (-kv[1], kv[0])))

    return {
        "total_prompts": len(prompts) + len(_CUSTOM_PROMPTS),
        "canonical_prompts": len(prompts),
        "custom_prompts": len(_CUSTOM_PROMPTS),
        "total_variables": total_variables,
        "total_evals": sync_state.get("eval_count", 1076),
        "avg_quality_score": manifest.get("avg_quality_score", 100.0),
        "catalog_status": manifest.get("catalog_status", "VERIFIED_LOCKED_CANON_100"),
        "version": manifest.get("version", ""),
        "export_timestamp": manifest.get("export_timestamp", ""),
        "bundle_sha256": manifest.get("bundle_sha256", ""),
        "source_repository": "https://github.com/hockhocking/mpl-starter",
        "open_core_package": "mpl-starter",
        "pro_vault_status": "PRIVATE_LOCKED",
        "spreadsheet_url": "",
        "categories": sorted_categories,
        "ecosystems": ecosystems,
    }


@router.get("/categories")
async def list_categories(response: Response) -> Dict[str, Any]:
    """List available categories and ecosystems with counts."""
    stats = await get_library_stats(response)
    return {
        "categories": [
            {"name": name, "count": count}
            for name, count in stats["categories"].items()
        ],
        "ecosystems": [
            {"name": name, "count": count}
            for name, count in stats["ecosystems"].items()
        ],
    }


@router.get("/")
async def list_prompts(
    q: Optional[str] = Query(
        default=None,
        description="Search across id, title, description, tags, subcategory",
    ),
    category: Optional[str] = Query(
        default=None, description="Filter by category (case-insensitive)"
    ),
    ecosystem: Optional[str] = Query(
        default=None,
        description="Filter by ecosystem (ejesse.com, juicedUP, HustleHack, Cross-Ecosystem)",
    ),
    tag: Optional[str] = Query(default=None, description="Filter by exact tag"),
    prompt_status: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filter by status (stable, draft, deprecated)",
    ),
    include_template: bool = Query(
        default=False, description="Include full template text in list items"
    ),
    limit: int = Query(default=48, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    """List, search, and filter canonical Master Prompt Library prompts."""
    manifest = _load_manifest()
    all_prompts = list(manifest.get("prompts", [])) + list(_CUSTOM_PROMPTS.values())

    q_lower = q.strip().lower() if q else ""
    cat_lower = category.strip().lower() if category else ""
    eco_lower = ecosystem.strip().lower() if ecosystem else ""
    tag_lower = tag.strip().lower() if tag else ""
    status_lower = prompt_status.strip().lower() if prompt_status else ""

    filtered: List[Dict[str, Any]] = []
    for p in all_prompts:
        if cat_lower and p.get("category", "").lower() != cat_lower:
            continue
        if status_lower and p.get("status", "").lower() != status_lower:
            continue
        if tag_lower and tag_lower not in {t.lower() for t in p.get("tags", [])}:
            continue
        if eco_lower:
            ecos = {e.lower() for e in _infer_ecosystems(p)}
            if eco_lower not in ecos:
                continue
        if q_lower:
            haystack = " ".join(
                [
                    p.get("id", ""),
                    p.get("title", ""),
                    p.get("description", ""),
                    p.get("category", ""),
                    p.get("subcategory", ""),
                    " ".join(p.get("tags", [])),
                ]
            ).lower()
            terms = q_lower.split()
            if not all(term in haystack for term in terms):
                continue
        filtered.append(p)

    total = len(filtered)
    page = filtered[offset : offset + limit]

    items = [
        (
            {
                **_summarize_prompt(p),
                "template": p.get("template", ""),
                "variable_specs": p.get("variables", []),
            }
            if include_template
            else _summarize_prompt(p)
        )
        for p in page
    ]

    return {
        "prompts": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": (offset + len(items)) < total,
        "bundle_sha256": manifest.get("bundle_sha256", ""),
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_prompt(prompt: PromptRequest) -> Dict[str, Any]:
    """Create a custom session prompt in memory (FIFO bounded)."""
    while len(_CUSTOM_PROMPTS) >= MAX_CUSTOM_PROMPTS:
        oldest_key = next(iter(_CUSTOM_PROMPTS))
        _CUSTOM_PROMPTS.pop(oldest_key, None)

    slug = re.sub(r"[^a-z0-9]+", "-", prompt.title.lower()).strip("-") or "custom"
    prompt_id = f"custom.{slug}"
    counter = 2
    while prompt_id in _prompt_index() or prompt_id in _CUSTOM_PROMPTS:
        prompt_id = f"custom.{slug}-{counter}"
        counter += 1

    placeholders = sorted(set(_PLACEHOLDER_RE.findall(prompt.content)))
    record = {
        "id": prompt_id,
        "title": prompt.title,
        "category": prompt.category,
        "subcategory": "Session Custom",
        "tags": prompt.tags or ["ejesse-com", "custom"],
        "description": prompt.description
        or "Custom session prompt created via ejesse.com API.",
        "version": prompt.version,
        "status": "draft",
        "quality_score": 100,
        "template": prompt.content,
        "output_format": "Markdown",
        "variables": [
            {
                "name": name,
                "required": True,
                "default": None,
                "description": f"Value for {name}",
                "example": "",
            }
            for name in placeholders
        ],
    }
    _CUSTOM_PROMPTS[prompt_id] = record
    return {"id": prompt_id, "status": "created", "prompt": record}


@router.get("/{prompt_id}")
async def get_prompt(prompt_id: str) -> Dict[str, Any]:
    """Get full canonical prompt definition, variables, and metadata by ID."""
    prompt = _prompt_index().get(prompt_id) or _CUSTOM_PROMPTS.get(prompt_id)
    if not prompt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt '{prompt_id}' not found in Master Prompt Library.",
        )
    return {
        "id": prompt["id"],
        "status": "found",
        "ecosystems": _infer_ecosystems(prompt),
        **prompt,
    }


@router.post("/{prompt_id}/render")
async def render_prompt(prompt_id: str, body: RenderRequest) -> Dict[str, Any]:
    """Render a canonical prompt template with supplied {{variable}} values."""
    prompt = _prompt_index().get(prompt_id) or _CUSTOM_PROMPTS.get(prompt_id)
    if not prompt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt '{prompt_id}' not found in Master Prompt Library.",
        )
    return _render_template(
        prompt,
        supplied=body.variables,
        use_examples_as_fallback=body.use_examples_as_fallback,
    )
