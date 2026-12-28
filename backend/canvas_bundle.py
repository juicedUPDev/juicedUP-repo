"""Canvas render bundle manifest v1: pure dict, no rendering/posting.

Canvas build step 4 of docs/CANVAS_ENGINE.md (manifest built ahead of
the renderer). Assembles one deterministic, hashable record from the
three pieces that already exist -- the validated scene spec, the
caption track derived from its copy timing, and the safety-gate
verdict -- so a future renderer and review surface have a single
append-only record to work from, modeled on the lead store.

Honesty rules, same as every canvas step so far: nothing is rendered,
``render.status`` is always ``"not_rendered"`` with no frames or
video, ``publishable`` is always False, human approval is always
required, and ``outbound_sent`` stays False. A held or invalid scene
still produces a manifest -- the hold is recorded, not hidden -- with
captions omitted when the scene cannot produce them.
"""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any, Dict, List, Mapping, Optional

from backend.canvas_captions import caption_track
from backend.canvas_gate import evaluate_gate
from backend.canvas_scene import validate_scene

BUNDLE_VERSION = 1

# Board asset variants live on /genai-stack-architect (PR #148 WebP
# srcset with JPG fallback). The manifest references them by path; it
# never copies or renders asset bytes.
_ASSET_VARIANTS = (
    ("jpg", "{board}.jpg"),
    ("webp_2048", "{board}.webp"),
    ("webp_1024", "{board}-1024.webp"),
    ("webp_640", "{board}-640.webp"),
)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def bundle_hash(bundle: Mapping[str, Any]) -> str:
    """SHA-256 of the manifest content.

    ``bundle_hash`` itself and ``created_at`` are excluded: the hash
    identifies what would be rendered and how the gate judged it, so
    re-recording the same bundle at a later time keeps the same hash
    while any change to scene, captions, assets, or verdict changes
    it.
    """
    content = {
        key: value
        for key, value in bundle.items()
        if key not in ("bundle_hash", "created_at")
    }
    return _sha256_text(_canonical(content))


def verify_bundle_hash(bundle: Mapping[str, Any]) -> bool:
    """True when the stored ``bundle_hash`` matches the content."""
    stored = bundle.get("bundle_hash")
    return isinstance(stored, str) and stored == bundle_hash(bundle)


def _asset_manifest(board: str) -> List[Dict[str, str]]:
    return [
        {
            "asset_id": board,
            "variant": variant,
            "path": f"/static/genai/{template.format(board=board)}",
        }
        for variant, template in _ASSET_VARIANTS
    ]


def build_render_bundle(
    spec: Any,
    claim_sources: Optional[Mapping[str, str]] = None,
    created_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Assemble the render bundle manifest for one scene spec.

    ``claim_sources`` is passed through to the safety gate unchanged.
    ``created_at`` is a caller-supplied ISO timestamp recorded on the
    manifest but excluded from ``bundle_hash``; the module never reads
    a clock, so identical inputs always produce identical manifests.

    Invalid scenes are not an exception here: the manifest records
    ``status: "held"`` with the validator errors, no scene, no
    captions, and the gate's held verdict.
    """
    verdict = validate_scene(spec)
    gate = evaluate_gate(spec, claim_sources)

    if verdict["valid"]:
        scene = copy.deepcopy(verdict["scene"])
        track = caption_track(spec)
        captions: Optional[Dict[str, Any]] = {
            "cue_count": track["cue_count"],
            "cues": track["cues"],
            "webvtt": track["webvtt"],
            "webvtt_sha256": _sha256_text(track["webvtt"]),
            "srt": track["srt"],
            "srt_sha256": _sha256_text(track["srt"]),
        }
        assets = _asset_manifest(scene["board"])
        scene_id: Optional[str] = scene["scene_id"]
    else:
        scene = None
        captions = None
        assets = []
        scene_id = None
        if isinstance(spec, dict) and isinstance(spec.get("scene_id"), str):
            scene_id = spec["scene_id"]

    bundle: Dict[str, Any] = {
        "bundle_version": BUNDLE_VERSION,
        "scene_id": scene_id,
        "spec_hash": verdict["spec_hash"],
        "scene": scene,
        "scene_errors": verdict["errors"],
        "assets": assets,
        "captions": captions,
        "gate": gate,
        "status": gate["status"],
        "render": {
            "status": "not_rendered",
            "renderer": None,
            "frames": None,
            "video": None,
        },
        "publishable": False,
        "human_approval_required": True,
        "approved_to_publish": False,
        "outbound_sent": False,
        "created_at": created_at,
    }
    bundle["bundle_hash"] = bundle_hash(bundle)
    return bundle


def bundle_manifest_json(bundle: Mapping[str, Any]) -> str:
    """Canonical JSON string for storing or hashing the manifest."""
    return _canonical(bundle)
