"""Unit tests for the v1 REST API routes, Firestore helpers, and deployment config."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

repo_root = Path(__file__).resolve().parents[2]
backend_path = repo_root / "backend"
for path in (str(repo_root), str(backend_path)):
    if path not in sys.path:
        sys.path.insert(0, path)

from src.main import app as vercel_entrypoint_app  # noqa: E402

from backend import app as backend_app_module  # noqa: E402
from backend import config as backend_config  # noqa: E402
from backend.app import app  # noqa: E402
from backend.routes import v1  # noqa: E402

client = TestClient(app)


def test_vercel_entrypoint_exports_fastapi_app_without_mangum():
    assert vercel_entrypoint_app is app
    assert not hasattr(backend_app_module, "handler")


def test_vercel_json_has_no_conflicting_legacy_keys():
    vercel_cfg = json.loads((repo_root / "vercel.json").read_text(encoding="utf-8"))
    assert "builds" not in vercel_cfg
    assert "routes" not in vercel_cfg
    assert vercel_cfg["framework"] == "fastapi"
    assert vercel_cfg["fluid"] is True
    assert "src/main.py" in vercel_cfg["functions"]
    assert "memory" not in vercel_cfg["functions"]["src/main.py"]


def test_health_and_favicon_endpoints():
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "healthy"
    assert body["version"] == "2.5.0"
    assert body["release_tag"] == "v2.5.0-446-entry-canon"
    assert body["last_known_good_tag"] == "last-known-good"
    assert body["prompt_count"] == 446  # legacy name, entry count
    assert body["entry_count"] == 446
    assert body["prompt_entries"] == 395
    assert body["skill_entries"] == 51

    fav = client.get("/favicon.ico")
    assert fav.status_code == 200
    assert "image/svg+xml" in fav.headers["content-type"]


def test_cors_allows_ejesse_and_rejects_unknown_origin():
    allowed = client.options(
        "/health",
        headers={
            "Origin": "https://ejesse.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://ejesse.com"

    disallowed = client.options(
        "/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") is None


def test_get_seed_submission_validates_response_model():
    response = client.get("/api/v1/submissions/sub_123")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "sub_123"
    assert body["status"] == "completed"
    assert isinstance(body["data_keys"], list)
    assert body["message"]


def test_create_and_get_consultation(monkeypatch):
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")
    create_res = client.post(
        "/api/v1/consultations",
        json={"query": "Optimize prompt latency", "topic": "performance"},
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"].startswith("c_")
    assert created["model"] == "ejesse-reference-router"
    assert created["mode"] in {"reference-memory", "firestore"}

    get_res = client.get(
        f"/api/v1/consultations/{created['id']}",
        headers={"X-API-Key": "test-leads-key"},
    )
    assert get_res.status_code == 200
    assert get_res.json()["query"] == "Optimize prompt latency"


def test_create_submission_enforces_payload_bounds():
    create_res = client.post(
        "/api/v1/submissions",
        json={"data": {"prompt": "test"}, "type": "evaluation"},
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"].startswith("sub_")
    assert created["data_keys"] == ["prompt"]

    get_res = client.get(f"/api/v1/submissions/{created['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == created["id"]

    oversized = {f"k{i}": "x" * 1000 for i in range(40)}
    too_big = client.post("/api/v1/submissions", json={"data": oversized})
    assert too_big.status_code == 422


def test_store_helpers_pass_document_id_before_payload():
    mock_service = MagicMock()
    mock_service.create.side_effect = lambda doc_id, payload: payload

    record = {"id": "c_test123", "topic": "test"}
    with patch.object(v1, "FirestoreService", return_value=mock_service):
        v1._store_consultation(record)
        mock_service.create.assert_called_once_with(
            "c_test123", {**record, "mode": "firestore"}
        )

    mock_service.reset_mock()
    sub_record = {"id": "sub_test123", "status": "received"}
    with patch.object(v1, "FirestoreService", return_value=mock_service):
        v1._store_submission(sub_record)
        mock_service.create.assert_called_once_with(
            "sub_test123", {**sub_record, "mode": "firestore"}
        )

    mock_service.reset_mock()
    prompt_record = {"id": "p_test123", "name": "test"}
    with patch.object(v1, "FirestoreService", return_value=mock_service):
        v1._store_prompt(prompt_record)
        mock_service.create.assert_called_once_with("p_test123", prompt_record)


def test_firestore_service_count_uses_aggregation():
    agg_result = MagicMock()
    agg_result.value = 42
    mock_collection = MagicMock()
    mock_collection.count.return_value.get.return_value = [[agg_result]]
    mock_db = MagicMock()
    mock_db.collection.return_value = mock_collection

    with patch.object(backend_config, "db", mock_db):
        service = backend_config.FirestoreService("consultations")
        assert service.count() == 42
        mock_collection.count.assert_called_once()
        mock_collection.stream.assert_not_called()
