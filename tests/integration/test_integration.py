"""End-to-end integration tests for ejesse.com web portal and API workflows."""

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

repo_root = Path(__file__).resolve().parents[2]
backend_path = repo_root / "backend"
for path in (str(repo_root), str(backend_path)):
    if path not in sys.path:
        sys.path.insert(0, path)

from backend.app import app  # noqa: E402

client = TestClient(app)


class TestEjesseEndToEndWorkflow:
    """Verify full visitor and developer workflows across HTML and API routes."""

    def test_visitor_catalog_render_and_consult_flow(self):
        # 1. Load homepage
        home = client.get("/")
        assert home.status_code == 200
        assert "ejesse.com" in home.text

        # 2. Fetch catalog stats & search prompts
        stats = client.get("/api/prompts/stats").json()
        assert stats["canonical_prompts"] >= 389

        listing = client.get("/api/prompts/?ecosystem=ejesse.com&limit=5").json()
        assert listing["total"] >= 1
        prompt_id = listing["prompts"][0]["id"]

        # 3. Inspect prompt & render with example fallback
        detail = client.get(f"/api/prompts/{prompt_id}")
        assert detail.status_code == 200

        rendered = client.post(
            f"/api/prompts/{prompt_id}/render",
            json={"variables": {}, "use_examples_as_fallback": True},
        )
        assert rendered.status_code == 200
        assert rendered.json()["character_count"] > 0

        # 4. Submit consultation & retrieve it
        consult = client.post(
            "/api/v1/consultations",
            json={
                "topic": "Security & Governance",
                "query": "Audit FastAPI endpoints and implement instant rollback",
            },
        )
        assert consult.status_code == 201
        cid = consult.json()["id"]

        os.environ["LEADS_API_KEY"] = "test-leads-key"
        fetched = client.get(
            f"/api/v1/consultations/{cid}",
            headers={"X-API-Key": "test-leads-key"},
        )
        assert fetched.status_code == 200
        assert fetched.json()["id"] == cid

        # 5. Verify health & release ledger agree
        health = client.get("/health").json()
        release = client.get("/api/release").json()
        assert health["status"] == "healthy"
        assert health["version"] == release["current"]["version"]
