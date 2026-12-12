"""Unit tests for hardened /api/chat/* Gemini router (auth, model allowlist, bounds, rate limits)."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

repo_root = Path(__file__).resolve().parents[2]
backend_path = repo_root / "backend"
for path in (str(repo_root), str(backend_path)):
    if path not in sys.path:
        sys.path.insert(0, path)

from backend.app import app  # noqa: E402
from backend.routes import chat as chat_routes  # noqa: E402

client = TestClient(app)


def test_create_context_cache_demo_mode(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    chat_routes.reset_rate_limiter()

    response = client.post(
        "/api/chat/cache",
        json={
            "model": "gemini-2.5-pro",
            "contents": ["System instructions and context docs"],
            "ttl_minutes": 10,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "cached"
    assert data["mode"] == "demo"
    assert data["model"] == "gemini-2.5-pro"
    assert data["cache_id"].startswith("cached_context_demo_")


def test_stream_multimodal_chat_demo_mode(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    chat_routes.reset_rate_limiter()

    response = client.post(
        "/api/chat/stream",
        json={
            "messages": [
                {
                    "role": "user",
                    "parts": [{"text": "Hello, testing Gemini streaming!"}],
                }
            ],
            "model": "gemini-2.5-flash",
        },
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert "data:" in response.text
    assert "[DONE]" in response.text


def test_chat_rejects_disallowed_model(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    chat_routes.reset_rate_limiter()

    response = client.post(
        "/api/chat/stream",
        json={
            "messages": [{"role": "user", "parts": [{"text": "hi"}]}],
            "model": "some-unapproved-model",
        },
    )
    assert response.status_code == 400
    assert "Unsupported model" in response.json()["detail"]


def test_chat_fails_closed_when_gemini_key_set_without_chat_api_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    chat_routes.reset_rate_limiter()

    response = client.post(
        "/api/chat/stream",
        json={
            "messages": [{"role": "user", "parts": [{"text": "hi"}]}],
            "model": "gemini-2.5-flash",
        },
    )
    assert response.status_code == 503


def test_chat_requires_valid_bearer_or_api_key_when_configured(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("CHAT_API_KEY", "secret-chat-token")
    chat_routes.reset_rate_limiter()

    payload = {
        "messages": [{"role": "user", "parts": [{"text": "hi"}]}],
        "model": "gemini-2.5-flash",
    }
    unauth = client.post("/api/chat/stream", json=payload)
    assert unauth.status_code == 401

    wrong = client.post(
        "/api/chat/stream",
        json=payload,
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert wrong.status_code == 401

    ok_bearer = client.post(
        "/api/chat/stream",
        json=payload,
        headers={"Authorization": "Bearer secret-chat-token"},
    )
    assert ok_bearer.status_code == 200

    ok_header = client.post(
        "/api/chat/stream",
        json=payload,
        headers={"X-API-Key": "secret-chat-token"},
    )
    assert ok_header.status_code == 200


def test_chat_rate_limiter_returns_429(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    monkeypatch.setenv("CHAT_RATE_LIMIT_PER_MINUTE", "2")
    chat_routes.reset_rate_limiter()

    payload = {
        "messages": [{"role": "user", "parts": [{"text": "rate limit probe"}]}],
        "model": "gemini-2.5-flash",
    }
    assert client.post("/api/chat/stream", json=payload).status_code == 200
    assert client.post("/api/chat/stream", json=payload).status_code == 200
    blocked = client.post("/api/chat/stream", json=payload)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    chat_routes.reset_rate_limiter()


def test_live_chunks_stream_lazily_without_interactions_api():
    """Live chat must not use the rejected Interactions shape or buffer all chunks."""
    consumed = []

    class _Chunk:
        def __init__(self, text):
            self.text = text

    def _stream():
        for text in ("first", "second"):
            consumed.append(text)
            yield _Chunk(text)

    class _Models:
        def generate_content_stream(self, model, contents, config):
            return _stream()

    class _Client:
        models = _Models()

        @property
        def interactions(self):  # pragma: no cover - must never be touched
            raise AssertionError("Interactions API must not be used")

    req = chat_routes.StreamingChatRequest(
        messages=[{"role": "user", "parts": [{"text": "hi"}]}]
    )
    chunks = chat_routes._iter_live_chunks(_Client(), "gemini-4-hydrogen", req)
    assert next(chunks) == "first"
    assert consumed == ["first"]  # second chunk not pulled yet: no buffering
    assert list(chunks) == ["second"]
