"""Fonts trim, enforcing CSP, and /cards rendered-HTML cache."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import _render_cards_html, _render_cards_html_cached, app

TEMPLATES = Path("backend/templates")
PAGES = [
    "/",
    "/consult",
    "/process",
    "/cards",
    "/periodic-table-ai",
    "/genai-stack-architect",
    "/hustlehack/resources",
    "/studio",
    "/privacy",
]


def test_font_weights_trimmed_to_used():
    for name in ("index.html", "cards.html", "periodic_table_ai.html"):
        html = (TEMPLATES / name).read_text(encoding="utf-8")
        assert "JetBrains+Mono:wght@400;600;700" in html, name
        assert "display=swap" in html, name
        assert 'rel="preconnect" href="https://fonts.googleapis.com"' in html
        assert 'rel="preconnect" href="https://fonts.gstatic.com"' in html
    cards = (TEMPLATES / "cards.html").read_text(encoding="utf-8")
    assert "Plus+Jakarta+Sans:wght@400;600;700;800" in cards


def test_every_template_inline_block_nonced():
    for path in TEMPLATES.glob("*.html"):
        html = path.read_text(encoding="utf-8")
        for tag in re.findall(r"<(?:style|script)\b[^>]*>", html):
            assert 'nonce="{{ csp_nonce }}"' in tag, (path.name, tag)
        assert " style=" not in html, path.name


def test_studio_js_has_no_style_attribute():
    js = Path("backend/static/studio.js").read_text(encoding="utf-8")
    assert 'style="width:' not in js
    assert ".bar-fill" in js


def test_csp_enforcing_and_nonce_matches_page():
    with TestClient(app) as client:
        for page in PAGES:
            response = client.get(page)
            assert response.status_code == 200, page
            policy = response.headers["content-security-policy"]
            assert "content-security-policy-report-only" not in response.headers
            nonce = re.search(r"'nonce-([^']+)'", policy).group(1)
            assert f'nonce="{nonce}"' in response.text, page
            assert "__CSP_NONCE_PLACEHOLDER__" not in response.text


def test_swagger_docs_stay_report_only():
    with TestClient(app) as client:
        response = client.get("/docs")
        if response.status_code == 200:
            assert "content-security-policy-report-only" in response.headers
            assert "content-security-policy" not in response.headers


def test_cards_html_cached_with_per_request_nonce():
    _render_cards_html_cached.cache_clear()
    first = _render_cards_html("nonce-one")
    hits_before = _render_cards_html_cached.cache_info().hits
    second = _render_cards_html("nonce-two")
    assert _render_cards_html_cached.cache_info().hits == hits_before + 1
    assert 'nonce="nonce-one"' in first
    assert 'nonce="nonce-two"' in second
    assert first.replace("nonce-one", "N") == second.replace("nonce-two", "N")
