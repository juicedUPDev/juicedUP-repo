"""Canvas SVG frame renderer v1: deterministic preview, no publishing.

Build step 3 (partial) of docs/CANVAS_ENGINE.md. Turns a validated
scene spec into one deterministic SVG frame per copy segment --
vertical-first canvas, safe-zone guides, caption text inside the
safe area, progress bar -- so a human can review exactly what a
future video renderer would show. Pure strings: no files, no
network, no external calls, no asset bytes (the board is labeled,
not embedded).

Honesty rules: the safety gate still runs and its verdict rides
along; held scenes render watermarked previews for review only.
``publishable`` is always False, human approval is always required,
and ``outbound_sent`` stays False. This is a preview renderer, not
a video renderer and not a publish adapter.
"""

from __future__ import annotations

import hashlib
import textwrap
from typing import Any, Dict, List, Mapping, Optional
from xml.sax.saxutils import escape

from backend.canvas_gate import evaluate_gate
from backend.canvas_scene import validate_scene

RENDERER_ID = "svg-preview-v1"

# Frame size per aspect. 9:16 is the short-form default.
ASPECT_SIZES = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}

# Fixed palette per known board: deterministic, no asset lookup.
_BOARD_COLORS = {
    "ptoai-framework": "#1d4ed8",
    "ptoai-registry-commit": "#047857",
    "ptoai-constellation": "#7c3aed",
    "ptoai-matrix": "#b45309",
}
_BG = "#0b1220"
_FG = "#f8fafc"
_MUTED = "#94a3b8"
_HELD = "#dc2626"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _wrap(text: str, width_chars: int) -> List[str]:
    lines = textwrap.wrap(text.strip(), width=max(8, width_chars))
    return lines or [""]


def _frame_svg(scene: Dict[str, Any], segment: Dict[str, Any], index: int) -> str:
    width, height = ASPECT_SIZES[scene["aspect"]]
    zones = scene["safe_zones"]
    safe_x = round(width * float(zones["side_pct"]) / 100)
    safe_y = round(height * float(zones["top_pct"]) / 100)
    safe_w = width - 2 * safe_x
    safe_h = height - safe_y - round(height * float(zones["bottom_pct"]) / 100)
    accent = _BOARD_COLORS.get(scene["board"], "#334155")
    duration = float(scene["duration_s"])
    progress = min(1.0, float(segment["t_end_s"]) / duration) if duration else 0.0

    # Shrink the font until the wrapped caption fits the safe area
    # vertically too (16:9 has far less height than 9:16).
    font = max(36, round(width * 0.055))
    while True:
        chars = max(12, int(safe_w / (font * 0.52)))
        lines = _wrap(str(segment["text"]), chars)
        line_h = round(font * 1.25)
        # Reserve room for the board label above the caption.
        if line_h * len(lines) <= safe_h - round(font * 1.4) or font <= 18:
            break
        font = max(18, round(font * 0.85))
    caption_y = safe_y + safe_h - line_h * len(lines)
    tspans = "".join(
        f'<tspan x="{width // 2}" dy="{0 if i == 0 else line_h}">'
        f"{escape(line)}</tspan>"
        for i, line in enumerate(lines)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="{_BG}"/>'
        f'<rect x="0" y="0" width="{width}" height="{round(height * 0.02)}" '
        f'fill="{accent}"/>'
        f'<rect x="{safe_x}" y="{safe_y}" width="{safe_w}" height="{safe_h}" '
        f'fill="none" stroke="{_MUTED}" stroke-width="3" '
        f'stroke-dasharray="18 14"/>'
        f'<text x="{width // 2}" y="{safe_y + round(font * 1.4)}" '
        f'font-family="sans-serif" font-size="{round(font * 0.6)}" '
        f'fill="{_MUTED}" text-anchor="middle">'
        f"{escape(scene['board'])}</text>"
        f'<text x="{width // 2}" y="{caption_y}" font-family="sans-serif" '
        f'font-size="{font}" font-weight="bold" fill="{_FG}" '
        f'text-anchor="middle">{tspans}</text>'
        f'<rect x="0" y="{height - 14}" width="{round(width * progress)}" '
        f'height="14" fill="{accent}"/>'
        f'<text x="{safe_x}" y="{height - 36}" font-family="sans-serif" '
        f'font-size="{round(font * 0.45)}" fill="{_MUTED}">'
        f"frame {index + 1} · {float(segment['t_start_s']):g}–"
        f"{float(segment['t_end_s']):g}s</text>"
        "</svg>"
    )


def _xml_illegal_errors(spec: Any) -> List[str]:
    """Structured errors for strings XML 1.0 cannot represent."""
    errors: List[str] = []

    def walk(value: Any, where: str) -> None:
        if isinstance(value, str):
            for ch in value:
                code = ord(ch)
                if (
                    code in (0x9, 0xA, 0xD)
                    or 0x20 <= code <= 0xD7FF
                    or (0xE000 <= code <= 0xFFFD)
                    or 0x10000 <= code <= 0x10FFFF
                ):
                    continue
                errors.append(f"{where} contains XML-illegal character U+{code:04X}")
                return
        elif isinstance(value, dict):
            for key, item in value.items():
                walk(item, f"{where}.{key}")
        elif isinstance(value, (list, tuple)):
            for i, item in enumerate(value):
                walk(item, f"{where}[{i}]")

    walk(spec, "scene")
    return errors


def render_preview(
    spec: Any,
    claim_sources: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Render deterministic SVG preview frames for one scene spec.

    Invalid scenes produce no frames and record the validator
    errors. Valid scenes render one frame per copy segment; the
    gate verdict is included either way and a held verdict adds a
    watermark. Nothing is stored or published.
    """
    verdict = validate_scene(spec)
    xml_errors = _xml_illegal_errors(spec)
    if xml_errors:
        verdict = {
            **verdict,
            "valid": False,
            "errors": list(verdict["errors"]) + xml_errors,
        }
    gate = evaluate_gate(spec, claim_sources)
    frames: List[Dict[str, Any]] = []
    if verdict["valid"]:
        scene = verdict["scene"]
        width, height = ASPECT_SIZES[scene["aspect"]]
        held = gate["status"] != "ready_for_human_review"
        for index, segment in enumerate(scene["copy"]):
            svg = _frame_svg(scene, segment, index)
            if held:
                watermark = (
                    f'<text x="{width // 2}" y="{height // 2}" '
                    f'font-family="sans-serif" font-size="72" '
                    f'font-weight="bold" fill="{_HELD}" '
                    f'text-anchor="middle">HELD — NOT PUBLISHABLE</text>'
                )
                svg = svg.replace("</svg>", watermark + "</svg>")
            frames.append(
                {
                    "index": index,
                    "t_start_s": segment["t_start_s"],
                    "t_end_s": segment["t_end_s"],
                    "width": width,
                    "height": height,
                    "svg": svg,
                    "svg_sha256": _sha256_text(svg),
                }
            )
    return {
        "renderer": RENDERER_ID,
        "status": "preview_rendered" if frames else "held",
        "scene_id": (spec.get("scene_id") if isinstance(spec, dict) else None),
        "spec_hash": verdict["spec_hash"],
        "scene_errors": verdict["errors"],
        "gate": gate,
        "frame_count": len(frames),
        "frames": frames,
        "video": None,
        "publishable": False,
        "human_approval_required": True,
        "approved_to_publish": False,
        "outbound_sent": False,
    }
