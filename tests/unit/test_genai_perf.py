"""GenAI page performance: static CSS, no Tailwind runtime, gallery CLS/cache."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = (ROOT / "backend/templates/genai_stack_architect.html").read_text()
CSS_PATH = ROOT / "backend/static/genai/genai-stack-architect.css"
APP = (ROOT / "backend/app.py").read_text()


def test_no_tailwind_runtime_or_external_cdn():
    assert "tailwindcss" not in TEMPLATE
    assert "gstatic.com" not in TEMPLATE
    assert "/static/genai/genai-stack-architect.css?v=1" in TEMPLATE


def test_static_css_covers_template_utilities():
    css = CSS_PATH.read_text()
    assert len(css) < 20000  # vs 106 KB runtime JS
    for token in (
        ".max-w-6xl",
        ".grid-cols-5",
        ".border-t-fuchsia-500",
        ".ring-2",
        ".hover\\:-translate-y-0\\.5:hover",
        ".md\\:grid-cols-5",
        ".lg\\:grid-cols-4",
    ):
        assert token in css


def test_gallery_dimensions_prevent_cls():
    assert TEMPLATE.count('width="2048" height="1152"') == 4
    assert 'width="1280" height="720"' in TEMPLATE
    assert 'width="720" height="1280"' in TEMPLATE
    # Existing asset URLs unchanged.
    for name in ("ptoai-framework.jpg", "juicebot2-representative.mp4"):
        assert f"/static/genai/{name}" in TEMPLATE


def test_genai_static_immutable_cache_and_csp_style_nonce():
    assert 'path.startswith("/static/genai/")' in APP
    assert "max-age=31536000, immutable" in APP
    assert "style-src 'self' 'nonce-{nonce}'" in APP
    # Enforcing sitewide, docs/agentic included (tailored policies).
    assert "Content-Security-Policy-Report-Only" not in APP
