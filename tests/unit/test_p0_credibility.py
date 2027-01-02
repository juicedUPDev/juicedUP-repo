"""P0 credibility: no placeholder copy on buyer pages, honest labels."""

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app, raise_server_exceptions=False)


def test_buyer_pages_have_no_pending_placeholders():
    for path in ("/", "/privacy", "/terms", "/cards", "/play"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert "[Pending Update]" not in response.text, path


def test_home_eval_suites_are_distinguished():
    text = client.get("/").text
    assert "separate from the inference-router eval" in text
    assert "different suite from the 30-case JuiceBot eval" in text
    assert "No response-time commitment is published" in text
    assert "2027 ejesse.com" in text


def test_demo_surfaces_link_to_consult():
    for path in ("/cards", "/play", "/genai-stack-architect", "/periodic-table-ai"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert 'href="/consult"' in response.text, path


def test_internal_codenames_and_sandbox_are_labeled():
    genai = client.get("/genai-stack-architect").text
    assert "internal codenames" in genai
    periodic = client.get("/periodic-table-ai").text
    assert "Demo / sandbox console" in periodic
    assert "do not change production" in periodic
