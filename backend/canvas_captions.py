"""Canvas caption-track generator v1: pure strings, no rendering/publishing.

Build step 2 of docs/CANVAS_ENGINE.md. Derives WebVTT and SRT caption
tracks directly from a validated scene spec's copy timing (never
transcribed after the fact). Invalid scenes are rejected via the
scene validator; output is strings only and ``publishable`` stays
False -- there is still no renderer, gate, or publish adapter.
"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List

from backend.canvas_scene import validate_scene

MAX_CUE_CHARS = 84


def _timestamp(seconds: float, separator: str) -> str:
    total_ms = int(round(float(seconds) * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"


def _cue_text(text: str) -> str:
    # Collapse whitespace/newlines so one segment is one cue; escape
    # markup so copy can never inject VTT/HTML tags.
    collapsed = re.sub(r"\s+", " ", text).strip()
    return html.escape(collapsed, quote=False)


def caption_cues(spec: Any) -> List[Dict[str, Any]]:
    """Return normalized cues for a scene spec, or raise ValueError."""
    verdict = validate_scene(spec)
    if not verdict["valid"]:
        codes = ", ".join(error["code"] for error in verdict["errors"])
        raise ValueError(f"invalid scene spec: {codes}")
    cues = []
    for index, segment in enumerate(verdict["scene"]["copy"], start=1):
        text = _cue_text(segment["text"])
        cues.append(
            {
                "index": index,
                "t_start_s": float(segment["t_start_s"]),
                "t_end_s": float(segment["t_end_s"]),
                "text": text,
                "overlong": len(text) > MAX_CUE_CHARS,
            }
        )
    return cues


def to_webvtt(spec: Any) -> str:
    """WebVTT caption track string for a validated scene spec."""
    lines = ["WEBVTT", ""]
    for cue in caption_cues(spec):
        lines.append(str(cue["index"]))
        lines.append(
            f"{_timestamp(cue['t_start_s'], '.')} --> "
            f"{_timestamp(cue['t_end_s'], '.')}"
        )
        lines.append(cue["text"])
        lines.append("")
    return "\n".join(lines)


def to_srt(spec: Any) -> str:
    """SRT caption track string for a validated scene spec."""
    lines: List[str] = []
    for cue in caption_cues(spec):
        lines.append(str(cue["index"]))
        lines.append(
            f"{_timestamp(cue['t_start_s'], ',')} --> "
            f"{_timestamp(cue['t_end_s'], ',')}"
        )
        lines.append(cue["text"])
        lines.append("")
    return "\n".join(lines)


def caption_track(spec: Any) -> Dict[str, Any]:
    """Both formats plus metadata; publishable always False in v1."""
    cues = caption_cues(spec)
    return {
        "scene_id": spec["scene_id"],
        "cue_count": len(cues),
        "cues": cues,
        "webvtt": to_webvtt(spec),
        "srt": to_srt(spec),
        "publishable": False,
    }
