"""Google model-card catalog synced 2026-12-25.

Source: DeepMind model cards index supplied by the site owner
(Gemini / Generative / Robotics / Gemma families). This registry is
descriptive only: chat routing stays governed by the strict allowlist
in backend/routes/chat.py, so media/audio/robotics models listed here
are never routed into text chat. ``chat_allowlisted`` marks the text
models the chat router accepts.

Note: "Gemini 4 Titanium" remains in the chat allowlist and periodic
table for continuity but has no model card in this catalog; it is
flagged ``unverified`` below until a card or API listing confirms it.
"""

from __future__ import annotations

from typing import Dict, List, Optional

SYNCED_AT = "2026-12-25"

MODEL_CATALOG: List[Dict[str, Optional[str]]] = [
    {"name": "Gemini Helium", "family": "Gemini", "updated": "2026-12-18", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini Live 1", "family": "Gemini", "updated": "2026-12-16", "modality": "audio", "chat_allowlisted": False},
    {"name": "Gemini Live Duplex 1", "family": "Gemini", "updated": "2026-12-16", "modality": "audio", "chat_allowlisted": False},
    {"name": "Lyria 4", "family": "Gemini", "updated": "2026-12-15", "modality": "music", "chat_allowlisted": False},
    {"name": "Gemini Transcribe 1", "family": "Gemini", "updated": "2026-12-10", "modality": "audio", "chat_allowlisted": False},
    {"name": "Gemini Transcribe Live 1", "family": "Gemini", "updated": "2026-12-10", "modality": "audio", "chat_allowlisted": False},
    {"name": "Nano Banana 3", "family": "Gemini", "updated": "2026-12-08", "modality": "image", "chat_allowlisted": False},
    {"name": "Gemini 4 Audio", "family": "Gemini", "updated": "2026-12-02", "modality": "audio", "chat_allowlisted": False},
    {"name": "Gemini 4 Neon", "family": "Gemini", "updated": "2026-11-18", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini 4 Hydrogen", "family": "Gemini", "updated": "2026-11-12", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini 4 Carbon", "family": "Gemini", "updated": "2026-11-10", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini Omni 1.2 Flash", "family": "Gemini", "updated": "2026-11-05", "modality": "multimodal", "chat_allowlisted": False},
    {"name": "Gemini 4 Argon", "family": "Gemini", "updated": "2026-10-13", "modality": "text", "chat_allowlisted": True},
    {"name": "Nano Banana 2.1", "family": "Gemini", "updated": "2026-10-06", "modality": "image", "chat_allowlisted": False},
    {"name": "Gemini 3.8 Audio", "family": "Gemini", "updated": "2026-09-24", "modality": "audio", "chat_allowlisted": False},
    {"name": "Gemini 3.8 Flash", "family": "Gemini", "updated": "2026-09-02", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini Omni Flash", "family": "Gemini", "updated": "2026-08-27", "modality": "multimodal", "chat_allowlisted": False},
    {"name": "Gemini 3.5 Audio", "family": "Gemini", "updated": "2026-08-26", "modality": "audio", "chat_allowlisted": False},
    {"name": "Gemini 3.7 Flash", "family": "Gemini", "updated": "2026-08-13", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini 3.6 Flash", "family": "Gemini", "updated": "2026-07-21", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini 3.5 Flash-Lite", "family": "Gemini", "updated": "2026-07-21", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini 3.1 Flash-Lite Image", "family": "Gemini", "updated": "2026-06-30", "modality": "image", "chat_allowlisted": False},
    {"name": "Gemini 3.5 Flash", "family": "Gemini", "updated": "2026-05-19", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini 3.1 Flash Audio", "family": "Gemini", "updated": "2026-04-15", "modality": "audio", "chat_allowlisted": False},
    {"name": "Gemini 3.1 Flash-Lite", "family": "Gemini", "updated": "2026-03-03", "modality": "text", "chat_allowlisted": True},
    {"name": "Gemini 3.1 Flash Image", "family": "Gemini", "updated": "2026-02-26", "modality": "image", "chat_allowlisted": False},
    {"name": "Gemini 3.1 Pro", "family": "Gemini", "updated": "2026-02-19", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 3 Flash", "family": "Gemini", "updated": "2025-12-17", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 3 Pro Image", "family": "Gemini", "updated": "2025-11-20", "modality": "image", "chat_allowlisted": False},
    {"name": "Gemini 3 Pro", "family": "Gemini", "updated": "2025-11-18", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 2.5 Computer Use", "family": "Gemini", "updated": "2025-10-07", "modality": "agent", "chat_allowlisted": False},
    {"name": "Gemini 2.5 Deep Think", "family": "Gemini", "updated": "2025-08-01", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 2.5 Flash-Lite", "family": "Gemini", "updated": "2025-09-26", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 2.5 Flash", "family": "Gemini", "updated": "2025-09-26", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 2.5 Flash Image", "family": "Gemini", "updated": "2025-09-26", "modality": "image", "chat_allowlisted": False},
    {"name": "Gemini 2.5 Pro", "family": "Gemini", "updated": "2025-06-27", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 2.0 Flash", "family": "Gemini", "updated": "2025-04-15", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 2.0 Flash-Lite", "family": "Gemini", "updated": "2025-04-10", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 1.5", "family": "Gemini", "updated": None, "modality": "text", "chat_allowlisted": False},
    {"name": "Gemini 1.0", "family": "Gemini", "updated": None, "modality": "text", "chat_allowlisted": False},
    {"name": "Genie 4", "family": "Generative", "updated": "2026-11-18", "modality": "world", "chat_allowlisted": False},
    {"name": "Lyria 3.5", "family": "Generative", "updated": "2026-07-29", "modality": "music", "chat_allowlisted": False},
    {"name": "Veo 3.1 Lite", "family": "Generative", "updated": "2026-04-08", "modality": "video", "chat_allowlisted": False},
    {"name": "Lyria 3", "family": "Generative", "updated": "2026-02-18", "modality": "music", "chat_allowlisted": False},
    {"name": "Veo 3", "family": "Generative", "updated": "2026-01-13", "modality": "video", "chat_allowlisted": False},
    {"name": "Imagen 4", "family": "Generative", "updated": "2025-05-20", "modality": "image", "chat_allowlisted": False},
    {"name": "Gemini Robotics-ER 2", "family": "Robotics", "updated": "2026-07-30", "modality": "robotics", "chat_allowlisted": False},
    {"name": "Gemini Robotics On-Device 2", "family": "Robotics", "updated": "2026-07-30", "modality": "robotics", "chat_allowlisted": False},
    {"name": "Gemini Robotics-ER 1.6", "family": "Robotics", "updated": "2026-04-20", "modality": "robotics", "chat_allowlisted": False},
    {"name": "Gemini Robotics 1.5", "family": "Robotics", "updated": "2025-09-25", "modality": "robotics", "chat_allowlisted": False},
    {"name": "Gemini Robotics On-Device", "family": "Robotics", "updated": "2025-07-01", "modality": "robotics", "chat_allowlisted": False},
    {"name": "EmbeddingGemma 2", "family": "Gemma", "updated": "2026-10-06", "modality": "embedding", "chat_allowlisted": False},
    {"name": "DiffusionGemma", "family": "Gemma", "updated": "2026-06-10", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemma 4", "family": "Gemma", "updated": "2026-04-02", "modality": "text", "chat_allowlisted": False},
    {"name": "FunctionGemma", "family": "Gemma", "updated": "2026-01-14", "modality": "agent", "chat_allowlisted": False},
    {"name": "EmbeddingGemma", "family": "Gemma", "updated": "2025-09-25", "modality": "embedding", "chat_allowlisted": False},
    {"name": "Gemma 3", "family": "Gemma", "updated": "2025-08-14", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemma 3n", "family": "Gemma", "updated": "2025-06-17", "modality": "text", "chat_allowlisted": False},
    {"name": "ShieldGemma 2", "family": "Gemma", "updated": "2025-06-17", "modality": "safety", "chat_allowlisted": False},
    {"name": "Gemma 2", "family": "Gemma", "updated": "2025-02-25", "modality": "text", "chat_allowlisted": False},
    {"name": "Gemma 1", "family": "Gemma", "updated": "2025-02-25", "modality": "text", "chat_allowlisted": False},
    {"name": "CodeGemma", "family": "Gemma", "updated": "2025-02-25", "modality": "code", "chat_allowlisted": False},
    {"name": "PaliGemma 2", "family": "Gemma", "updated": "2025-02-25", "modality": "multimodal", "chat_allowlisted": False},
    {"name": "PaliGemma 1", "family": "Gemma", "updated": "2025-02-25", "modality": "multimodal", "chat_allowlisted": False},
    {"name": "RecurrentGemma", "family": "Gemma", "updated": "2025-02-25", "modality": "text", "chat_allowlisted": False},
    {"name": "ShieldGemma 1", "family": "Gemma", "updated": "2025-02-25", "modality": "safety", "chat_allowlisted": False},
    {"name": "Gemini 4 Titanium", "family": "Gemini", "updated": None, "modality": "text", "chat_allowlisted": True, "unverified": True},
]

def catalog_by_family(family: str) -> List[Dict[str, Optional[str]]]:
    return [m for m in MODEL_CATALOG if m["family"] == family]


def chat_allowlisted_models() -> List[str]:
    return [str(m["name"]) for m in MODEL_CATALOG if m["chat_allowlisted"]]
