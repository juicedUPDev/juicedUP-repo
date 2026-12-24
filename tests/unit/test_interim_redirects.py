"""Interim redirect routes for stale Search Console 404s (Phase 1).

/consult and /hustlehack/resources become real pages in Phase 2; until
then these paths must redirect to live equivalents instead of 404ing.
"""

import pytest
from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "path,destination",
    [
        ("/consult", "/#consult"),
        ("/hustlehack", "https://hustle.ejesse.com/"),
        ("/hustlehack/resources", "/cards"),
        ("/resources", "/cards"),
        ("/sitemap_index.xml", "/sitemap.xml"),
    ],
)
def test_interim_redirects(path, destination):
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == destination


def test_interim_redirect_head():
    response = client.head("/consult", follow_redirects=False)
    assert response.status_code == 302
