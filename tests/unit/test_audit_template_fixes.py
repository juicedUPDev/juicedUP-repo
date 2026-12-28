"""Audit fixes: CSP nonces, shared head, heading order, GenAI labels."""

from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[2] / "backend" / "templates"
APP = Path(__file__).resolve().parents[2] / "backend" / "app.py"


def read(name):
    return (TEMPLATES / name).read_text(encoding="utf-8")


def test_inline_blocks_carry_csp_nonce():
    for name in ("consult.html", "process.html", "genai_stack_architect.html"):
        html = read(name)
        assert "<style>" not in html, name
        assert "<script>" not in html, name
        assert 'nonce="{{ csp_nonce }}"' in html, name


def test_consult_route_passes_csp_nonce():
    app = APP.read_text(encoding="utf-8")
    consult = app.split('"/consult"', 1)[1].split('"/hustlehack/resources"', 1)[0]
    assert '"csp_nonce"' in consult


def test_subpages_have_shared_head_tags():
    for name in ("consult.html", "process.html", "genai_stack_architect.html"):
        html = read(name)
        for token in (
            'rel="manifest" href="/site.webmanifest"',
            'name="theme-color"',
            'property="og:title"',
            'property="og:image"',
            'name="twitter:card"',
            'rel="icon" href="/favicon.ico" type="image/x-icon"',
            'rel="apple-touch-icon"',
        ):
            assert token in html, (name, token)


def test_homepage_single_h1_and_heading_order():
    html = read("index.html")
    assert html.count("<h1") == 1
    assert "<h2>For business</h2>" in html
    assert "<h2>For builders</h2>" in html
    assert '<h2 id="modal-title"' in html
    assert 'type="image/svg+xml"' not in html.split("favicon.ico")[1].split(">")[0]


def test_genai_labels_and_live_regions():
    html = read("genai_stack_architect.html")
    assert 'for="use-case"' in html
    assert 'for="model-select"' in html
    assert 'id="gate-alert" role="alert" aria-live="assertive"' in html
    assert 'id="warnings"' in html and 'aria-live="polite"' in html
    assert 'id="code-preview" aria-live="polite"' in html
