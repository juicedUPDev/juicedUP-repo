"""Homepage one-door paths and durable-store copy."""

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app, raise_server_exceptions=False)


def test_homepage_two_doors():
    response = client.get("/")
    assert response.status_code == 200
    assert "For business" in response.text
    assert 'href="/consult"' in response.text
    assert "For builders" in response.text
    assert 'href="/hustlehack/resources"' in response.text


def test_homepage_no_stale_firestore_claim():
    response = client.get("/")
    assert "Firestore" not in response.text
    assert "bounded reference mode" not in response.text
    assert "Neon Postgres" in response.text
    assert "vibedprojects-verification" in response.text
