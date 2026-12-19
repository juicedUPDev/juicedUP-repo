"""Unit tests for security headers, SEO endpoints, JSON-LD, and repo governance invariants."""

import json
import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

repo_root = Path(__file__).resolve().parents[2]
backend_path = repo_root / "backend"
for path in (str(repo_root), str(backend_path)):
    if path not in sys.path:
        sys.path.insert(0, path)

from backend.app import app  # noqa: E402

client = TestClient(app)


def _extract_json_ld(html: str) -> dict:
    match = re.search(
        r'<script type="application/ld\+json"(?: nonce="[^"]*")?>\s*(\{.*?\})\s*</script>',
        html,
        re.DOTALL,
    )
    assert match is not None, "JSON-LD script block not found"
    return json.loads(match.group(1))


def test_security_headers_present_on_homepage():
    res = client.get("/")
    assert res.status_code == 200
    headers = {k.lower(): v for k, v in res.headers.items()}
    assert "max-age=" in headers["strict-transport-security"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in headers["permissions-policy"]
    assert "frame-ancestors 'none'" in headers["content-security-policy-report-only"]
    assert headers["link"] == '<https://ejesse.com/>; rel="canonical"'
    assert headers["content-language"] == "en"
    assert "x-robots-tag" not in headers


def test_seo_metadata_and_structured_data():
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert '<link rel="canonical" href="https://ejesse.com/" />' in html
    assert (
        'name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"'
        in html
    )
    assert 'property="og:title"' in html
    assert (
        'property="og:image" content="https://ejesse.com/static/og-image.png"' in html
    )
    assert 'name="twitter:card" content="summary_large_image"' in html
    assert 'rel="manifest" href="/site.webmanifest"' in html
    assert 'type="application/ld+json"' in html
    assert "<search " in html
    assert 'class="prompt-card"' in html  # Wave-1 SSR prompts
    # Vercel analytics scripts should NOT be injected outside Vercel runtime
    assert "/_vercel/insights/script.js" not in html

    ld = _extract_json_ld(html)
    graph = {node["@type"]: node for node in ld["@graph"]}
    assert {
        "WebSite",
        "WebPage",
        "Person",
        "SoftwareApplication",
        "Dataset",
        "BreadcrumbList",
    } <= set(graph.keys())
    assert (
        graph["WebSite"]["potentialAction"]["target"]["urlTemplate"]
        == "https://ejesse.com/?q={search_term_string}"
    )
    by_id = {node["@id"]: node for node in ld["@graph"]}
    assert by_id["https://ejesse.com/#app"]["offers"]["price"] == "0"
    orchestrator = by_id["https://ejesse.com/#juicedup-orchestrator"]
    assert orchestrator["@type"] == "SoftwareApplication"
    assert orchestrator["name"] == "JuicedUP Workflow Orchestrator"
    assert orchestrator["creator"] == {"@id": "https://ejesse.com/#person"}
    assert graph["Person"]["email"] == "mailto:jesse@ejesse.com"
    assert (
        graph["Dataset"]["distribution"][0]["contentUrl"]
        == "https://ejesse.com/api/prompts/"
    )


def test_cards_page_google_search_protocol_metadata():
    res = client.get("/cards")
    assert res.status_code == 200
    headers = {k.lower(): v for k, v in res.headers.items()}
    assert headers["link"] == '<https://ejesse.com/cards>; rel="canonical"'
    assert "x-robots-tag" not in headers

    html = res.text
    assert '<link rel="canonical" href="https://ejesse.com/cards" />' in html
    assert (
        'property="og:image" content="https://ejesse.com/static/og-cards.png"' in html
    )
    assert 'name="twitter:card" content="summary_large_image"' in html
    assert "<search " in html
    assert 'class="hh-card"' in html  # Wave-1 SSR cards

    ld = _extract_json_ld(html)
    graph = {node["@type"]: node for node in ld["@graph"]}
    assert {"WebPage", "Dataset", "BreadcrumbList"} <= set(graph.keys())
    assert (
        graph["Dataset"]["distribution"][0]["contentUrl"]
        == "https://ejesse.com/api/cards"
    )
    assert len(graph["BreadcrumbList"]["itemListElement"]) == 2


def test_head_requests_and_crawl_hygiene():
    for path in (
        "/",
        "/cards",
        "/robots.txt",
        "/sitemap.xml",
        "/favicon.ico",
        "/site.webmanifest",
        "/ads.txt",
        "/health",
    ):
        res = client.head(path)
        assert res.status_code == 200, f"HEAD {path} returned {res.status_code}"

    for noindex_path in (
        "/api/prompts/",
        "/health",
        "/openapi.json",
        "/does-not-exist-404",
    ):
        res = client.get(noindex_path)
        headers = {k.lower(): v for k, v in res.headers.items()}
        assert (
            headers.get("x-robots-tag") == "noindex, nofollow"
        ), f"Missing X-Robots-Tag on {noindex_path}"


def test_robots_sitemap_manifest_and_release_endpoints():
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert "Sitemap: https://ejesse.com/sitemap.xml" in robots.text
    assert "Disallow: /api/chat/" in robots.text

    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert "https://ejesse.com/" in sitemap.text
    assert "https://ejesse.com/cards" in sitemap.text
    assert "https://ejesse.com/docs" in sitemap.text
    assert "Disallow: /health" in robots.text
    assert "<lastmod>" in sitemap.text

    manifest = client.get("/site.webmanifest")
    assert manifest.status_code == 200
    assert manifest.json()["short_name"] == "ejesse.com"

    og = client.get("/static/og-image.png?v=test")
    assert og.status_code == 200
    assert og.headers["content-type"] == "image/png"
    assert "immutable" in og.headers.get("cache-control", "")

    release = client.get("/api/release")
    assert release.status_code == 200
    body = release.json()
    assert body["current"]["last_known_good_tag"] == "last-known-good"
    assert len(body["history"]["releases"]) >= 2


def test_legacy_table_redirects_to_cards():
    res = client.get("/table.html", follow_redirects=False)
    assert res.status_code == 301
    assert res.headers["location"] == "/cards"


def test_homepage_shows_contact_email():
    res = client.get("/")
    assert res.status_code == 200
    assert "jesse@ejesse.com" in res.text


def test_cards_page_has_canonical():
    res = client.get("/cards")
    assert res.status_code == 200
    assert '<link rel="canonical" href="https://ejesse.com/cards" />' in res.text


def test_legacy_duplicate_routers_excluded_from_openapi():
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = set(schema.json()["paths"].keys())
    assert "/api/prompts/" in paths
    assert "/api/v1/consultations" in paths
    assert "/api/consulting/" not in paths
    assert "/api/analytics/dashboard" not in paths


def test_repo_governance_files_and_non_root_docker():
    assert (repo_root / "LICENSE").exists()
    assert (repo_root / "SECURITY.md").exists()
    assert (repo_root / "docs" / "ROLLBACK.md").exists()
    assert (repo_root / "render.yaml").exists()
    assert not (repo_root / "DEPLOY_TRIGGER.md").exists()

    dockerfile = (repo_root / "Dockerfile").read_text(encoding="utf-8")
    assert "USER appuser" in dockerfile
