"""Phase 2 pages + remaining interim redirects.

/consult and /hustlehack/resources are real pages (enterprise >=100pt and
developer <100pt lead-scoring tracks); the other stale paths still redirect.
"""

import pytest
from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "path,destination",
    [
        ("/hustlehack", "https://hustle.ejesse.com/"),
        ("/resources", "/cards"),
        ("/sitemap_index.xml", "/sitemap.xml"),
    ],
)
def test_interim_redirects(path, destination):
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == destination


def test_consult_page():
    response = client.get("/consult")
    assert response.status_code == 200
    assert "AI architecture consultation" in response.text
    assert "/api/v1/consultations" in response.text
    canonical = 'rel="canonical" href="https://ejesse.com/consult"'
    assert canonical in response.text


def test_resources_page():
    response = client.get("/hustlehack/resources")
    assert response.status_code == 200
    assert "HustleHack resources" in response.text
    canonical = 'rel="canonical" href="https://ejesse.com/hustlehack/resources"'
    assert canonical in response.text


def test_sitemap_lists_new_pages():
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert "https://ejesse.com/consult" in response.text
    assert "https://ejesse.com/hustlehack/resources" in response.text
