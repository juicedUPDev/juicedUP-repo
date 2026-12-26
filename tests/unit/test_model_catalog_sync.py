"""Model catalog sync guards (2026-12-25 DeepMind model cards)."""

from backend.data.model_catalog import MODEL_CATALOG, SYNCED_AT
from backend.routes.chat import ALLOWED_MODELS


def test_catalog_synced_and_nonempty():
    assert SYNCED_AT == "2026-12-25"
    assert len(MODEL_CATALOG) >= 60
    families = {m["family"] for m in MODEL_CATALOG}
    assert families == {"Gemini", "Generative", "Robotics", "Gemma"}


def test_new_text_models_allowlisted():
    for model in (
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.1-flash-lite",
    ):
        assert model in ALLOWED_MODELS


def test_media_models_not_in_chat_allowlist():
    for model in ("lyria-4", "nano-banana-3", "veo-3", "genie-4"):
        assert model not in ALLOWED_MODELS


def test_titanium_flagged_unverified():
    titanium = [m for m in MODEL_CATALOG if m["name"] == "Gemini 4 Titanium"]
    assert titanium and titanium[0].get("unverified") is True
