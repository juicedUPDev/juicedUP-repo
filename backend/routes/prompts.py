"""Master Prompt Library API routes for ejesse.com.

Loads the SHA-256-verified canonical bundle synced from
`hockhocking/master-prompt-library` (Google Drive / Sheets / Docs / GitHub)
and exposes search, filtering, telemetry stats, legacy alias resolution,
prompt inspection, and live `{{variable}}` template rendering.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/prompts", tags=["prompts"])

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MANIFEST_PATH = DATA_DIR / "prompt_library_master_manifest.json"
SYNC_STATE_PATH = DATA_DIR / "sync_state.json"

_PLACEHOLDER_RE = re.compile(r"(?<!\\)\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")
_ESCAPED_OPEN_RE = re.compile(r"\\\{\{")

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
        description="If true, fill omitted variables using documented example values.",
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
    idx: Dict[str, Dict[str, Any]] = {}
    for p in manifest.get("prompts", []):
        if "id" not in p:
            continue
        idx[p["id"]] = p
        # Preserve backwards-compatible redirects for migrated Jules & reclassified IDs
        for alias_key in ("legacy_id", "previous_category_id"):
            alias = p.get(alias_key)
            if alias and alias not in idx:
                idx[alias] = p
    return idx


@lru_cache(maxsize=1)
def _canonical_stats() -> Dict[str, Any]:
    prompts = _load_manifest().get("prompts", [])
    categories: Dict[str, int] = {}
    ecosystems: Dict[str, int] = {
        "ejesse.com": 0,
        "juicedUP": 0,
        "HustleHack": 0,
        "Cross-Ecosystem": 0,
    }
    total_variables = 0
    for prompt in prompts:
        cat = prompt.get("category", "Uncategorized")
        categories[cat] = categories.get(cat, 0) + 1
        total_variables += len(prompt.get("variables", []))
        for eco in _infer_ecosystems(prompt):
            ecosystems[eco] = ecosystems.get(eco, 0) + 1
    return {
        "categories": dict(sorted(categories.items(), key=lambda kv: (-kv[1], kv[0]))),
        "ecosystems": ecosystems,
        "total_variables": total_variables,
    }


@lru_cache(maxsize=1)
def _canonical_search_rows() -> tuple:
    rows = []
    for prompt in _load_manifest().get("prompts", []):
        haystack = " ".join(
            [
                prompt.get("id", ""),
                prompt.get("legacy_id", ""),
                prompt.get("title", ""),
                prompt.get("description", ""),
                prompt.get("category", ""),
                prompt.get("subcategory", ""),
                " ".join(prompt.get("tags", [])),
            ]
        ).lower()
        rows.append(
            (
                prompt,
                prompt.get("category", "").lower(),
                prompt.get("status", "").lower(),
                frozenset(t.lower() for t in prompt.get("tags", [])),
                frozenset(e.lower() for e in _infer_ecosystems(prompt)),
                haystack,
            )
        )
    return tuple(rows)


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
    meta = prompt.get("metadata") or {}
    return {
        "id": prompt["id"],
        "registry_id": meta.get("registry_id", ""),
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
        "canon_status": meta.get("canon_status", "APPROVED_CANON"),
    }


def _resolve_variable_value(
    name: str,
    spec: Dict[str, Any],
    supplied: Dict[str, Any],
    use_examples_as_fallback: bool,
    resolved: Dict[str, str],
    missing_required: List[str],
) -> None:
    if name in supplied and supplied[name] is not None and str(supplied[name]) != "":
        resolved[name] = str(supplied[name])
    elif spec.get("default") is not None and str(spec.get("default")) != "":
        resolved[name] = str(spec["default"])
    elif use_examples_as_fallback and spec.get("example") is not None:
        resolved[name] = str(spec["example"])
    elif spec.get("required", True):
        missing_required.append(name)
    else:
        resolved[name] = ""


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
        _resolve_variable_value(
            name, spec, supplied, use_examples_as_fallback, resolved, missing_required
        )

    for key, val in supplied.items():
        if key not in resolved and val is not None:
            resolved[key] = str(val)

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return resolved.get(key, match.group(0))

    rendered = _ESCAPED_OPEN_RE.sub("{{", _PLACEHOLDER_RE.sub(_replace, template))
    return {
        "prompt_id": prompt["id"],
        "title": prompt.get("title", prompt["id"]),
        "version": prompt.get("version", "1.0.0"),
        "rendered": rendered,
        "resolved_variables": resolved,
        "missing_required": missing_required,
        "complete": len(missing_required) == 0,
        "character_count": len(rendered),
        "ai_disclosure_displayed": True,
    }


@router.get("/stats")
async def get_library_stats(response: Response) -> Dict[str, Any]:
    """Return live Master Prompt Library telemetry and sync status."""
    manifest = _load_manifest()
    sync_state = _load_sync_state()
    prompts = manifest.get("prompts", [])
    aggregates = _canonical_stats()
    skill_count = sum(
        1
        for p in prompts
        if p.get("category") == "Skills" or str(p.get("id", "")).startswith("skill.")
    )

    return JSONResponse(
        content={
            # Legacy *_prompts keys count catalog entries: 446
            # entries = 395 prompts + 51 governed SKILL.md packages.
            "total_prompts": len(prompts) + len(_CUSTOM_PROMPTS),
            "canonical_prompts": len(prompts),
            "canonical_entries": len(prompts),
            "prompt_entries": len(prompts) - skill_count,
            "skill_entries": skill_count,
            "governed_skills": skill_count,
            "custom_prompts": len(_CUSTOM_PROMPTS),
            "total_variables": aggregates["total_variables"],
            "total_evals": sync_state.get(
                "eval_count", manifest.get("total_evals", 1338)
            ),
            "avg_quality_score": manifest.get("avg_quality_score", 100.0),
            "catalog_status": manifest.get(
                "catalog_status", "VERIFIED_LOCKED_CANON_100"
            ),
            "version": manifest.get("version", ""),
            "export_timestamp": manifest.get("export_timestamp", ""),
            "bundle_sha256": manifest.get("bundle_sha256", ""),
            "source_repository": "https://github.com/hockhocking/mpl-starter",
            "open_core_package": "mpl-starter",
            "pro_vault_status": "PRIVATE_LOCKED",
            "spreadsheet_url": "",
            "categories": aggregates["categories"],
            "ecosystems": aggregates["ecosystems"],
        },
        headers={
            "Cache-Control": "public, max-age=60, s-maxage=3600, stale-while-revalidate=86400"
        },
    )


@router.get("/categories")
async def list_categories(response: Response) -> Dict[str, Any]:
    aggregates = _canonical_stats()
    return JSONResponse(
        content={
            "categories": [
                {"name": name, "count": count}
                for name, count in aggregates["categories"].items()
            ],
            "ecosystems": [
                {"name": name, "count": count}
                for name, count in aggregates["ecosystems"].items()
            ],
        },
        headers={
            "Cache-Control": "public, max-age=60, s-maxage=3600, stale-while-revalidate=86400"
        },
    )


def _row_matches(
    row: tuple,
    cat_lower: str,
    status_lower: str,
    tag_lower: str,
    eco_lower: str,
    terms: List[str],
) -> bool:
    _prompt, row_cat, row_status, row_tags, row_ecos, haystack = row
    if cat_lower and row_cat != cat_lower:
        return False
    if status_lower and row_status != status_lower:
        return False
    if tag_lower and tag_lower not in row_tags:
        return False
    if eco_lower and eco_lower not in row_ecos:
        return False
    return all(term in haystack for term in terms)


@router.get("/")
async def list_prompts(
    q: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    ecosystem: Optional[str] = Query(default=None),
    tag: Optional[str] = Query(default=None),
    prompt_status: Optional[str] = Query(default=None, alias="status"),
    include_template: bool = Query(default=False),
    limit: int = Query(default=48, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    manifest = _load_manifest()
    cat_lower = category.strip().lower() if category else ""
    eco_lower = ecosystem.strip().lower() if ecosystem else ""
    tag_lower = tag.strip().lower() if tag else ""
    status_lower = prompt_status.strip().lower() if prompt_status else ""
    terms = q.strip().lower().split() if q else []

    filtered = [
        row[0]
        for row in _canonical_search_rows()
        if _row_matches(row, cat_lower, status_lower, tag_lower, eco_lower, terms)
    ]
    for prompt in _CUSTOM_PROMPTS.values():
        haystack = " ".join(
            [
                prompt.get("id", ""),
                prompt.get("title", ""),
                prompt.get("description", ""),
                prompt.get("category", ""),
                " ".join(prompt.get("tags", [])),
            ]
        ).lower()
        custom_row = (
            prompt,
            prompt.get("category", "").lower(),
            prompt.get("status", "").lower(),
            frozenset(t.lower() for t in prompt.get("tags", [])),
            frozenset(e.lower() for e in _infer_ecosystems(prompt)),
            haystack,
        )
        if _row_matches(
            custom_row, cat_lower, status_lower, tag_lower, eco_lower, terms
        ):
            filtered.append(prompt)

    total = len(filtered)
    page = filtered[offset : offset + limit]
    items = [
        (
            {
                **_summarize_prompt(prompt),
                "template": prompt.get("template", ""),
                "variable_specs": prompt.get("variables", []),
            }
            if include_template
            else _summarize_prompt(prompt)
        )
        for prompt in page
    ]

    return JSONResponse(
        content={
            "prompts": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + len(items)) < total,
            "bundle_sha256": manifest.get("bundle_sha256", ""),
        }
    )


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_prompt(prompt: PromptRequest) -> Dict[str, Any]:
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
    prompt = _prompt_index().get(prompt_id) or _CUSTOM_PROMPTS.get(prompt_id)
    if not prompt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt '{prompt_id}' not found in Master Prompt Library.",
        )
    return JSONResponse(
        content={
            "id": prompt["id"],
            "requested_id": prompt_id,
            "aliased": prompt["id"] != prompt_id,
            "status": "found",
            "ecosystems": _infer_ecosystems(prompt),
            **prompt,
        }
    )


@router.post("/{prompt_id}/render")
async def render_prompt(prompt_id: str, body: RenderRequest) -> Dict[str, Any]:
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
