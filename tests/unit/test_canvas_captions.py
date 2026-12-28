"""Tests for backend.canvas_captions (pure, no publish)."""

import pytest

from backend.canvas_captions import caption_cues, caption_track, to_srt, to_webvtt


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
        "rights": {"assets": ["ptoai-framework"], "license_checked": False},
    }


def test_webvtt_format_and_timestamps():
    vtt = to_webvtt(_scene())
    assert vtt.startswith("WEBVTT\n\n1\n00:00:00.000 --> 00:00:04.500\n")
    assert "2\n00:00:04.500 --> 00:00:09.000\nGallery 91% lighter." in vtt


def test_srt_format_comma_separator():
    srt = to_srt(_scene())
    assert srt.startswith("1\n00:00:00,000 --> 00:00:04,500\nSpec in")
    assert "00:00:09,000" in srt


def test_markup_escaped_and_whitespace_collapsed():
    scene = _scene()
    scene["copy"] = [
        {"t_start_s": 0, "t_end_s": 4, "text": "a <b>bold</b>\n  claim & more"}
    ]
    scene["claims"] = []
    cues = caption_cues(scene)
    assert cues[0]["text"] == "a &lt;b&gt;bold&lt;/b&gt; claim &amp; more"


def test_invalid_scene_rejected():
    scene = _scene()
    scene["board"] = "unknown-board"
    with pytest.raises(ValueError, match="unknown_board"):
        to_webvtt(scene)


def test_unlisted_number_rejected_via_validator():
    scene = _scene()
    scene["claims"] = []
    with pytest.raises(ValueError, match="unlisted_number"):
        caption_track(scene)


def test_caption_track_metadata_not_publishable():
    track = caption_track(_scene())
    assert track["scene_id"] == "drop-canvas-engines"
    assert track["cue_count"] == 2
    assert track["publishable"] is False
    assert track["webvtt"].startswith("WEBVTT")
    assert track["srt"].startswith("1\n")


def test_overlong_cue_flagged_not_truncated():
    scene = _scene()
    scene["copy"] = [{"t_start_s": 0, "t_end_s": 10, "text": "word " * 30}]
    scene["claims"] = []
    cue = caption_cues(scene)[0]
    assert cue["overlong"] is True
    assert len(cue["text"]) > 84
