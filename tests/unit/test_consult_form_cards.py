"""Consult form card-progress field + quarantine-aware org/role hint."""

from pathlib import Path

TEMPLATE = (
    Path(__file__).resolve().parents[2] / "backend" / "templates" / "consult.html"
)


def _html() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def test_cards_implemented_optional_number_field():
    html = _html()
    assert 'id="cards_implemented"' in html
    assert 'type="number"' in html
    assert 'min="0"' in html
    assert 'max="138"' in html
    # Optional: no required attribute on the cards input line.
    line = next(ln for ln in html.splitlines() if 'id="cards_implemented"' in ln)
    assert "required" not in line


def test_cards_implemented_sent_in_payload():
    html = _html()
    assert "cards_implemented:" in html
    assert "Number(document.getElementById('cards_implemented').value)" in html
    # Blank sends 0, never null (null rejected the whole brief).
    assert "=== '' ? 0" in html
    assert "=== '' ? null" not in html


def test_org_role_hint_warns_about_human_review_hold():
    html = _html()
    assert "Organization (recommended)" in html
    assert "held for human review" in html
    assert 'id="role"' in html


def test_card_points_shown_in_result():
    assert "card_progress_points" in _html()
