"""Public /process page: Live vs Planned DAG, SST-aligned."""

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app, raise_server_exceptions=False)


def test_process_page():
    response = client.get("/process")
    assert response.status_code == 200
    assert 'rel="canonical" href="https://ejesse.com/process"' in response.text
    assert "Live" in response.text
    assert "Planned" in response.text
    assert "Not live yet" in response.text


def test_process_page_live_canon():
    response = client.get("/process")
    for token in (
        "446 entries (395 prompts + 51 governed SKILL.md packages",
        "138 cards",
        "4.50x",
        "Zero-trust approval",
        "Neon Postgres",
        "morning-priority",
        "$250/hr",
        "$12,500/mo",
        "/consult",
        "/hustlehack/resources",
        "docs/PROCESS_DAG.md",
    ):
        assert token in response.text


def test_process_head():
    response = client.head("/process")
    assert response.status_code == 200


def test_sitemap_lists_process():
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert "https://ejesse.com/process</loc>" in response.text
    assert response.text.count("<loc>") == 13  # + /play (graph/play split)
