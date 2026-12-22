"""Public CORS for the JuiceBot2 /agentic bundle (Open Agentic conformance)."""

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)
ORIGIN = {"Origin": "https://example.com"}


def test_agentic_manifest_allows_any_origin():
    response = client.get("/static/agentic/agent-manifest.json", headers=ORIGIN)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert response.headers["cross-origin-resource-policy"] == "cross-origin"
    assert "access-control-allow-credentials" not in response.headers


def test_agentic_preflight():
    response = client.options(
        "/static/agentic/agent-manifest.json",
        headers={
            **ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == "*"
    assert "GET" in response.headers["access-control-allow-methods"]


def test_well_known_discovery():
    response = client.get(
        "/.well-known/nsdeploy/agent-site.json", headers=ORIGIN
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    body = response.json()
    assert body["front_man"] == "juicebot2_front"
    assert body["manifest"].endswith("/static/agentic/agent-manifest.json")


def test_non_agentic_paths_keep_same_origin_corp():
    response = client.get("/health", headers=ORIGIN)
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
    assert response.headers.get("access-control-allow-origin") != "*"
