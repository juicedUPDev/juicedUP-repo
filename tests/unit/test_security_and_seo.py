"""Unit tests for security headers, SEO endpoints, JSON-LD, and repo governance invariants."""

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


def test_seo_metadata_and_structured_data():
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert '<link rel="canonical" href="https://ejesse.com/" />' in html
    assert 'property="og:title"' in html
    assert 'name="twitter:card"' in html
    assert 'type="application/ld+json"' in html
    assert "<search " in html
    # Vercel analytics scripts should NOT be injected outside Vercel runtime
    assert "/_vercel/insights/script.js" not in html


def test_robots_sitemap_and_release_endpoints():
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
