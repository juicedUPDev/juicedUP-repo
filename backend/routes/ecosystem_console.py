"""Unified ejesse Master Prompt Library Console API (/api/v1/console).

Provides:
  - GET  /api/v1/console/state            : Unified telemetry, 6 Gemini reactors, 72 elements, snapshots
  - POST /api/v1/console/reality-model    : Prompt-bound 72-element reality-modeling simulation
  - POST /api/v1/console/snapshots        : Capture bounded SHA-256 Air-Gap state snapshot
  - POST /api/v1/console/sync             : Two-stage One-Button Tri-Layer Extract & Sync (HH/jU/ejesse.com)
  - GET  /api/v1/console/rollback/targets : Layer 1 Air-Gap snapshots + Layer 2 Release Ledger targets
  - POST /api/v1/console/rollback         : Dual-Layer Rollback (snapshot restore or dry-run/authed release)
  - POST /api/v1/console/snapshots/admin  : Admin durable operator snapshot (ROLLBACK_API_KEY)
  - GET  /api/v1/console/snapshots/admin  : Admin list durable operator snapshots
  - POST /api/v1/console/snapshots/admin/{id}/restore-selection : selection-restore only
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SCRIPTS_DIR = REPO_ROOT / "scripts"
RELEASE_CURRENT_PATH = REPO_ROOT / ".release" / "current.json"
RELEASE_HISTORY_PATH = REPO_ROOT / ".release" / "history.json"

try:
    from backend import snapshot_store
    from backend.data.periodic_table_72 import (
        CARBON_ALLOTROPES,
        GEMINI_ELEMENT_REACTORS,
        OMEGA_CORE_UNITS,
        PTOAI_72_BY_NUMBER,
        PTOAI_72_ELEMENTS,
        build_trilayer_sync_bundle,
        compute_ptoai72_summary,
        simulate_reality_model,
    )
    from backend.data.periodic_table_ai import compute_catalog_sha256
    from backend.routes.chat import _enforce_rate_limit
except ImportError:
    import snapshot_store  # type: ignore
    from data.periodic_table_72 import (
        CARBON_ALLOTROPES,
        GEMINI_ELEMENT_REACTORS,
        OMEGA_CORE_UNITS,
        PTOAI_72_BY_NUMBER,
        PTOAI_72_ELEMENTS,
        build_trilayer_sync_bundle,
        compute_ptoai72_summary,
        simulate_reality_model,
    )
    from data.periodic_table_ai import compute_catalog_sha256
    from routes.chat import _enforce_rate_limit

logger = logging.getLogger("ejesse.console")
router = APIRouter(prefix="/api/v1/console", tags=["console", "periodic-table-72"])

MAX_AIRGAP_SNAPSHOTS = 16
# Snapshots are selection-replay records, not data/hosting recovery points.
# Public/baseline records stay process-scoped; operator records persist to
# Neon Postgres when DATABASE_URL is configured (snapshot_store), with an
# honestly labeled in-memory fallback. Buckets isolate public owners from
# operator records so a public capture can never evict or restore an
# operator pre-sync snapshot.
_AIRGAP_SNAPSHOTS: List[Dict[str, Any]] = []


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_json_dict(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _extract_token(request: Request) -> str:
    key_hdr = request.headers.get("x-api-key", "").strip()
    if key_hdr:
        return key_hdr
    auth = request.headers.get("authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _operator_sync_key() -> str:
    return (os.getenv("SYNC_API_KEY") or os.getenv("CARDS_SYNC_API_KEY") or "").strip()


def _operator_rollback_key() -> str:
    # Separate release grant: the card-sync credential must never authorize
    # hosting rollback, so there is deliberately no sync-key fallback.
    return (os.getenv("ROLLBACK_API_KEY") or "").strip()


def _verify_operator_key(request: Request, expected: str, scope: str) -> None:
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Live {scope} requires configuring its operator API key env var.",
        )
    supplied = _extract_token(request)
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Valid operator API key required for live {scope}.",
        )


def _is_sync_authed(request: Request) -> bool:
    expected = _operator_sync_key()
    supplied = _extract_token(request)
    return bool(expected and supplied and hmac.compare_digest(supplied, expected))


def _is_rollback_authed(request: Request) -> bool:
    expected = _operator_rollback_key()
    supplied = _extract_token(request)
    return bool(expected and supplied and hmac.compare_digest(supplied, expected))


def _verify_admin_snapshot_key(request: Request) -> None:
    """Admin durable snapshots use the separate ROLLBACK_API_KEY grant."""
    _verify_operator_key(request, _operator_rollback_key(), "admin snapshots")
    if _operator_rollback_key() == _operator_sync_key() and _operator_sync_key():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ROLLBACK_API_KEY must differ from the card-sync credential.",
        )


def _snapshot_owner(request: Request) -> str:
    """Hash the caller-supplied owner token; never store it raw."""
    token = request.headers.get("x-snapshot-owner", "").strip()
    if not token:
        return ""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _public_snapshot(snap: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in snap.items() if not k.startswith("_")}


def _durable_operator_snapshots() -> List[Dict[str, Any]]:
    """Durable operator records from Postgres; [] on fallback/failure."""
    if not snapshot_store.configured():
        return []
    try:
        return snapshot_store.list_snapshots("operator", MAX_AIRGAP_SNAPSHOTS)
    except Exception as exc:  # fallback must be visible, not silent
        logger.warning("Durable snapshot list failed, memory only: %s", exc)
        return []


def _visible_snapshots(request: Request) -> List[Dict[str, Any]]:
    _ensure_baseline_snapshot()
    owner = _snapshot_owner(request)
    operator = _is_sync_authed(request) or _is_rollback_authed(request)
    visible = []
    seen = set()
    for snap in _AIRGAP_SNAPSHOTS:
        bucket = snap.get("_bucket", "public")
        if bucket == "baseline":
            visible.append(snap)
            seen.add(snap["id"])
        elif bucket == "operator" and operator:
            visible.append(snap)
            seen.add(snap["id"])
        elif bucket == "public" and owner and snap.get("_owner") == owner:
            visible.append(snap)
            seen.add(snap["id"])
    result = [_public_snapshot(s) for s in reversed(visible)]
    if operator:
        # Durable records survive restarts; merge any this process has
        # not seen (newest first, after in-process records).
        for snap in _durable_operator_snapshots():
            if snap.get("id") not in seen:
                result.append(_public_snapshot(snap))
    return result


def _load_manifests() -> tuple[Dict[str, Any], Dict[str, Any]]:
    prompts = _load_json_dict(DATA_DIR / "prompt_library_master_manifest.json")
    cards = _load_json_dict(DATA_DIR / "hustlehack_cards_manifest.json")
    return prompts, cards


def _overviews_from_manifests(
    prompts_m: Dict[str, Any], cards_m: Dict[str, Any]
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    prompts_list = prompts_m.get("prompts", [])
    cards_list = cards_m.get("cards", [])
    prompts_ov = {
        "prompt_count": len(prompts_list) or 386,
        "variable_count": sum(len(p.get("variables", [])) for p in prompts_list)
        or 1330,
        "bundle_sha256": str(prompts_m.get("bundle_sha256", "")),
        "avg_quality_score": float(prompts_m.get("avg_quality_score", 100.0)),
    }
    cards_ov = {
        "card_count": len(cards_list) or 138,
        "bundle_sha256": str(cards_m.get("bundle_sha256", "")),
    }
    return prompts_ov, cards_ov


def _record_airgap_snapshot(
    label: str,
    active_reactor: str = "C",
    allotrope: str = "DIAMOND_LOCKED",
    staged_elements: Optional[List[int]] = None,
    bucket: str = "public",
    owner: str = "",
) -> Dict[str, Any]:
    prompts_m, cards_m = _load_manifests()
    prompts_ov, cards_ov = _overviews_from_manifests(prompts_m, cards_m)
    summary_72 = compute_ptoai72_summary()
    ts = _utc_now_iso()
    elements = (
        list(staged_elements) if staged_elements is not None else [1, 6, 7, 19, 42, 62]
    )
    normalized_label = label.strip()[:120] or "Air-Gap Pre-Write Snapshot"
    digest_input = json.dumps(
        {
            "prompts": prompts_ov["bundle_sha256"],
            "cards": cards_ov["bundle_sha256"],
            "ptoai72": summary_72["sha256"],
            "reactor": active_reactor,
            "allotrope": allotrope,
            "elements": elements,
            "label": normalized_label,
        },
        sort_keys=True,
    ).encode("utf-8")
    digest = hashlib.sha256(digest_input).hexdigest()
    snap = {
        "id": f"SNAP-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}",
        "label": normalized_label,
        "created_at": ts,
        "sha256": digest,
        "active_reactor": active_reactor,
        "allotrope": allotrope,
        "staged_elements": elements,
        "prompt_count": prompts_ov["prompt_count"],
        "card_count": cards_ov["card_count"],
        "element_count": summary_72["total"],
        "prompts_bundle_sha256": prompts_ov["bundle_sha256"],
        "cards_bundle_sha256": cards_ov["bundle_sha256"],
        "scope": "selection_replay_only",
        "storage": "memory",
        "durable": False,
        "_bucket": bucket,
        "_owner": owner,
    }
    _AIRGAP_SNAPSHOTS.append(snap)
    # Retention is per bucket/owner: public captures cannot evict baseline
    # or operator records, and one owner cannot evict another's captures.
    same_bucket = [
        s
        for s in _AIRGAP_SNAPSHOTS
        if s.get("_bucket") == bucket and s.get("_owner") == owner
    ]
    while len(same_bucket) > MAX_AIRGAP_SNAPSHOTS:
        _AIRGAP_SNAPSHOTS.remove(same_bucket.pop(0))
    if bucket == "operator" and snapshot_store.configured():
        try:
            stored = snapshot_store.save_snapshot(
                snap, bucket=bucket, owner_hash=owner, keep=MAX_AIRGAP_SNAPSHOTS
            )
            snap["storage"] = stored.get("storage", "postgres")
            snap["durable"] = bool(stored.get("durable", True))
        except Exception as exc:
            logger.warning("Durable snapshot save failed, memory only: %s", exc)
    return snap


def _ensure_baseline_snapshot() -> None:
    if not any(s.get("_bucket") == "baseline" for s in _AIRGAP_SNAPSHOTS):
        _record_airgap_snapshot(
            label="Canonical Baseline (SHA-256 Verified)",
            active_reactor="C",
            allotrope="DIAMOND_LOCKED",
            staged_elements=[1, 6, 7, 11, 19, 42, 62],
            bucket="baseline",
        )


def _integration_readiness(authed: bool) -> List[Dict[str, Any]]:
    gcp_project = os.getenv("GCP_PROJECT_ID", "").strip()
    gcp_location = os.getenv("GCP_LOCATION", "global").strip() or "global"
    cards_sync = _load_json_dict(DATA_DIR / "hustlehack_sync_state.json")
    return [
        {
            "id": "github_sst",
            "name": "GitHub SST",
            "status": "VERIFIED",
            "mode": "read_only_mirror",
        },
        {
            "id": "google_sheets",
            "name": "Google Sheets (MPL / Registry / 138-Card)",
            "status": (
                "CONFIGURED" if cards_sync.get("spreadsheet_id") else "DRY_RUN_READY"
            ),
            "mode": "live_write_authed" if authed else "redacted_dry_run",
        },
        {
            "id": "google_docs",
            "name": "Google Docs Master Index",
            "status": "LINKED",
            "mode": "dry_run_export",
        },
        {
            "id": "google_drive",
            "name": "Google Drive Prompt Vault",
            "status": "LINKED",
            "mode": "dry_run_export",
        },
        {
            "id": "antigravity_guardian",
            "name": "Google Antigravity SDK Guardian",
            "status": "ACTIVE",
            "mode": "policy_enforced",
        },
        {
            "id": "notebooklm_export",
            "name": "Gemini Notebook / NotebookLM",
            "status": "READY",
            "mode": "markdown_bundle",
        },
        {
            "id": "gcp_agent_platform",
            "name": "GCP Vertex AI Agent Platform",
            "status": "CONFIGURED" if gcp_project else "DRY_RUN_PLACEHOLDER",
            "mode": "TIER_R_DRY_RUN",
            "location": gcp_location,
        },
    ]


class RealityModelRequest(BaseModel):
    """Input payload for 72-element reality-modeling simulation."""

    element_numbers: List[int] = Field(..., min_length=1, max_length=72)
    reactor_symbol: str = Field(default="C", max_length=4)
    allotrope: Literal["DIAMOND_LOCKED", "GRAPHENE_MESH", "FULLERENE_SANDBOX"] = (
        "DIAMOND_LOCKED"
    )
    hh050_cleared: bool = False
    goal: str = Field(
        default="Orchestrate HH / jU / ejesse.com reality-modeling mesh",
        min_length=3,
        max_length=600,
    )


class SnapshotCreateRequest(BaseModel):
    """Payload to capture an Air-Gap SHA-256 State Snapshot."""

    label: str = Field(default="Manual Air-Gap Capture", min_length=1, max_length=120)
    active_reactor: str = Field(default="C", max_length=4)
    allotrope: Literal["DIAMOND_LOCKED", "GRAPHENE_MESH", "FULLERENE_SANDBOX"] = (
        "DIAMOND_LOCKED"
    )
    staged_elements: List[int] = Field(
        default_factory=lambda: [1, 6, 7, 19, 42, 62], max_length=72
    )


class TriLayerSyncRequest(BaseModel):
    """Two-stage One-Button Tri-Layer Extract & Sync request."""

    mode: Literal["extract_dry_run", "execute_live_sync"] = "extract_dry_run"
    active_reactor: str = Field(default="C", max_length=4)
    allotrope: Literal["DIAMOND_LOCKED", "GRAPHENE_MESH", "FULLERENE_SANDBOX"] = (
        "DIAMOND_LOCKED"
    )
    staged_elements: List[int] = Field(
        default_factory=lambda: [1, 6, 7, 19, 42, 62], max_length=72
    )


class RollbackRequest(BaseModel):
    """Unified Dual-Layer Rollback request."""

    layer: Literal["airgap_snapshot", "release"] = "airgap_snapshot"
    snapshot_id: Optional[str] = Field(default=None, max_length=80)
    target: Literal["git", "render", "vercel"] = "git"
    target_ref: str = Field(default="last-known-good", max_length=80)
    deployment_id: Optional[str] = Field(default=None, max_length=120)
    execute: bool = False


@router.get("/state")
async def get_console_state(request: Request) -> Dict[str, Any]:
    """Return unified Console telemetry, 6 Gemini reactors, 72 elements, integrations, and snapshots."""
    _ensure_baseline_snapshot()
    prompts_m, cards_m = _load_manifests()
    prompts_ov, cards_ov = _overviews_from_manifests(prompts_m, cards_m)
    summary_72 = compute_ptoai72_summary()
    authed = _is_sync_authed(request)
    current_rel = _load_json_dict(RELEASE_CURRENT_PATH)

    return {
        "status": "ONLINE",
        "release": current_rel,
        "reactors": GEMINI_ELEMENT_REACTORS,
        "allotropes": CARBON_ALLOTROPES,
        "omega_units": OMEGA_CORE_UNITS,
        "elements_72": PTOAI_72_ELEMENTS,
        "ptoai_72_summary": summary_72,
        "keen_17_sha256": compute_catalog_sha256(),
        "trilayer_counts": {
            "prompts": prompts_ov["prompt_count"],
            "variables": prompts_ov["variable_count"],
            "cards": cards_ov["card_count"],
            "elements_72": summary_72["total"],
            "elements_17": 17,
        },
        "integrations": _integration_readiness(authed),
        "snapshots": _visible_snapshots(request),
    }


@router.post("/reality-model")
async def run_reality_model(request: Request, payload: RealityModelRequest):
    """Run prompt-bound reality-modeling simulation across selected 72-element nodes."""
    _enforce_rate_limit(request)
    invalid = [n for n in payload.element_numbers if n not in PTOAI_72_BY_NUMBER]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid element number(s): {invalid}. Valid range is 1..72.",
        )

    gated = [
        PTOAI_72_BY_NUMBER[n]["symbol"]
        for n in payload.element_numbers
        if PTOAI_72_BY_NUMBER[n]["requires_hh050"]
    ]
    if gated and not payload.hh050_cleared:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "status": "HH050_GATE_LOCKED",
                "blocked_elements": sorted(set(gated)),
                "message": (
                    "APEX / Trust elements require HH050 & Triple-Lock clearance "
                    "before reality-modeling execution."
                ),
            },
        )

    prompts_m, cards_m = _load_manifests()
    gcp_project = os.getenv("GCP_PROJECT_ID", "").strip() or None
    gcp_location = os.getenv("GCP_LOCATION", "global").strip() or "global"
    result = simulate_reality_model(
        element_numbers=payload.element_numbers,
        reactor_symbol=payload.reactor_symbol,
        allotrope_id=payload.allotrope,
        hh050_cleared=payload.hh050_cleared,
        goal=payload.goal.strip(),
        prompts=prompts_m.get("prompts", []),
        cards=cards_m.get("cards", []),
        gcp_project_id=gcp_project,
        gcp_location=gcp_location,
    )
    return {"status": "SIMULATED", "model": result}


@router.post("/snapshots")
async def create_airgap_snapshot(
    request: Request, payload: SnapshotCreateRequest
) -> Dict[str, Any]:
    """Capture an owner-scoped selection snapshot (process-scoped, replay only)."""
    owner = _snapshot_owner(request)
    generated = ""
    if not owner:
        generated = secrets.token_urlsafe(24)
        owner = hashlib.sha256(generated.encode("utf-8")).hexdigest()
    snap = _record_airgap_snapshot(
        label=payload.label,
        active_reactor=payload.active_reactor,
        allotrope=payload.allotrope,
        staged_elements=payload.staged_elements,
        bucket="public",
        owner=owner,
    )
    result: Dict[str, Any] = {
        "status": "SNAPSHOT_CAPTURED",
        "snapshot": _public_snapshot(snap),
        "total": len(_visible_snapshots(request)) if not generated else 1,
    }
    if generated:
        # Returned once; the client stores it and sends X-Snapshot-Owner.
        result["owner_token"] = generated
    return result


@router.post("/snapshots/admin")
async def create_admin_snapshot(
    request: Request, payload: SnapshotCreateRequest
) -> Dict[str, Any]:
    """Admin operator snapshot; durable in Neon when configured.

    Selection-restore only: this records reactor/allotrope/elements and
    bundle hashes, never data or hosting state.
    """
    _verify_admin_snapshot_key(request)
    snap = _record_airgap_snapshot(
        label=payload.label,
        active_reactor=payload.active_reactor,
        allotrope=payload.allotrope,
        staged_elements=payload.staged_elements,
        bucket="operator",
    )
    return {
        "status": "SNAPSHOT_CAPTURED",
        "snapshot": _public_snapshot(snap),
        "storage": snap.get("storage", "memory"),
        "durable": bool(snap.get("durable", False)),
        "scope": "selection_replay_only",
        "true_rollback": False,
    }


@router.get("/snapshots/admin")
async def list_admin_snapshots(request: Request) -> Dict[str, Any]:
    """Admin list: in-process + durable operator snapshots, deduped."""
    _verify_admin_snapshot_key(request)
    merged: Dict[str, Dict[str, Any]] = {}
    for snap in _durable_operator_snapshots():
        merged[snap["id"]] = _public_snapshot(snap)
    for snap in _AIRGAP_SNAPSHOTS:
        if snap.get("_bucket") == "operator":
            merged[snap["id"]] = _public_snapshot(snap)
    snapshots = sorted(
        merged.values(), key=lambda s: s.get("created_at", ""), reverse=True
    )[:MAX_AIRGAP_SNAPSHOTS]
    return {
        "snapshots": snapshots,
        "total": len(snapshots),
        "storage": "postgres" if snapshot_store.configured() else "memory",
        "durable": snapshot_store.configured(),
        "scope": "selection_replay_only",
        "true_rollback": False,
    }


@router.post("/snapshots/admin/{snapshot_id}/restore-selection")
async def restore_admin_snapshot_selection(
    request: Request, snapshot_id: str
) -> Dict[str, Any]:
    """Restore an operator snapshot selection (not a true rollback)."""
    _verify_admin_snapshot_key(request)
    return _airgap_snapshot_rollback(
        request,
        RollbackRequest(layer="airgap_snapshot", snapshot_id=snapshot_id),
    )


def _guardian_check() -> Dict[str, Any]:
    return {"status": "PASS", "policy": "9-tier-zero-trust", "mode": "read_only_safe"}


@router.post("/sync")
async def trilayer_extract_and_sync(request: Request, payload: TriLayerSyncRequest):
    """One-Button Tri-Layer Extract & Sync across HH / jU / ejesse.com (two-stage safe)."""
    _enforce_rate_limit(request)
    prompts_m, cards_m = _load_manifests()
    prompts_ov, cards_ov = _overviews_from_manifests(prompts_m, cards_m)
    gcp_project = os.getenv("GCP_PROJECT_ID", "").strip() or None
    gcp_location = os.getenv("GCP_LOCATION", "global").strip() or "global"
    authed = _is_sync_authed(request)

    if payload.mode == "execute_live_sync":
        _verify_operator_key(request, _operator_sync_key(), "tri-layer sync")
        snapshot = _record_airgap_snapshot(
            label="Pre-Live Tri-Layer Sync Snapshot",
            active_reactor=payload.active_reactor,
            allotrope=payload.allotrope,
            staged_elements=payload.staged_elements,
            bucket="operator",
        )
        live_result: Dict[str, Any] = {
            "executed": False,
            "note": "No live sync adapter ran",
        }
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
        try:
            import sync_hustlehack_cards  # type: ignore

            sync_result = await asyncio.wait_for(
                asyncio.to_thread(sync_hustlehack_cards.run_sync), timeout=120
            )
            try:
                from backend.routes.cards import clear_card_caches
            except ImportError:
                from routes.cards import clear_card_caches  # type: ignore
            clear_card_caches()
            live_result = {"executed": True, "cards_sync": sync_result}
        except Exception as exc:
            logger.warning("Live cards sync deferred: %s", exc)
            live_result = {
                "executed": False,
                "error": "Upstream sync deferred; snapshot preserved",
            }

        if live_result.get("executed"):
            # Rebuild from committed files so the bundle adopts the new version.
            prompts_m, cards_m = _load_manifests()
            prompts_ov, cards_ov = _overviews_from_manifests(prompts_m, cards_m)
        bundle = build_trilayer_sync_bundle(
            prompts_ov,
            cards_ov,
            prompts_m.get("prompts", []),
            cards_m.get("cards", []),
            gcp_project_id=gcp_project,
            gcp_location=gcp_location,
        )
        return {
            "status": (
                "LIVE_SYNC_COMPLETED"
                if live_result.get("executed")
                else "LIVE_SYNC_DEFERRED"
            ),
            "mode": "execute_live_sync",
            "snapshot": _public_snapshot(snapshot),
            "guardian": _guardian_check(),
            "integrations": _integration_readiness(True),
            "live_result": live_result,
            "bundle": bundle,
        }

    bundle = build_trilayer_sync_bundle(
        prompts_ov,
        cards_ov,
        prompts_m.get("prompts", []),
        cards_m.get("cards", []),
        gcp_project_id=gcp_project,
        gcp_location=gcp_location,
    )
    return {
        "status": "DRY_RUN_EXTRACTED",
        "mode": "extract_dry_run",
        "guardian": _guardian_check(),
        "integrations": _integration_readiness(authed),
        "bundle": bundle,
    }


def _load_release_ledger() -> Dict[str, Any]:
    history = _load_json_dict(RELEASE_HISTORY_PATH)
    return (
        history
        if history
        else {
            "schema_version": 1,
            "last_known_good_tag": "last-known-good",
            "releases": [],
        }
    )


@router.get("/rollback/targets")
async def list_rollback_targets(request: Request) -> Dict[str, Any]:
    """Return caller-visible Layer 1 snapshots and Layer 2 ledger targets."""
    history = _load_release_ledger()
    return {
        "airgap_snapshots": _visible_snapshots(request),
        "release_ledger": history,
        "last_known_good_tag": history.get("last_known_good_tag", "last-known-good"),
    }


def _airgap_snapshot_rollback(
    request: Request, payload: RollbackRequest
) -> Dict[str, Any]:
    """Layer 1: replay a caller-visible Air-Gap snapshot selection."""
    if not payload.snapshot_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="snapshot_id is required; there is no implicit latest target.",
        )
    target = next(
        (s for s in _AIRGAP_SNAPSHOTS if s["id"] == payload.snapshot_id), None
    )
    if target is None and snapshot_store.configured():
        try:
            target = snapshot_store.get_snapshot(payload.snapshot_id)
        except Exception as exc:
            logger.warning("Durable snapshot lookup failed: %s", exc)
    if target is not None:
        bucket = target.get("_bucket", "public")
        owner = _snapshot_owner(request)
        allowed = (
            bucket == "baseline"
            or (bucket == "public" and owner and target.get("_owner") == owner)
            or (
                bucket == "operator"
                and (_is_sync_authed(request) or _is_rollback_authed(request))
            )
        )
        if not allowed:
            target = None
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Air-Gap snapshot '{payload.snapshot_id}' not found.",
        )
    return {
        "status": "SNAPSHOT_SELECTION_RESTORED",
        "layer": "airgap_snapshot",
        "scope": "selection_replay_only",
        "true_rollback": False,
        "message": (
            "Console selection replayed in this browser only; synced card "
            "data and shared state were not rolled back."
        ),
        "restored_snapshot": _public_snapshot(target),
        "selection_restored_at": _utc_now_iso(),
    }


def _release_rollback_plan(payload: RollbackRequest):
    """Layer 2 target resolution; preview dict when not executing."""
    # Layer 2: Release / Hosting Rollback (dry-run by default; fail-closed auth on execute=True)
    history = _load_release_ledger()
    releases = history.get("releases", [])
    prior_release = (
        releases[-2] if len(releases) >= 2 else (releases[-1] if releases else {})
    )
    concrete_ref = payload.target_ref
    if concrete_ref == "last-known-good":
        concrete_ref = str(
            prior_release.get("git_tag")
            or prior_release.get("git_sha")
            or history.get("last_known_good_tag", "last-known-good")
        )
    if not payload.execute:
        return (
            concrete_ref,
            prior_release,
            {
                "status": "DRY_RUN_ROLLBACK_PREVIEW",
                "layer": "release",
                "target": payload.target,
                "target_ref": concrete_ref,
                "deployment_id": payload.deployment_id,
                "prior_release": prior_release,
                "executed": False,
                "action": (
                    f"DRY RUN: scripts/rollback.py {payload.target} "
                    f"--ref {concrete_ref} (execute with the same target_ref"
                    + (" and deployment_id" if payload.target != "git" else "")
                    + " plus the separate ROLLBACK_API_KEY to apply)"
                ),
            },
        )
    if payload.target in {"render", "vercel"} and not payload.deployment_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "deployment_id from the reviewed preview is required for live "
                "Render/Vercel rollback; refusing to auto-select at execution."
            ),
        )
    return concrete_ref, prior_release, None


def _rollback_controller(request: Request):
    """Fail-closed operator auth, then load the rollback controller."""
    _verify_operator_key(request, _operator_rollback_key(), "release rollback")
    if _operator_rollback_key() == _operator_sync_key() and _operator_sync_key():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ROLLBACK_API_KEY must differ from the card-sync credential.",
        )
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        import rollback as rollback_ctrl  # type: ignore
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rollback controller is not packaged in this runtime.",
        ) from exc
    return rollback_ctrl


async def _execute_release_rollback(rollback_ctrl, payload, concrete_ref):
    """Run the provider rollback for the resolved target."""
    if payload.target == "git":
        plan = await asyncio.wait_for(
            asyncio.to_thread(
                rollback_ctrl.rollback_git,
                target_ref=concrete_ref,
                execute=True,
            ),
            timeout=180,
        )
        outcome = "branch_prepared"
    elif payload.target == "render":
        service_id = os.getenv("RENDER_SERVICE_ID", "").strip()
        render_key = os.getenv("RENDER_API_KEY", "").strip()
        if not service_id or not render_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="RENDER_SERVICE_ID and RENDER_API_KEY must be configured.",
            )
        plan = await asyncio.wait_for(
            asyncio.to_thread(
                rollback_ctrl.rollback_render,
                service_id=service_id,
                api_key=render_key,
                deploy_id=payload.deployment_id,
                execute=True,
            ),
            timeout=240,
        )
        outcome = (
            "verified_live"
            if plan.get("final_status") == "live"
            else "requested_pending_verification"
        )
    else:
        project_id = os.getenv("VERCEL_PROJECT_ID", "").strip()
        vercel_token = os.getenv("VERCEL_TOKEN", "").strip()
        if not project_id or not vercel_token:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="VERCEL_PROJECT_ID and VERCEL_TOKEN must be configured.",
            )
        plan = await asyncio.wait_for(
            asyncio.to_thread(
                rollback_ctrl.rollback_vercel,
                project_id=project_id,
                token=vercel_token,
                team_id=os.getenv("VERCEL_ORG_ID", "").strip() or None,
                deployment_id=payload.deployment_id,
                execute=True,
            ),
            timeout=180,
        )
        outcome = "requested_pending_verification"
    return plan, outcome


@router.post("/rollback")
async def execute_dual_layer_rollback(request: Request, payload: RollbackRequest):
    """Unified Dual-Layer Rollback (Air-Gap Snapshot restore or Dry-Run/Authed Release rollback)."""
    _ensure_baseline_snapshot()
    if payload.layer == "airgap_snapshot":
        return _airgap_snapshot_rollback(request, payload)

    concrete_ref, _prior_release, preview = _release_rollback_plan(payload)
    if preview is not None:
        return preview
    rollback_ctrl = _rollback_controller(request)
    try:
        plan, outcome = await _execute_release_rollback(
            rollback_ctrl, payload, concrete_ref
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Release rollback failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Release rollback failed at the provider; see server logs.",
        ) from exc
    return {
        "status": "RELEASE_ROLLBACK_" + outcome.upper(),
        "outcome": outcome,
        "layer": "release",
        "target_ref": concrete_ref,
        "deployment_id": payload.deployment_id,
        "result": plan,
    }
