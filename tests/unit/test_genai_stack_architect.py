"""GenAI Stack Architect page (Periodic Table of AI Elements)."""

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app, raise_server_exceptions=False)


def test_genai_stack_architect_page():
    response = client.get("/genai-stack-architect")
    assert response.status_code == 200
    assert "HH050 Gate" in response.text
    assert "Periodic Table of AI Elements" in response.text
    assert "gemini-3.8-flash" in response.text
    assert (
        'rel="canonical" href="https://ejesse.com/genai-stack-architect"'
        in response.text
    )


def test_genai_stack_architect_head():
    response = client.head("/genai-stack-architect")
    assert response.status_code == 200


def test_sitemap_lists_genai_stack_architect():
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert "https://ejesse.com/genai-stack-architect" in response.text
