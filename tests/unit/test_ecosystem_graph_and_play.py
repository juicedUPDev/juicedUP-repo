"""Unit tests for the unified /api/graph.jsonld knowledge graph and CSP-compliant /play game surface."""

from __future__ import annotations

import asyncio
import json
import re
import types
import unittest
from pathlib import Path

from backend.routes import ecosystem_graph

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class TestEcosystemGraphAndPlay(unittest.TestCase):
    def test_unified_jsonld_graph_structure_and_counts(self) -> None:
        resp = asyncio.run(ecosystem_graph.get_unified_ecosystem_graph())
        self.assertEqual(resp.media_type, "application/ld+json; charset=utf-8")
        self.assertIn("x-graph-sha256", {k.lower() for k in resp.headers.keys()})

        payload = json.loads(resp.body.decode("utf-8"))
        self.assertEqual(payload["@type"], "DataCatalog")
        self.assertTrue(payload["governance"]["eu_ai_act_article_50"])
        self.assertEqual(payload["governance"]["human_oversight"], "TIER_1_HITL")

        nodes_by_id = {n["@id"]: n for n in payload["@graph"]}
        self.assertEqual(nodes_by_id["urn:ecosystem:mpl-catalog"]["size"], 446)
        self.assertEqual(
            nodes_by_id["urn:ecosystem:mpl-catalog"]["governedSkillsCount"], 51
        )
        self.assertEqual(nodes_by_id["urn:ecosystem:hustlehack-138"]["size"], 138)
        self.assertEqual(nodes_by_id["urn:ecosystem:aipt-17"]["size"], 17)
        self.assertEqual(
            nodes_by_id["urn:ecosystem:dag-blueprints"]["numberOfItems"], 8
        )
        self.assertEqual(payload["governance"]["sst_prompt_count"], 446)
        # 446 entries = 395 prompts + 51 governed SKILL.md packages.
        self.assertEqual(payload["governance"]["sst_entry_count"], 446)
        self.assertEqual(payload["governance"]["sst_prompt_entries"], 395)
        self.assertEqual(payload["governance"]["sst_skill_entries"], 51)
        mpl = nodes_by_id["urn:ecosystem:mpl-catalog"]
        self.assertEqual(mpl["entryCount"], 446)
        self.assertEqual(mpl["promptEntries"], 395)
        self.assertEqual(mpl["skillEntries"], 51)
        self.assertEqual(payload["governance"]["human_oversight"], "TIER_1_HITL")

        # 446-entry canon is on main (manifest count); B2B/RAG stay Planned.
        self.assertEqual(nodes_by_id["urn:ecosystem:periodic-table-ai"]["size"], 72)
        # B2B orchestrate + vector RAG are Planned, not live surfaces.
        self.assertEqual(nodes_by_id["gap:G03"]["status"], "PLANNED")
        self.assertEqual(nodes_by_id["gap:G04"]["status"], "PLANNED")
        for gap_id in (
            "gap:G01",
            "gap:G02",
            "gap:G03",
            "gap:G04",
            "gap:G05",
            "gap:G06",
        ):
            self.assertIn(gap_id, nodes_by_id)

    def test_play_route_is_csp_compliant_and_injects_nonce(self) -> None:
        play_dir = REPO_ROOT / "backend" / "static" / "play"
        self.assertTrue((play_dir / "index.html").exists())
        self.assertTrue((play_dir / "ptoai-game.css").exists())
        self.assertTrue((play_dir / "ptoai-game.js").exists())

        fake_req = types.SimpleNamespace(
            state=types.SimpleNamespace(csp_nonce="testnonce123")
        )
        resp = asyncio.run(ecosystem_graph.play_ptoai_runtime_router(fake_req))  # type: ignore[arg-type]
        html = resp.body.decode("utf-8")

        self.assertIn('nonce="testnonce123"', html)
        self.assertIn("/static/play/ptoai-game.css", html)
        self.assertIn("/static/play/ptoai-game.js", html)
        self.assertEqual(re.findall(r'\sstyle="[^"]*"', html), [])
        self.assertEqual(re.findall(r"<style\b", html, flags=re.I), [])
        self.assertEqual(re.findall(r"\son[a-z]+=", html, flags=re.I), [])


if __name__ == "__main__":
    unittest.main()
