"""Canvas scene-spec validator v1: pure, no rendering, no publishing.

Build step 1 of docs/CANVAS_ENGINE.md. Validates a declarative scene
spec (board, copy, timing, safe zones, claims, rights) and returns a
structured verdict. It never renders, posts, or flips
``rights.license_checked`` -- that stays a human-only decision, exactly
as the spec requires. A valid scene is a lead, not a post.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List

# Known board assets (PTOAI gallery boards live on /genai-stack-architect).
# Unknown boards are rejected, never substituted silently.
KNOWN_BOARDS = (
    "ptoai-framework",
    "ptoai-registry-commit",
    "ptoai-constellation",
    "ptoai-matrix",
)

ALLOWED_ASPECTS = ("9:16", "1:1", "16:9")
MAX_DURATION_S = 180
MAX_COPY_SEGMENTS = 40
MAX_COPY_CHARS = 280

_SCENE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")
_TOP_LEVEL_FIELDS = {
    "scene_id",
    "board",
    "aspect",
    "duration_s",
    "copy",
    "safe_zones",
    "claims",
    "rights",
}


def _error(errors: List[Dict[str, str]], field: str, code: str, message: str) -> None:
    errors.append({"field": field, "code": code, "message": message})


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def spec_hash(spec: Dict[str, Any]) -> str:
    """Stable SHA-256 of the canonical JSON form of a scene spec."""
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_scene(spec: Any) -> Dict[str, Any]:
    """Validate one scene spec.

    Returns ``{"valid": bool, "errors": [...], "scene": dict|None,
    "spec_hash": str|None, "publishable": False}``. ``publishable`` is
    always False in v1: there is no renderer, gate, or publish adapter,
    and approval never equals posting.
    """
    errors: List[Dict[str, str]] = []
    if not isinstance(spec, dict):
        _error(errors, "scene", "not_an_object", "scene spec must be a JSON object")
        return _verdict(errors, None)

    for field in sorted(set(spec) - _TOP_LEVEL_FIELDS):
        _error(errors, field, "unknown_field", f"unknown top-level field: {field}")
    for field in sorted(_TOP_LEVEL_FIELDS - set(spec)):
        _error(errors, field, "missing_field", f"missing required field: {field}")

    scene_id = spec.get("scene_id")
    if not isinstance(scene_id, str) or not _SCENE_ID_RE.match(scene_id):
        _error(
            errors,
            "scene_id",
            "invalid_scene_id",
            "scene_id must be a lowercase slug (3-64 chars)",
        )

    board = spec.get("board")
    if board not in KNOWN_BOARDS:
        _error(
            errors,
            "board",
            "unknown_board",
            f"board must be a known asset, one of {', '.join(KNOWN_BOARDS)}",
        )

    if spec.get("aspect") not in ALLOWED_ASPECTS:
        _error(
            errors,
            "aspect",
            "invalid_aspect",
            f"aspect must be one of {', '.join(ALLOWED_ASPECTS)}",
        )

    duration = spec.get("duration_s")
    if not _is_number(duration) or not 0 < float(duration) <= MAX_DURATION_S:
        _error(
            errors,
            "duration_s",
            "invalid_duration",
            f"duration_s must be a number in (0, {MAX_DURATION_S}]",
        )
        duration = None

    copy_segments = _validate_copy(spec.get("copy"), duration, errors)
    _validate_safe_zones(spec.get("safe_zones"), errors)
    claims = _validate_claims(spec.get("claims"), copy_segments, errors)
    _validate_rights(spec.get("rights"), errors)

    if errors:
        return _verdict(errors, None)
    scene = dict(spec)
    scene["claims"] = claims
    return _verdict(errors, scene)


def _verdict(errors: List[Dict[str, str]], scene: Any) -> Dict[str, Any]:
    return {
        "valid": not errors,
        "errors": errors,
        "scene": scene,
        "spec_hash": spec_hash(scene) if scene is not None else None,
        "publishable": False,
    }


def _validate_copy(
    copy: Any, duration: Any, errors: List[Dict[str, str]]
) -> List[Dict[str, Any]]:
    if not isinstance(copy, list) or not copy:
        _error(errors, "copy", "invalid_copy", "copy must be a non-empty list")
        return []
    if len(copy) > MAX_COPY_SEGMENTS:
        _error(
            errors,
            "copy",
            "too_many_segments",
            f"copy is capped at {MAX_COPY_SEGMENTS} segments",
        )
    segments: List[Dict[str, Any]] = []
    previous_end = 0.0
    for index, segment in enumerate(copy):
        field = f"copy[{index}]"
        if not isinstance(segment, dict) or set(segment) != {
            "t_start_s",
            "t_end_s",
            "text",
        }:
            _error(
                errors,
                field,
                "invalid_segment",
                "segment must have exactly t_start_s, t_end_s, text",
            )
            continue
        start, end, text = segment["t_start_s"], segment["t_end_s"], segment["text"]
        if not _is_number(start) or not _is_number(end) or not 0 <= start < end:
            _error(errors, field, "invalid_timing", "need 0 <= t_start_s < t_end_s")
            continue
        if duration is not None and end > float(duration):
            _error(errors, field, "past_duration", "segment ends after duration_s")
        if start < previous_end:
            _error(errors, field, "overlap", "segments must be ordered, no overlap")
        previous_end = max(previous_end, float(end))
        if not isinstance(text, str) or not text.strip():
            _error(errors, field, "empty_text", "text must be non-empty")
        elif len(text) > MAX_COPY_CHARS:
            _error(
                errors,
                field,
                "text_too_long",
                f"text is capped at {MAX_COPY_CHARS} chars",
            )
        segments.append(segment)
    return segments


def _validate_safe_zones(zones: Any, errors: List[Dict[str, str]]) -> None:
    if not isinstance(zones, dict) or set(zones) != {
        "top_pct",
        "bottom_pct",
        "side_pct",
    }:
        _error(
            errors,
            "safe_zones",
            "invalid_safe_zones",
            "safe_zones must have exactly top_pct, bottom_pct, side_pct",
        )
        return
    for name, value in zones.items():
        if not _is_number(value) or not 0 <= float(value) <= 45:
            _error(
                errors,
                f"safe_zones.{name}",
                "invalid_pct",
                f"{name} must be a number in [0, 45]",
            )
    values = [zones[name] for name in ("top_pct", "bottom_pct", "side_pct")]
    if all(_is_number(value) for value in values):
        if zones["top_pct"] + zones["bottom_pct"] >= 100:
            _error(
                errors,
                "safe_zones",
                "zones_consume_frame",
                "top_pct + bottom_pct must leave visible frame (< 100)",
            )
        if 2 * zones["side_pct"] >= 100:
            _error(
                errors,
                "safe_zones",
                "zones_consume_frame",
                "side_pct must leave visible frame (2x side < 100)",
            )


def _validate_claims(
    claims: Any,
    copy_segments: List[Dict[str, Any]],
    errors: List[Dict[str, str]],
) -> List[str]:
    if not isinstance(claims, list) or not all(
        isinstance(claim, str) and claim.strip() for claim in claims
    ):
        _error(
            errors,
            "claims",
            "invalid_claims",
            "claims must be a list of non-empty strings",
        )
        return []
    # Every quantitative statement in copy must appear in claims so the
    # gate can check it against a source. Unlisted numbers fail here.
    claims_text = " ".join(claims)
    for segment in copy_segments:
        text = segment.get("text")
        if not isinstance(text, str):
            continue
        for number in _NUMBER_RE.findall(text):
            if number not in claims_text:
                _error(
                    errors,
                    "claims",
                    "unlisted_number",
                    f"number {number!r} in copy is not covered by claims",
                )
    return list(claims)


def _validate_rights(rights: Any, errors: List[Dict[str, str]]) -> None:
    if not isinstance(rights, dict) or set(rights) != {"assets", "license_checked"}:
        _error(
            errors,
            "rights",
            "invalid_rights",
            "rights must have exactly assets and license_checked",
        )
        return
    assets = rights["assets"]
    if not isinstance(assets, list) or not assets:
        _error(errors, "rights.assets", "invalid_assets", "assets must be non-empty")
    else:
        for asset in assets:
            if asset not in KNOWN_BOARDS:
                _error(
                    errors,
                    "rights.assets",
                    "unknown_asset",
                    f"unknown asset in rights: {asset!r}",
                )
    if not isinstance(rights["license_checked"], bool):
        _error(
            errors,
            "rights.license_checked",
            "invalid_license_checked",
            "license_checked must be a boolean (human-set only)",
        )
