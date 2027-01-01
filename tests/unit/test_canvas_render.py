"""Canvas SVG preview renderer: deterministic, gated, never publishable."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.canvas_render import render_preview  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}
SOURCES = {"gallery 91% lighter on phone": "PR #148, prod 9078419"}


@pytest.fixture(autouse=True)
def _admin_key(monkeypatch):
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


def _scene(**overrides):
    scene = {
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
    scene.update(overrides)
    return scene


def test_render_vertical_frames_deterministic():
    first = render_preview(_scene(), SOURCES)
    second = render_preview(_scene(), SOURCES)
    assert first == second
    assert first["status"] == "preview_rendered"
    assert first["frame_count"] == 2
    frame = first["frames"][0]
    assert (frame["width"], frame["height"]) == (1080, 1920)
    assert frame["svg"].startswith("<svg")
    assert "Spec in, frames out." in frame["svg"]
    assert "stroke-dasharray" in frame["svg"]  # safe-zone guide
    assert frame["svg_sha256"]
    assert first["publishable"] is False
    assert first["outbound_sent"] is False
    assert first["video"] is None


def test_render_escapes_copy_markup():
    scene = _scene(
        copy=[{"t_start_s": 0, "t_end_s": 3, "text": "<script>x</script>"}],
        claims=[],
    )
    result = render_preview(scene, {})
    svg = result["frames"][0]["svg"]
    assert "<script>" not in svg
    assert "&lt;script&gt;" in svg


def test_held_gate_watermarks_and_blocks_publish():
    scene = _scene(rights={"assets": ["ptoai-framework"], "license_checked": False})
    result = render_preview(scene, SOURCES)
    assert result["gate"]["status"] == "held"
    assert "HELD" in result["frames"][0]["svg"]
    assert result["publishable"] is False
    assert result["approved_to_publish"] is False


def test_invalid_scene_renders_nothing():
    result = render_preview({"scene_id": "x"}, {})
    assert result["status"] == "held"
    assert result["frames"] == []
    assert result["scene_errors"]


def test_render_preview_api_admin_only():
    denied = client.post(
        "/api/v1/canvas/render-preview",
        json={"scene": _scene(), "claim_sources": SOURCES},
    )
    assert denied.status_code == 401
    response = client.post(
        "/api/v1/canvas/render-preview",
        json={"scene": _scene(), "claim_sources": SOURCES},
        headers=ADMIN,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["frame_count"] == 2
    assert body["publishable"] is False


def test_long_caption_fits_16x9_safe_area():
    import re

    caption = ("A readable caption with several ordinary words. " * 6)[:280]
    scene = _scene(
        aspect="16:9",
        copy=[{"t_start_s": 0, "t_end_s": 5, "text": caption}],
        claims=[],
    )
    result = render_preview(scene, {})
    svg = result["frames"][0]["svg"]
    # Caption text baseline must start inside the safe area (top 12%
    # of 1080 = 130) -- previously y was negative at 16:9.
    ys = [int(y) for y in re.findall(r'<text x="960" y="(-?\d+)"', svg)]
    assert ys and min(ys) >= 130


def test_xml_illegal_characters_render_nothing():
    for bad in ("Readable\x00 caption.", "Lone \ud800 surrogate."):
        scene = _scene(
            copy=[{"t_start_s": 0, "t_end_s": 3, "text": bad}],
            claims=[],
        )
        result = render_preview(scene, {})
        assert result["frame_count"] == 0
        assert any("XML-illegal" in e for e in result["scene_errors"])
