"""Tests for backend.canvas_gate (pure, publishable always False)."""

import pytest

from backend.canvas_gate import apply_human_decision, evaluate_gate

SOURCES = {"gallery 91% lighter on phone": "PR #148, prod 9078419"}


def _scene():
    return {
        "scene_id": "drop-canvas-engines",
        "board": "ptoai-framework",
        "aspect": "9:16",
        "duration_s": 30,
        "copy": [
            {"t_start_s": 0, "t_end_s": 4.5, "text": "Spec in, frames out."},
            {"t_start_s": 4.5, "t_end_s": 9, "text": "Gallery 91% lighter."},
        ],
        "safe_zones": {"top_pct": 12, "bottom_pct": 18, "side_pct": 6},
        "claims": ["gallery 91% lighter on phone"],
        "rights": {"assets": ["ptoai-framework"], "license_checked": True},
    }


def test_clean_scene_ready_for_human_review_not_publishable():
    result = evaluate_gate(_scene(), SOURCES)
    assert result["status"] == "ready_for_human_review"
    assert result["holds"] == []
    assert result["checks"] == {
        "scene": True,
        "claims": True,
        "rights": True,
        "brand": True,
    }
    assert result["publishable"] is False
    assert result["human_approval_required"] is True
    assert result["approved_to_publish"] is False
    assert result["outbound_sent"] is False
    assert result["spec_hash"]


def test_unverified_claim_held():
    result = evaluate_gate(_scene(), {})
    assert result["status"] == "held"
    assert result["checks"]["claims"] is False
    assert result["holds"][0]["code"] == "claim_unverified"


def test_banned_claim_held_even_with_source():
    scene = _scene()
    scene["claims"] = ["gallery 91% lighter, guaranteed"]
    sources = {"gallery 91% lighter, guaranteed": "PR #148"}
    result = evaluate_gate(scene, sources)
    assert result["status"] == "held"
    assert any(hold["code"] == "banned_claim" for hold in result["holds"])


def test_unchecked_license_quarantines():
    scene = _scene()
    scene["rights"]["license_checked"] = False
    result = evaluate_gate(scene, SOURCES)
    assert result["status"] == "held"
    assert result["checks"]["rights"] is False
    assert any(hold["code"] == "license_unchecked" for hold in result["holds"])


def test_board_missing_from_rights_held():
    scene = _scene()
    scene["rights"]["assets"] = ["ptoai-matrix"]
    result = evaluate_gate(scene, SOURCES)
    assert any(hold["code"] == "board_not_in_rights" for hold in result["holds"])


def test_small_safe_zone_brand_hold():
    scene = _scene()
    scene["safe_zones"] = {"top_pct": 2, "bottom_pct": 18, "side_pct": 6}
    result = evaluate_gate(scene, SOURCES)
    assert result["checks"]["brand"] is False
    assert any(hold["code"] == "safe_zone_too_small" for hold in result["holds"])


def test_unapproved_link_brand_hold_ejesse_ok():
    scene = _scene()
    scene["copy"][0]["text"] = "See example.com for more."
    result = evaluate_gate(scene, SOURCES)
    assert any(hold["code"] == "unapproved_link" for hold in result["holds"])
    scene["copy"][0]["text"] = "See ejesse.com/genai-stack-architect."
    assert evaluate_gate(scene, SOURCES)["status"] == ("ready_for_human_review")


def test_shouting_copy_brand_hold():
    scene = _scene()
    scene["copy"][0]["text"] = "SPEC IN FRAMES OUT NOW"
    result = evaluate_gate(scene, SOURCES)
    assert any(hold["code"] == "shouting_copy" for hold in result["holds"])


def test_invalid_scene_held_with_scene_check():
    scene = _scene()
    scene["board"] = "unknown-board"
    result = evaluate_gate(scene, SOURCES)
    assert result["status"] == "held"
    assert result["checks"]["scene"] is False
    assert result["spec_hash"] is None


def test_human_approve_marks_only_never_posts():
    result = apply_human_decision(evaluate_gate(_scene(), SOURCES), "approve")
    assert result["approved_to_publish"] is True
    assert result["publishable"] is False
    assert result["outbound_sent"] is False


def test_cannot_approve_held_render():
    held = evaluate_gate(_scene(), {})
    with pytest.raises(ValueError, match="held"):
        apply_human_decision(held, "approve")
    rejected = apply_human_decision(held, "reject", note="no source")
    assert rejected["approved_to_publish"] is False
    assert rejected["outbound_sent"] is False
