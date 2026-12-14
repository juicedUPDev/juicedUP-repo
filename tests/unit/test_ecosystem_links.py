from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def test_ecosystem_backlinks_present():
    for path in ("/", "/cards"):
        html = client.get(path).text
        assert "https://prompts.ejesse.com" in html
        assert "https://hustle.ejesse.com" in html
