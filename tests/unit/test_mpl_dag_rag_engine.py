"""Unit & integration tests for ejesse.com Master Prompt Library (Skills + DAG + RAG + SKILL.md)."""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.mpl_dag_orchestrator import (  # noqa: E402
    MASTER_DAG_BLUEPRINTS,
    compile_skill_stack_dag,
)
from backend.mpl_rag_vault import HybridRAGVaultIndex  # noqa: E402
from backend.routes import mpl_engine
from backend.routes import prompts as prompts_route  # noqa: E402

try:
    from mpl.linter import lint_library
    from mpl.models import PromptDefinition
except ImportError:
    lint_library = None  # type: ignore[assignment]
    PromptDefinition = None  # type: ignore[assignment]


class TestMasterPromptLibraryBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest_path = (
            REPO_ROOT / "backend" / "data" / "prompt_library_master_manifest.json"
        )
        cls.manifest = json.loads(cls.manifest_path.read_text(encoding="utf-8"))
        cls.prompts = cls.manifest["prompts"]
        cls.rag = HybridRAGVaultIndex(cls.prompts)

    def test_manifest_100_lint_and_zero_jules_or_collisions(self) -> None:
        self.assertEqual(self.manifest["total_prompts"], 446)
        self.assertEqual(self.manifest["governed_enterprise_skills"], 51)
        if lint_library is not None and PromptDefinition is not None:
            defs = [PromptDefinition.from_dict(p) for p in self.prompts]
            reports, global_errs = lint_library(defs)
            self.assertEqual(global_errs, [])
            self.assertTrue(all(r.ok and r.score == 100 for r in reports))
        jules = [p["id"] for p in self.prompts if ".jules-" in p["id"]]
        self.assertEqual(jules, [])
        reg_ids = [p["metadata"]["registry_id"] for p in self.prompts]
        self.assertEqual(len(reg_ids), len(set(reg_ids)))

    def test_all_51_materialized_skill_md_files_exist(self) -> None:
        skill_dirs = sorted((REPO_ROOT / ".agents" / "skills").glob("*/SKILL.md"))
        self.assertEqual(len(skill_dirs), 51)
        flagship = (
            REPO_ROOT / ".agents" / "skills" / "ejesse-mpl-dag-rag-builder" / "SKILL.md"
        )
        self.assertTrue(flagship.exists())

    def test_hybrid_rag_structural_chunking_and_rrf_scores(self) -> None:
        stats = self.rag.stats()
        self.assertEqual(stats["indexed_prompts"], 446)
        self.assertGreaterEqual(stats["avg_chunk_tokens"], 400)
        self.assertLessEqual(stats["avg_chunk_tokens"], 768)

        res = self.rag.query("hybrid pgvector RRF chunking", top_k=5, include_sql=True)
        self.assertEqual(len(res["hits"]), 5)
        self.assertGreater(res["hits"][0]["rrf_score"], 0.01)
        sql_plan = res["pgvector_sql_plan"]["sql"]
        self.assertIn("$1::vector(768)", sql_plan)
        self.assertIn("$2::text", sql_plan)
        self.assertIn("SET LOCAL hnsw.ef_search = 40;", sql_plan)
        self.assertIn("<VAULT_CONTEXT", res["spotlighted_vault_context"])

    def test_stale_document_poisoning_filter_excludes_superseded(self) -> None:
        superseded_prompt = dict(self.prompts[0])
        superseded_prompt["id"] = "coding.stale-superseded-test"
        superseded_prompt["metadata"] = {
            **superseded_prompt["metadata"],
            "canon_status": "SUPERSEDED",
            "valid_until": "2026-11-01",
        }
        mini_idx = HybridRAGVaultIndex([self.prompts[0], superseded_prompt])
        indexed_ids = {c.prompt_id for c in mini_idx.chunks}
        self.assertIn(self.prompts[0]["id"], indexed_ids)
        self.assertNotIn("coding.stale-superseded-test", indexed_ids)

    def test_all_8_master_dag_blueprints_pass_acyclic_and_pregel_bounds(self) -> None:
        self.assertEqual(len(MASTER_DAG_BLUEPRINTS), 8)
        for bp in MASTER_DAG_BLUEPRINTS:
            verdict = compile_skill_stack_dag(
                steps=bp["steps"],
                mutation_scope=bp["mutation_scope"],
                hops_per_step=bp["hops_per_step"],
                auto_heal=True,
            )
            self.assertEqual(
                verdict["status"],
                "PASS",
                msg=f"Failed blueprint {bp['id']}: {verdict['errors']}",
            )
            self.assertTrue(verdict["is_acyclic"])
            self.assertLessEqual(verdict["recursion_budget"]["b_steps"], 22)
            self.assertLessEqual(verdict["recursion_budget"]["r_limit"], 33)

    def test_dag_auto_heals_seam_and_injects_hitl_gate(self) -> None:
        verdict = compile_skill_stack_dag(
            steps=["autonomous-growth-inbox", "mpl-tri-surface-sync"],
            mutation_scope="external_write",
            hops_per_step=2,
            auto_heal=True,
        )
        self.assertEqual(verdict["status"], "PASS")
        self.assertIn("iso42001-safety-sentinel", verdict["steps"])
        self.assertGreaterEqual(len(verdict["injected_adapters"]), 2)

    def test_dag_cycle_detection_blocks_circular_edges(self) -> None:
        verdict = compile_skill_stack_dag(
            steps=["mpl-prompt-architect", "mpl-skill-forge"],
            explicit_edges=[
                ("mpl-prompt-architect", "mpl-skill-forge"),
                ("mpl-skill-forge", "mpl-prompt-architect"),
            ],
            mutation_scope="read_only",
            auto_heal=False,
        )
        self.assertEqual(verdict["status"], "FAIL")
        self.assertFalse(verdict["is_acyclic"])

    def test_fastapi_routes_and_legacy_jules_alias_redirect(self) -> None:
        idx = prompts_route._prompt_index()
        self.assertIn("coding.jules-add-a-test-suite", idx)
        resolved = idx["coding.jules-add-a-test-suite"]
        self.assertEqual(resolved["id"], "coding.antigravity-add-a-test-suite")

        health_resp = asyncio.run(mpl_engine.mpl_engine_health())
        if hasattr(health_resp, "body"):
            content = json.loads(health_resp.body.decode("utf-8"))
        elif hasattr(health_resp, "content"):
            content = health_resp.content
        else:
            content = health_resp
        if isinstance(content, (bytes, str)):
            content = json.loads(content)
        self.assertEqual(content["total_entries"], 446)
        self.assertTrue(content["ai_disclosure_displayed"])


if __name__ == "__main__":
    unittest.main()
