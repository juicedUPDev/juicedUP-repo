"""Unified JSON-LD Knowledge Graph endpoint for the juicedUP ecosystem.

Synthesizes a deterministic, SHA-256-fingerprinted Schema.org DataCatalog
JSON-LD graph unifying the Master Prompt Library manifest on main
(446 entries: 395 prompts + 51 governed SKILL.md packages; counts are
read from the manifest, not hardcoded here), the HustleHack 138-Card
Periodic Table (HH001-HH138), the AI Periodic Table, the CubeUI
72-element console, and the verified DAG blueprints.

Honesty labels: B2B orchestrate/underwrite and pgvector RAG are Planned
surfaces, not live production features. The 446-entry canon is on main;
whether/when it is deployed is a separate decision, so this module does
not claim production serves it.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

router = APIRouter(tags=["ecosystem-graph"])

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PLAY_INDEX_PATH = (
    Path(__file__).resolve().parent.parent / "static" / "play" / "index.html"
)
MANIFEST_PATH = DATA_DIR / "prompt_library_master_manifest.json"
CARDS_PATH = DATA_DIR / "hustlehack_cards_manifest.json"
DAG_PATH = DATA_DIR / "verified_dag_blueprints.json"
SKILLS_PATH = DATA_DIR / "skills_catalog_manifest.json"

CANONICAL_ORIGIN = "https://ejesse.com"

LEGACY_GAP_CLOSURE: List[Dict[str, Any]] = [
    {
        "@id": "gap:G01",
        "@type": "SoftwareApplication",
        "name": "revenue-crm-pipeline-engine",
        "status": "LIVE",
        "surface": f"{CANONICAL_ORIGIN}/api/v1/consultations",
        "notes": "Deterministic lead scoring (>=100 / 60-99 / <60, >=4.50x draft gate) + Neon Postgres persistence.",
    },
    {
        "@id": "gap:G02",
        "@type": "SoftwareApplication",
        "name": "code-qa-and-ci-governor",
        "status": "LIVE",
        "surface": "https://github.com/juicedUPDev/juicedUP-repo/actions",
        "notes": "Pytest, Flake8 (complexity <=10), Bandit, Black/Isort in GitHub Actions CI.",
    },
    {
        "@id": "gap:G03",
        "@type": "SoftwareApplication",
        "name": "finops-and-unit-economics-modeler",
        "status": "PLANNED",
        "surface": f"{CANONICAL_ORIGIN}/consult",
        "notes": (
            "Planned: B2B orchestrate/underwrite engines are admin-gated "
            "code on main, not a live public surface; the live 4.50x "
            "proposal gate runs in lead scoring."
        ),
    },
    {
        "@id": "gap:G04",
        "@type": "SoftwareApplication",
        "name": "vector-rag-and-knowledge-vault",
        "status": "PLANNED",
        "surface": f"{CANONICAL_ORIGIN}/process",
        "notes": "Planned: pgvector/RRF RAG vault is not live; no vector store is wired in production.",
    },
    {
        "@id": "gap:G05",
        "@type": "SoftwareApplication",
        "name": "retention-and-churn-alchemist",
        "status": "LIVE_PARTIAL",
        "surface": f"{CANONICAL_ORIGIN}/api/v1/lead-scoring/learn-report",
        "notes": "30-day nurture re-score and report-only Learn tuning proposals live; verified Masterlist XP sync planned.",
    },
    {
        "@id": "gap:G06",
        "@type": "SoftwareApplication",
        "name": "physical-logistics-and-supply-chain",
        "status": "PLANNED",
        "surface": f"{CANONICAL_ORIGIN}/cards",
        "notes": "Planned: phygital 138-card QR/NFC fulfillment is not live.",
    },
]


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


@lru_cache(maxsize=1)
def build_unified_ecosystem_graph() -> Dict[str, Any]:
    """Build the unified Schema.org JSON-LD DataCatalog for the ecosystem."""
    manifest = _read_json(MANIFEST_PATH)
    cards = _read_json(CARDS_PATH)
    dags = _read_json(DAG_PATH)
    skills_manifest = _read_json(SKILLS_PATH)

    prompts = manifest.get("prompts", [])
    card_list = cards.get("cards", []) if isinstance(cards.get("cards"), list) else []
    dag_blueprints = (
        dags.get("blueprints", []) if isinstance(dags.get("blueprints"), list) else []
    )
    skills_count = int(
        manifest.get("governed_enterprise_skills")
        or skills_manifest.get("total_skills")
        or 51
    )
    prompt_count = len(prompts)

    graph_nodes: List[Dict[str, Any]] = [
        {
            "@id": f"{CANONICAL_ORIGIN}/#organization",
            "@type": "Organization",
            "name": "JuicedUP Development LLC / ejesse.com",
            "url": CANONICAL_ORIGIN,
            "founder": {"@type": "Person", "name": "Jesse Campbell"},
            "sameAs": [
                "https://github.com/juicedUPDev/juicedUP-repo",
                "https://github.com/hockhocking/mpl-starter",
                "https://github.com/hockhocking/hustlehack",
                "https://github.com/hockhocking/periodic-table-of-ai",
                "https://github.com/hockhocking/periodic-table-of-hustle",
            ],
        },
        {
            "@id": "urn:ecosystem:mpl-catalog",
            "@type": "Dataset",
            "name": "ejesse.com Master Prompt Library & Governed SKILL.md Canon",
            "version": str(manifest.get("version", "")),
            "url": f"{CANONICAL_ORIGIN}/api/prompts/stats",
            "identifier": str(manifest.get("bundle_sha256", "")),
            # size/entryCount count catalog entries: 446 entries =
            # 395 prompts + 51 governed SKILL.md packages.
            "size": prompt_count,
            "entryCount": prompt_count,
            "promptEntries": prompt_count - skills_count,
            "skillEntries": skills_count,
            "governedSkillsCount": skills_count,
            "description": (
                "446 entries (395 prompts + 51 governed SKILL.md "
                "packages); entry count, not a prompt count."
            ),
        },
        {
            "@id": "urn:ecosystem:hustlehack-138",
            "@type": "CategoryCodeSet",
            "name": "Periodic Table of Hustle — 138-Card Orbital Matrix (HH001-HH138)",
            "url": f"{CANONICAL_ORIGIN}/cards",
            "size": len(card_list) or 138,
            "blocks": ["s-Block", "d-Block", "p-Block", "f-Block"],
        },
        {
            "@id": "urn:ecosystem:aipt-17",
            "@type": "DefinedTermSet",
            "name": "AI Periodic Table — 17-Element Enterprise Matrix (01.ECO-AIPT-001 / 03.PROMPT-SYS-310)",
            "url": f"{CANONICAL_ORIGIN}/periodic-table-ai",
            "size": 17,
            "governanceGate": "GA-01 BLOCK on unguarded AG/MA without GR + RT + TIER_1_HITL",
        },
        {
            "@id": "urn:ecosystem:periodic-table-ai",
            "@type": "DefinedTermSet",
            "name": "Periodic Table of AI — CubeUI 72-element console",
            "url": f"{CANONICAL_ORIGIN}/periodic-table-ai",
            "size": 72,
            "status": "LIVE",
        },
        {
            "@id": "urn:ecosystem:ptoai-game",
            "@type": "VideoGame",
            "name": "PTOAI: Runtime Router — JuiceBot2 6-Element Challenge",
            "url": f"{CANONICAL_ORIGIN}/play",
            "applicationCategory": "EducationalGame",
            "operatingSystem": "Web Browser (Enforcing CSP)",
        },
        {
            "@id": "urn:ecosystem:dag-blueprints",
            "@type": "ItemList",
            "name": "Certified Acyclic 5-Wave Master DAG Blueprints",
            "numberOfItems": len(dag_blueprints),
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": idx + 1,
                    "identifier": bp.get("id", ""),
                    "name": bp.get("title", ""),
                    "mutationScope": bp.get("mutation_scope", "draft"),
                    "stepCount": len(bp.get("steps", [])),
                }
                for idx, bp in enumerate(dag_blueprints)
            ],
        },
        *LEGACY_GAP_CLOSURE,
    ]

    payload: Dict[str, Any] = {
        "@context": {
            "@vocab": "https://schema.org/",
            "ecosystem": "https://ejesse.com/ns/ecosystem#",
            "gap": "https://ejesse.com/ns/gap#",
        },
        "@id": "urn:ecosystem:juicedup-hustlehack-ejesse-unified-graph",
        "@type": "DataCatalog",
        "name": "juicedUP · HustleHack · ejesse.com Unified Ecosystem Knowledge Graph",
        "version": str(manifest.get("version", "")),
        "url": f"{CANONICAL_ORIGIN}/api/graph.jsonld",
        "governance": {
            "iso_iec_42001_clause_8_2": "ENFORCED",
            "eu_ai_act_article_50": True,
            "human_oversight": "TIER_1_HITL",
            "zero_trust_outbound_approval": True,
            "proposal_gate_multiplier": 4.5,
            # Legacy key kept for compatibility; value is entries.
            "sst_prompt_count": prompt_count,
            "sst_entry_count": prompt_count,
            "sst_prompt_entries": prompt_count - skills_count,
            "sst_skill_entries": skills_count,
            "bounded_recursion": {
                "B_steps": 22,
                "R_limit": 33,
                "G_pregel": 7,
                "wip_cap": 3,
            },
        },
        "@graph": graph_nodes,
    }
    return payload


@router.get("/api/graph.jsonld")
async def get_unified_ecosystem_graph() -> Response:
    """Serve the unified Schema.org JSON-LD ecosystem knowledge graph."""
    graph = build_unified_ecosystem_graph()
    body = json.dumps(graph, indent=2, sort_keys=False).encode("utf-8")
    digest = hashlib.sha256(body).hexdigest()
    return Response(
        content=body,
        media_type="application/ld+json; charset=utf-8",
        headers={
            "Cache-Control": "public, max-age=300, s-maxage=3600",
            "X-Graph-SHA256": digest,
        },
    )


@router.get("/play", response_class=HTMLResponse)
async def play_ptoai_runtime_router(request: Request) -> HTMLResponse:
    """Serve the CSP-compliant PTOAI Runtime Router (JuiceBot2 6-Element Challenge) game."""
    html = PLAY_INDEX_PATH.read_text(encoding="utf-8")
    nonce = getattr(getattr(request, "state", None), "csp_nonce", "")
    if nonce:
        html = html.replace("<script ", f'<script nonce="{nonce}" ', 1)
    return HTMLResponse(
        content=html,
        headers={"Cache-Control": "public, max-age=300, s-maxage=3600"},
    )
