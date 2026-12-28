"""Tests for backend.canvas_bundle (pure manifest, never rendered)."""

import copy
import hashlib
import json

from backend.canvas_bundle import (
    build_render_bundle,
    bundle_hash,
    bundle_manifest_json,
    verify_bundle_hash,
)

SOURCES = {"gallery 91% lighter on phone": "PR #148, prod 9078419"}


def _scene():
    return {
        "scene_id": "drop-canvas-engines",
        "board": "ptoai-framework",
        "aspect": "9:16",
        "duration_s": 30,
        "copy": [
            {"t_start_s": 0, "t_end_s": 4.5, "text": "Spec in, frames out."},
            {"t_start_s": 4.5, "t_end_s": 9, "text": "Gallery 91% lighter."},
        ],
        "safe_zones": {"top_pct": 12, "bottom_pct": 18, "side_pct": 6},
        "claims": ["gallery 91% lighter on phone"],
        "rights": {"assets": ["ptoai-framework"], "license_checked": True},
    }


def test_clean_bundle_ready_for_review_not_rendered_not_publishable():
    bundle = build_render_bundle(_scene(), SOURCES)
    assert bundle["bundle_version"] == 1
    assert bundle["scene_id"] == "drop-canvas-engines"
    assert bundle["status"] == "ready_for_human_review"
    assert bundle["scene_errors"] == []
    assert bundle["spec_hash"] == bundle["gate"]["spec_hash"]
    assert bundle["render"] == {
        "status": "not_rendered",
        "renderer": None,
        "frames": None,
        "video": None,
    }
    assert bundle["publishable"] is False
    assert bundle["human_approval_required"] is True
    assert bundle["approved_to_publish"] is False
    assert bundle["outbound_sent"] is False
    assert verify_bundle_hash(bundle) is True


def test_captions_and_asset_manifest_included_with_hashes():
    bundle = build_render_bundle(_scene(), SOURCES)
    captions = bundle["captions"]
    assert captions["cue_count"] == 2
    assert captions["webvtt"].startswith("WEBVTT")
    assert (
        captions["webvtt_sha256"]
        == hashlib.sha256(captions["webvtt"].encode("utf-8")).hexdigest()
    )
    assert (
        captions["srt_sha256"]
        == hashlib.sha256(captions["srt"].encode("utf-8")).hexdigest()
    )
    paths = [asset["path"] for asset in bundle["assets"]]
    assert paths == [
        "/static/genai/ptoai-framework.jpg",
        "/static/genai/ptoai-framework.webp",
        "/static/genai/ptoai-framework-1024.webp",
        "/static/genai/ptoai-framework-640.webp",
    ]
    assert all(asset["asset_id"] == "ptoai-framework" for asset in bundle["assets"])


def test_held_gate_recorded_not_hidden():
    bundle = build_render_bundle(_scene(), {})
    assert bundle["status"] == "held"
    assert bundle["gate"]["checks"]["claims"] is False
    assert bundle["captions"] is not None
    assert bundle["publishable"] is False
    assert verify_bundle_hash(bundle) is True


def test_invalid_scene_manifest_without_captions_or_assets():
    scene = _scene()
    scene["board"] = "unknown-board"
    bundle = build_render_bundle(scene, SOURCES)
    assert bundle["status"] == "held"
    assert bundle["scene"] is None
    assert bundle["captions"] is None
    assert bundle["assets"] == []
    assert bundle["spec_hash"] is None
    assert bundle["scene_id"] == "drop-canvas-engines"
    assert any(error["code"] == "unknown_board" for error in bundle["scene_errors"])
    assert verify_bundle_hash(bundle) is True


def test_hash_deterministic_and_created_at_excluded():
    first = build_render_bundle(
        _scene(), SOURCES, created_at="2026-12-28T09:00:00-05:00"
    )
    second = build_render_bundle(
        _scene(), SOURCES, created_at="2026-12-29T09:00:00-05:00"
    )
    assert first["bundle_hash"] == second["bundle_hash"]
    assert first["created_at"] != second["created_at"]
    assert bundle_hash(first) == first["bundle_hash"]


def test_tampered_bundle_fails_hash_verification():
    bundle = build_render_bundle(_scene(), SOURCES)
    tampered = copy.deepcopy(bundle)
    tampered["gate"]["status"] = "ready_for_human_review"
    tampered["status"] = "approved"
    assert verify_bundle_hash(tampered) is False
    missing = dict(bundle)
    del missing["bundle_hash"]
    assert verify_bundle_hash(missing) is False


def test_gate_verdict_change_changes_bundle_hash():
    ready = build_render_bundle(_scene(), SOURCES)
    held = build_render_bundle(_scene(), {})
    assert ready["spec_hash"] == held["spec_hash"]
    assert ready["bundle_hash"] != held["bundle_hash"]


def test_manifest_json_is_canonical_and_round_trips():
    bundle = build_render_bundle(_scene(), SOURCES)
    text = bundle_manifest_json(bundle)
    assert json.loads(text) == bundle
    assert text == json.dumps(bundle, sort_keys=True, separators=(",", ":"))
