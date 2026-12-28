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

BOARD_STEMS = (
    "ptoai-framework",
    "ptoai-registry-commit",
    "ptoai-constellation",
    "ptoai-matrix",
)

# WebP variants uploaded on feat/genai-webp (2601783); JPG stays as the
# <img> fallback and full-size click-through. Video posters stay JPG:
# poster= has no srcset/fallback.
# Caps keep the responsive win honest: 640w ~32-39 KB, 1024w ~61-79 KB,
# full-size 2048w ~139-198 KB at quality 80.
WEBP_SIZE_CAPS = {"-640": 64 * 1024, "-1024": 128 * 1024, "": 256 * 1024}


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


def test_gallery_boards_use_webp_srcset_with_jpg_fallback():
    html = TEMPLATE.read_text(encoding="utf-8")
    assert html.count("<picture>") == len(BOARD_STEMS)
    assert html.count('type="image/webp"') == len(BOARD_STEMS)
    for stem in BOARD_STEMS:
        assert f"/static/genai/{stem}-640.webp 640w" in html
        assert f"/static/genai/{stem}-1024.webp 1024w" in html
        assert f"/static/genai/{stem}.webp 2048w" in html
        # JPG fallback <img> and full-size click-through link preserved.
        assert f'<img src="/static/genai/{stem}.jpg"' in html
        assert f'<a href="/static/genai/{stem}.jpg"' in html


def test_webp_assets_exist_and_bounded():
    for stem in BOARD_STEMS:
        for suffix, cap in WEBP_SIZE_CAPS.items():
            asset = f"{stem}{suffix}.webp"
            path = STATIC_GENAI / asset
            assert path.is_file(), asset
            assert 0 < path.stat().st_size < cap, asset
            # Each WebP variant beats its full-size JPG board.
            jpg = STATIC_GENAI / f"{stem}.jpg"
            assert path.stat().st_size < jpg.stat().st_size, asset
