"""PTOAI Canon Gallery assets referenced by the GenAI Stack Architect page."""

from pathlib import Path

TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "templates"
    / "genai_stack_architect.html"
)
STATIC_GENAI = TEMPLATE.parents[1] / "static" / "genai"

GALLERY_ASSETS = (
    "ptoai-framework.jpg",
    "ptoai-registry-commit.jpg",
    "ptoai-constellation.jpg",
    "ptoai-matrix.jpg",
    "juicebot2-representative.mp4",
    "juicebot2-representative-poster.jpg",
    "galactic-datapad-portal.mp4",
    "galactic-datapad-portal-poster.jpg",
)


def test_gallery_section_and_asset_references():
    html = TEMPLATE.read_text(encoding="utf-8")
    assert "PTOAI Canon Gallery" in html
    for asset in GALLERY_ASSETS:
        assert f"/static/genai/{asset}" in html


def test_gallery_assets_exist_and_videos_bounded():
    for asset in GALLERY_ASSETS:
        path = STATIC_GENAI / asset
        assert path.is_file(), asset
        assert path.stat().st_size > 0, asset
        if asset.endswith(".mp4"):
            assert path.stat().st_size < 10 * 1024 * 1024, asset
