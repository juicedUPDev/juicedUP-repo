"""Admin canvas validate API: bundle manifest, never publishable.

POST /api/v1/canvas/validate is fail-closed LEADS_API_KEY, returns
the render bundle manifest, and renders/stores/publishes nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402

client = TestClient(app)
ADMIN = {"X-API-Key": "test-leads-key"}
SOURCES = {"gallery 91% lighter on phone": "PR #148, prod 9078419"}


@pytest.fixture(autouse=True)
def _admin_key(monkeypatch):
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")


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


def test_validate_requires_admin_key():
    response = client.post(
        "/api/v1/canvas/validate",
        json={"scene": _scene(), "claim_sources": SOURCES},
    )
    assert response.status_code == 401


def test_validate_fail_closed_without_configured_key(monkeypatch):
    monkeypatch.delenv("LEADS_API_KEY", raising=False)
    response = client.post(
        "/api/v1/canvas/validate",
        json={"scene": _scene()},
        headers=ADMIN,
    )
    assert response.status_code == 503


def test_validate_returns_bundle_not_publishable():
    response = client.post(
        "/api/v1/canvas/validate",
        json={"scene": _scene(), "claim_sources": SOURCES},
        headers=ADMIN,
    )
    assert response.status_code == 200
    bundle = response.json()
    assert bundle["status"] == "ready_for_human_review"
    assert bundle["publishable"] is False
    assert bundle["human_approval_required"] is True
    assert bundle["outbound_sent"] is False
    assert bundle["render"]["status"] == "not_rendered"
    assert bundle["bundle_hash"]
    assert bundle["captions"]["cue_count"] == 2


def test_validate_held_scene_still_returns_manifest():
    scene = _scene()
    scene["rights"]["license_checked"] = False
    response = client.post(
        "/api/v1/canvas/validate",
        json={"scene": scene, "claim_sources": SOURCES},
        headers=ADMIN,
    )
    assert response.status_code == 200
    bundle = response.json()
    assert bundle["status"] == "held"
    assert bundle["publishable"] is False


def test_validate_rejects_oversized_scene():
    scene = _scene()
    scene["padding"] = "x" * 21000
    response = client.post(
        "/api/v1/canvas/validate",
        json={"scene": scene},
        headers=ADMIN,
    )
    assert response.status_code == 422
