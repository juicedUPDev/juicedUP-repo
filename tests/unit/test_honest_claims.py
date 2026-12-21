"""Tasks 4-7: honest quality labeling, proof, contact placeholders,
canonical taxonomy note. No invented metrics."""

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def test_homepage_labels_catalog_vs_omega_canon():
    html = client.get("/").text
    assert "Catalog Prompts" in html
    assert "91 verified canon prompts" in html
    assert "catalog-internal score" in html
    assert "not an independent benchmark" in html


def test_homepage_proof_and_pending_placeholders():
    html = client.get("/").text
    assert "Proof of Work" in html
    assert "138-Card System" in html
    assert "jesse@ejesse.com" in html
    assert "Booking:</strong>" in html
    assert "$250" in html
    assert "$2,500" in html
    assert "from $5,000" in html
    assert "$12,500" in html
    assert "mailto:jesse@ejesse.com?subject=Consult" in html


def test_cards_canonical_taxonomy_note():
    html = client.get("/cards").text
    assert "Canonical taxonomy" in html
    assert "7 series, 4 blocks, and 5 rarities" in html
