"""Unit tests for the v1 REST API routes."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

backend_path = Path(__file__).resolve().parents[2] / "backend"
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

from app import app  # noqa: E402
from routes import v1  # noqa: E402

client = TestClient(app)


def test_get_seed_submission_validates_response_model():
    response = client.get("/api/v1/submissions/sub_123")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "sub_123"
    assert body["status"] == "completed"
    assert isinstance(body["data_keys"], list)
    assert body["message"]


def test_create_and_get_consultation():
    create_res = client.post(
        "/api/v1/consultations",
        json={"query": "Optimize prompt latency", "topic": "performance"},
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"].startswith("c_")

    get_res = client.get(f"/api/v1/consultations/{created['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["query"] == "Optimize prompt latency"


def test_create_and_get_submission():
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


def test_store_helpers_pass_document_id_before_payload():
    mock_service = MagicMock()
    mock_service.create.side_effect = lambda doc_id, payload: payload

    record = {"id": "c_test123", "topic": "test"}
    with patch.object(v1, "FirestoreService", return_value=mock_service):
        v1._store_consultation(record)
        mock_service.create.assert_called_once_with("c_test123", record)

    mock_service.reset_mock()
    sub_record = {"id": "sub_test123", "status": "received"}
    with patch.object(v1, "FirestoreService", return_value=mock_service):
        v1._store_submission(sub_record)
        mock_service.create.assert_called_once_with("sub_test123", sub_record)

    mock_service.reset_mock()
    prompt_record = {"id": "p_test123", "name": "test"}
    with patch.object(v1, "FirestoreService", return_value=mock_service):
        v1._store_prompt(prompt_record)
        mock_service.create.assert_called_once_with("p_test123", prompt_record)
