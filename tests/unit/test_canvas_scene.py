"""Canvas scene-spec validator tests (pure module, no rendering)."""

import copy

from backend.canvas_scene import KNOWN_BOARDS, spec_hash, validate_scene


def _valid_scene():
    return {
        "scene_id": "drop-2026-12-28-canvas-engines",
        "board": "ptoai-framework",
        "aspect": "9:16",
        "duration_s": 30,
        "copy": [
            {"t_start_s": 0, "t_end_s": 4, "text": "Spec in, frames out."},
            {
                "t_start_s": 4,
                "t_end_s": 9,
                "text": "Gallery ~91% lighter on phone.",
            },
        ],
        "safe_zones": {"top_pct": 12, "bottom_pct": 18, "side_pct": 6},
        "claims": ["gallery ~91% lighter on phone"],
        "rights": {"assets": ["ptoai-framework"], "license_checked": False},
    }


def _codes(result):
    return {error["code"] for error in result["errors"]}


def test_valid_scene_passes_and_is_never_publishable():
    result = validate_scene(_valid_scene())
    assert result["valid"] is True
    assert result["errors"] == []
    assert result["scene"]["board"] == "ptoai-framework"
    assert result["spec_hash"] == spec_hash(_valid_scene())
    # v1 honesty: no renderer/gate/publish adapter exists.
    assert result["publishable"] is False


def test_spec_hash_is_key_order_independent():
    scene = _valid_scene()
    shuffled = dict(reversed(list(scene.items())))
    assert spec_hash(scene) == spec_hash(shuffled)


def test_unknown_board_rejected_never_substituted():
    scene = _valid_scene()
    scene["board"] = "some-other-board"
    result = validate_scene(scene)
    assert result["valid"] is False
    assert "unknown_board" in _codes(result)
    assert result["scene"] is None


def test_every_known_board_accepted():
    for board in KNOWN_BOARDS:
        scene = _valid_scene()
        scene["board"] = board
        scene["rights"]["assets"] = [board]
        assert validate_scene(scene)["valid"] is True


def test_unlisted_number_in_copy_fails():
    scene = _valid_scene()
    scene["claims"] = []
    result = validate_scene(scene)
    assert result["valid"] is False
    assert "unlisted_number" in _codes(result)


def test_copy_overlap_and_past_duration_rejected():
    scene = _valid_scene()
    scene["copy"] = [
        {"t_start_s": 0, "t_end_s": 10, "text": "One."},
        {"t_start_s": 5, "t_end_s": 40, "text": "Two."},
    ]
    codes = _codes(validate_scene(scene))
    assert "overlap" in codes
    assert "past_duration" in codes


def test_safe_zones_consuming_frame_rejected():
    scene = _valid_scene()
    scene["safe_zones"] = {"top_pct": 45, "bottom_pct": 45, "side_pct": 6}
    # 45 + 45 = 90 leaves frame; push past the line via invalid pct too.
    assert validate_scene(scene)["valid"] is True
    scene["safe_zones"]["top_pct"] = 60
    codes = _codes(validate_scene(scene))
    assert "invalid_pct" in codes


def test_rights_shape_and_unknown_asset_rejected():
    scene = _valid_scene()
    scene["rights"] = {"assets": ["mystery-asset"], "license_checked": "yes"}
    codes = _codes(validate_scene(scene))
    assert "unknown_asset" in codes
    assert "invalid_license_checked" in codes


def test_license_checked_true_is_accepted_but_not_flipped():
    scene = _valid_scene()
    scene["rights"]["license_checked"] = True
    result = validate_scene(scene)
    assert result["valid"] is True
    assert result["scene"]["rights"]["license_checked"] is True
    scene["rights"]["license_checked"] = False
    result = validate_scene(scene)
    assert result["scene"]["rights"]["license_checked"] is False


def test_missing_and_unknown_fields_rejected():
    scene = _valid_scene()
    del scene["aspect"]
    scene["auto_post"] = True
    codes = _codes(validate_scene(scene))
    assert "missing_field" in codes
    assert "unknown_field" in codes


def test_non_object_and_bad_duration_rejected():
    assert validate_scene("nope")["valid"] is False
    scene = _valid_scene()
    scene["duration_s"] = 0
    assert "invalid_duration" in _codes(validate_scene(scene))
    scene = copy.deepcopy(_valid_scene())
    scene["duration_s"] = True  # bool is not a number here
    assert "invalid_duration" in _codes(validate_scene(scene))
