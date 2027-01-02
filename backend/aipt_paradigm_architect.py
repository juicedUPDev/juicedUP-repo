"""AI Periodic Table Paradigm Architect (01.ECO-AIPT-001 / 03.PROMPT-SYS-310).

Evaluates AI system designs against the canonical 17-Element AI Periodic Table
(4 complexity rows x 5 functional families), enforces GA-01 BLOCK whenever
Agents (AG) or Multi-Agent Systems (MA) lack Guardrails (GR), Red Teaming (RT),
and TIER_1_HITL human review gates, maintains strict currency neutrality via
integer basis points (`_bps`) and Trinity Mosaic bounds (`1 <= C, A, P <= 10`,
`C + A + P <= 24`), and compiles acyclic 5-Wave SkillStackPlans (`Wave 0`..`Wave 4`)
synchronized with the Master Prompt Library SST and Google Workspace.

Canonical Registry Slot:
- `03.PROMPT-SYS-310` (`meta.aipt-paradigm-sync-310` / `AIPT-001`), replacing
  legacy colliding reference `03.PROMPT-SYS-280` (`coding.neuro-connectome-280`).
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from collections import deque
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

try:
    from backend.data.periodic_table_ai import (
        COMPLEXITY_ROWS,
        ELEMENTS_BY_SYMBOL,
        FUNCTIONAL_FAMILIES,
        compute_catalog_sha256,
        compute_trinity_mosaic,
    )
except ImportError:
    from data.periodic_table_ai import (  # type: ignore[no-redef]
        COMPLEXITY_ROWS,
        ELEMENTS_BY_SYMBOL,
        FUNCTIONAL_FAMILIES,
        compute_catalog_sha256,
        compute_trinity_mosaic,
    )

DIRECTIVE_ID = "01.ECO-AIPT-001"
REGISTRY_ID = "03.PROMPT-SYS-310"
PROMPT_ID = "meta.aipt-paradigm-sync-310"
LEGACY_COLLIDING_SLOT = "03.PROMPT-SYS-280"
DEFAULT_EMBEDDING_DIMENSIONS = 768
DEFAULT_RRF_K_CONSTANT = 60
DEFAULT_MUTEX_TIMEOUT_MS = 30_000
DEFAULT_SYNERGY_GATE_BPS = 45_000  # 4.50x = 45,000 bps (1.00x = 10,000 bps)

MAX_B_STEPS = 22
MAX_R_LIMIT = 33
CANONICAL_G_PREGEL = 7

_FIAT_SYMBOL_RE = re.compile(r"[$€£¥]")
_FORMULA_PREFIX_CHARS = ("=", "+", "-", "@")

# Canonical 6-Pillar Ecosystem & B2B Lead Scoring Automation DAG
# Grounded in B2B Lead Scoring Automation-2026-12-23-141733.pdf & PROCESS_DAG.md
ECOSYSTEM_B2B_DAG_PILLARS: List[Dict[str, Any]] = [
    {
        "pillar_id": "PILLAR-01",
        "name": "ejesse.com — Digital HQ & Authority",
        "orbital_block": "d-Block",
        "council_owner": "AA-01",
        "aipt_elements": ["PR", "LG", "SM", "FW", "IN"],
        "nodes": [
            {
                "id": "EJ-01",
                "label": "Next.js App Router (Node 24) · 3D CubeUI (R3F)",
                "status": "STAGED_Q3_2027",
                "surface": "ejesse-website / /cubeui",
            },
            {
                "id": "EJ-02",
                "label": "Bento-Box UI (01 Index, 02 Nodes, 03 Bib, 04 Hall of Fame)",
                "status": "LIVE",
                "surface": "ejesse.com / Sites Control Plane",
            },
            {
                "id": "EJ-03",
                "label": "Cyber-Organic Tailwind & Bento OS CSS Tokens (#0A0C10 / #161B22)",
                "status": "LIVE",
                "surface": "backend/static/styles.css",
            },
            {
                "id": "EJ-04",
                "label": "FastAPI Dynamic Lead Scoring Router (<10000_score_bps -> /hustlehack/resources)",
                "status": "LIVE",
                "surface": "backend/lead_scoring.py",
            },
            {
                "id": "EJ-05",
                "label": "Enterprise B2B Track (>=100 pts -> /consult + b2b-escalation)",
                "status": "LIVE",
                "surface": "POST /api/v1/consultations",
            },
            {
                "id": "EJ-06",
                "label": "JSON-LD @graph Entity Schemas & GA4 / Vercel Speed Insights",
                "status": "LIVE",
                "surface": "backend/templates/index.html",
            },
        ],
    },
    {
        "pillar_id": "PILLAR-02",
        "name": "juicedUP — High-Impact Venture Engine",
        "orbital_block": "p-Block",
        "council_owner": "BA-01",
        "aipt_elements": ["PR", "M", "SM", "SY"],
        "nodes": [
            {
                "id": "JU-01",
                "label": "ToFu Media Engine (@JuicedUpDevelopment · Shorts/TikTok/Reels)",
                "status": "ACTIVE",
                "surface": "04_Media_and_Assets",
            },
            {
                "id": "JU-02",
                "label": "Automated Trend Scraping & Inbound Intake",
                "status": "ACTIVE",
                "surface": "Daily AI News Briefs Flow",
            },
            {
                "id": "JU-03",
                "label": "100 eBay Arbitrage Strategies & 50 Card Sorting Workflows",
                "status": "LIVE",
                "surface": "HustleHack_Masterlist",
            },
            {
                "id": "JU-04",
                "label": "Community Hype & Product Drop Sprints (Mode A p-Block)",
                "status": "LIVE",
                "surface": "Chain 03 Sprint Factory",
            },
        ],
    },
    {
        "pillar_id": "PILLAR-03",
        "name": "HustleHack — Tactical Growth Lab (138-Card OS)",
        "orbital_block": "d-Block",
        "council_owner": "GA-01",
        "aipt_elements": ["PR", "EM", "VX", "RG", "GR"],
        "nodes": [
            {
                "id": "HH-01",
                "label": "138-Card Collectible Taxonomy (Series 100–700 · HH001–HH138)",
                "status": "LIVE",
                "surface": "backend/routes/cards.py",
            },
            {
                "id": "HH-02",
                "label": "HH001 Earned Capstone (25000_bps) & HH138 Apex Legendary",
                "status": "LIVE",
                "surface": "hustlehack_cards_manifest.json",
            },
            {
                "id": "HH-03",
                "label": "HH050 Unlocks HH126 Juice Mode & Secret Juice Tier",
                "status": "LIVE",
                "surface": "periodic_table_ai.py",
            },
            {
                "id": "HH-04",
                "label": "Stack Engine Multiplier Protocol (>= 45000_bps / 4.50x B2B Gate)",
                "status": "LIVE",
                "surface": "backend/lead_scoring.py",
            },
            {
                "id": "HH-05",
                "label": "13,800 Max XP Ledger (Zero-NaN Masterlist & WIP <= 3 Cap)",
                "status": "LIVE",
                "surface": "Hustle_Hack_HQ.xlsx",
            },
        ],
    },
    {
        "pillar_id": "PILLAR-04",
        "name": "Scripts, Automation & Engine Runtime",
        "orbital_block": "f-Block",
        "council_owner": "GA-01 > AA-01 > BA-01",
        "aipt_elements": ["FC", "VX", "RG", "FW", "AG", "GR", "RT", "MA", "IN", "TH"],
        "nodes": [
            {
                "id": "RT-01",
                "label": "FastMCP Streamable HTTP (/mcp Gateway)",
                "status": "LIVE",
                "surface": "backend/app.py",
            },
            {
                "id": "RT-02",
                "label": "PostgreSQL 16 + pgvector(768) HNSW + JSONB GIN + Hybrid RRF(k=60)",
                "status": "LIVE",
                "surface": "Neon Postgres + lead_store.py",
            },
            {
                "id": "RT-03",
                "label": "Automated 4-Tier QA Testing (Unit, API, E2E, WCAG AA)",
                "status": "LIVE",
                "surface": "tests/ + audit_bento_tokens.py",
            },
            {
                "id": "RT-04",
                "label": "Code.gs Middleware (dailyProgressUpdate, onEdit HH126, sendDailyReminder, weeklyPlanningEmail)",
                "status": "BUILT_STAGED",
                "surface": "integrations/Code_B2B_AIPT.gs",
            },
            {
                "id": "RT-05",
                "label": "LockService (30000 ms Mutex) & HMAC-SHA256 Webhook Verification",
                "status": "LIVE",
                "surface": "Code_B2B_AIPT.gs + periodic_table_ai.py",
            },
            {
                "id": "RT-06",
                "label": "AppSheet 5-Table Platform (Offline Loadouts, Delta Sync, B2B Escalation Bot)",
                "status": "ACTIVE",
                "surface": "Operations & B2B Tracker Sheet",
            },
            {
                "id": "RT-07",
                "label": "AI Council Governance Triad (GA-01 > AA-01 > BA-01)",
                "status": "LIVE",
                "surface": "aipt_paradigm_architect.py",
            },
        ],
    },
    {
        "pillar_id": "PILLAR-05",
        "name": "@Workspace & Native Google Tools",
        "orbital_block": "s-Block",
        "council_owner": "GA-01",
        "aipt_elements": ["FC", "AG", "GR", "IN"],
        "nodes": [
            {
                "id": "WS-01",
                "label": "@Workspace Core (CardService Add-On, StudioFlows DAGs, Gemini Spark Daemons)",
                "status": "ACTIVE",
                "surface": "6 Studio Flows + 07:00 Spark Routine",
            },
            {
                "id": "WS-02",
                "label": "@Gmail Inbound Lead Triage & Zero-Trust Tier-1 Approval Drafts",
                "status": "LIVE",
                "surface": "Resend alerts@ejesse.com + Draft Gate",
            },
            {
                "id": "WS-03",
                "label": "@Google Drive 6-Tier Masterlists, DDL Archives & Webhook Receivers",
                "status": "LIVE",
                "surface": "HustleHack HQ (Tiers 01–06)",
            },
            {
                "id": "WS-04",
                "label": "@Google Docs Automated B2B Enterprise Proposal Drafts (>= 45000_bps)",
                "status": "BUILT_STAGED",
                "surface": "b2b_automation_orchestrator.py",
            },
            {
                "id": "WS-05",
                "label": "@Google Tasks (24h Quick Wins & Morning Priority) & @Google Keep Snippets",
                "status": "BUILT_STAGED",
                "surface": "b2b_automation_orchestrator.py",
            },
        ],
    },
    {
        "pillar_id": "PILLAR-06",
        "name": "External Multi-Tool Operations",
        "orbital_block": "p-Block",
        "council_owner": "BA-01",
        "aipt_elements": ["FC", "RG", "SY", "GR"],
        "nodes": [
            {
                "id": "EX-01",
                "label": "@Airtable B2B Deal Pipeline, Velocity Scoring & Escalation Queue",
                "status": "BUILT_STAGED",
                "surface": "b2b_automation_orchestrator.py",
            },
            {
                "id": "EX-02",
                "label": "@Linear Issue DAGs (P-JUI-3) & 4-Tier QA Post-Mortem Logging",
                "status": "BUILT_STAGED",
                "surface": "antigravity_guardian.py allowlist",
            },
            {
                "id": "EX-03",
                "label": "@Canva Brand Kit Pitch Decks & 7-Day Content Sprint Collateral",
                "status": "BUILT_STAGED",
                "surface": "pre_stage_canva_deck=true (DRAFT_ONLY)",
            },
            {
                "id": "EX-04",
                "label": "@Dropbox Client Submission Requests & Raw Video/Audio Archive",
                "status": "PLANNED_PHASE2",
                "surface": "External Media Intake",
            },
            {
                "id": "EX-05",
                "label": "@Gemini Notebook (NotebookLM) Multi-Source Grounding & Taxonomy Lab RAG",
                "status": "ACTIVE",
                "surface": "Prompt Engineering Lab",
            },
        ],
    },
]

_ROW_FILTER_MAP: Dict[str, Optional[int]] = {
    "ALL": None,
    "ROW_1_PRIMITIVES": 1,
    "ROW_2_COMPOSITIONS": 2,
    "ROW_3_DEPLOYMENT": 3,
    "ROW_4_EMERGING": 4,
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
}


def sanitize_untrusted_xml_payload(raw_payload: str) -> str:
    """Entity-escape untrusted `<user_payload>` text so embedded tags never execute."""
    return html.escape(str(raw_payload or ""), quote=True)


def sanitize_sheet_cell(value: Any) -> Any:
    """Prefix strings starting with `=`, `+`, `-`, or `@` with `'` per 03.PROMPT-SYS-310."""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip()
    if stripped and stripped.startswith(_FORMULA_PREFIX_CHARS):
        return "'" + value
    return value


def wrap_iferror_formula(inner_expr: str, fallback: str = "0") -> str:
    """Wrap an Excel/Sheets rollup formula in `=IFERROR(..., fallback)`."""
    cleaned = inner_expr.strip()
    if cleaned.startswith("="):
        cleaned = cleaned[1:].strip()
    return f"=IFERROR({cleaned}, {fallback})"


def multiplier_to_bps(multiplier: float) -> int:
    """Convert a floating-point multiplier (e.g. `4.50`) to integer basis points (`45000`)."""
    return int(round(float(multiplier) * 10_000))


def check_currency_neutrality(payload: Mapping[str, Any]) -> List[str]:
    """Verify governed numeric/telemetry dicts carry integer `_bps` fields and zero fiat symbols."""
    violations: List[str] = []
    for key, val in payload.items():
        if isinstance(val, str) and _FIAT_SYMBOL_RE.search(val):
            violations.append(
                f"Field '{key}' contains prohibited fiat currency symbol: {val!r}"
            )
        if key.endswith("_bps") and not isinstance(val, int):
            violations.append(
                f"Basis-point field '{key}' must be an integer, got {type(val).__name__}"
            )
    return violations


def verify_dag_acyclic(waves: Sequence[Mapping[str, Any]]) -> Tuple[bool, List[str]]:
    """Run Kahn's topological sort over wave dependency edges to guarantee zero cycles."""
    node_ids = [str(w["wave_id"]) for w in waves]
    in_degree: Dict[str, int] = {nid: 0 for nid in node_ids}
    adj: Dict[str, List[str]] = {nid: [] for nid in node_ids}

    for w in waves:
        nid = str(w["wave_id"])
        for dep in w.get("depends_on", []):
            dep_str = str(dep)
            if dep_str not in in_degree:
                return False, []
            adj[dep_str].append(nid)
            in_degree[nid] += 1

    queue: deque[str] = deque(nid for nid in node_ids if in_degree[nid] == 0)
    topo_order: List[str] = []
    while queue:
        curr = queue.popleft()
        topo_order.append(curr)
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    return len(topo_order) == len(node_ids), topo_order


def compile_acyclic_skill_stack_plan(
    staged_symbols: Sequence[str],
    *,
    mutex_timeout_ms: int = DEFAULT_MUTEX_TIMEOUT_MS,
    synergy_gate_bps: int = DEFAULT_SYNERGY_GATE_BPS,
    embedding_dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
    rrf_k_constant: int = DEFAULT_RRF_K_CONSTANT,
    tier_1_hitl: bool = True,
) -> Dict[str, Any]:
    """Compile a deduplicated, topologically verified 5-Wave (`Wave 0`..`Wave 4`) SkillStackPlan."""
    valid_symbols: List[str] = []
    for sym in staged_symbols:
        clean = str(sym or "").strip().upper()
        if clean in ELEMENTS_BY_SYMBOL and clean not in valid_symbols:
            valid_symbols.append(clean)

    # Deduplicated assignment: each element executes in exactly one canonical wave
    assigned: set[str] = set()

    def _pick(predicate) -> List[str]:
        picked: List[str] = []
        for s in valid_symbols:
            if s not in assigned and predicate(ELEMENTS_BY_SYMBOL[s]):
                picked.append(s)
                assigned.add(s)
        return picked

    wave1_els = _pick(lambda el: el["row"] == 1)
    wave2_els = _pick(lambda el: el["row"] == 2 and el["family"] != "G4")
    wave3_els = _pick(lambda el: el["row"] == 3 and el["family"] != "G4")
    wave4_els = _pick(lambda el: el["row"] == 4 or el["family"] == "G4")

    waves: List[Dict[str, Any]] = [
        {
            "wave": 0,
            "wave_id": "W0_MUTEX_PREFLIGHT",
            "name": "Wave 0 · LockService Mutex, SHA-256 SST Pin & Kill Switch Check",
            "depends_on": [],
            "elements": [],
            "bound_skills": ["antigravity-workspace-mesh", "mpl-tri-surface-sync"],
            "mutex_timeout_ms": int(mutex_timeout_ms),
            "step_cost": 2,
            "actions": [
                f"Acquire LockService script mutex ({int(mutex_timeout_ms)} ms window) before registry read/write",
                "Verify OMEGA-KILL-SWITCH-V1 state == ARMED_NOMINAL and pin ?bundle_sha256= manifest digest",
                "Confirm canonical slot 03.PROMPT-SYS-310 (meta.aipt-paradigm-sync-310) active",
            ],
        },
        {
            "wave": 1,
            "wave_id": "W1_PRIMITIVES_INTAKE",
            "name": "Wave 1 · Row 1 Primitives & Zero-Trust XML Intake Quarantine",
            "depends_on": ["W0_MUTEX_PREFLIGHT"],
            "elements": wave1_els,
            "bound_skills": ["mpl-prompt-architect", "gemini-api-dev"],
            "step_cost": 3,
            "actions": [
                "Entity-escape untrusted visitor briefs inside <untrusted_input_boundary><user_payload>",
                f"Generate {int(embedding_dimensions)}-dim dense query vectors where retrieval is active",
                "Normalize consultation intake fields (role, company_size, timeline, signals_24h)",
            ],
        },
        {
            "wave": 2,
            "wave_id": "W2_COMPOSITIONS_RRF",
            "name": "Wave 2 · Row 2 Compositions, pgvector Hybrid RRF & FastMCP Binding",
            "depends_on": ["W1_PRIMITIVES_INTAKE"],
            "elements": wave2_els,
            "bound_skills": ["mpl-rag-vault-custodian", "omega-card-pipeline"],
            "step_cost": 4,
            "actions": [
                f"Execute PostgreSQL 16 pgvector({int(embedding_dimensions)}) HNSW + BM25 RRF (k={int(rrf_k_constant)}) retrieval",
                "Evaluate HustleHack 138-card canon & Stack Engine synergy in integer _bps",
                "Persist idempotent intake record to Neon Postgres durable lead store",
            ],
        },
        {
            "wave": 3,
            "wave_id": "W3_SCORING_ORCHESTRATION",
            "name": "Wave 3 · Row 3 Deterministic Lead Scoring, Underwriting & Routing",
            "depends_on": ["W2_COMPOSITIONS_RRF"],
            "elements": wave3_els,
            "bound_skills": [
                "ejesse-deal-underwriter",
                "mpl-business-playbook",
                "skill-chain-verifier",
            ],
            "step_cost": 5,
            "actions": [
                "Compute deterministic B2B lead score (Fit + Intent + Velocity - Risk) + 03.PROMPT-SYS-139 rubric",
                "Route >=100 pts to /consult (b2b-escalation), 60-99 pts to morning-priority, <60 pts to /hustlehack/resources",
                f"Enforce synergy_gate_bps >= {int(synergy_gate_bps)} (4.50x) before allowing automated proposal draft generation",
            ],
        },
        {
            "wave": 4,
            "wave_id": "W4_G4_SENTINEL_HITL",
            "name": "Wave 4 · G4 Validation, Cross-Surface Draft Staging & Tier 1 HITL Lock",
            "depends_on": ["W3_SCORING_ORCHESTRATION"],
            "elements": wave4_els,
            "bound_skills": [
                "iso42001-safety-sentinel",
                "juiceflow-appsheet-ops",
                "bento-os-design-guardian",
            ],
            "step_cost": 4,
            "tier_1_hitl_gate": bool(tier_1_hitl),
            "actions": [
                "Run GA-01 > AA-01 > BA-01 council precedence check, ZEMT-1 secret/pricing redaction, and 4-vector red-team assertions",
                "Stage DRAFT_ONLY artifacts across @Gmail, @Google Docs, AppSheet, @Google Tasks, @Airtable, @Linear, and @Canva",
                "Halt all outbound sends and production mutations behind approval_required_for_outbound = True (TIER_1_HITL)",
            ],
        },
    ]

    is_acyclic, topo_order = verify_dag_acyclic(waves)
    b_steps = sum(int(w["step_cost"]) for w in waves) + 2  # +2 teardown checkpoint
    r_limit = int(math.floor(1.5 * b_steps))

    plan_payload = {
        "directive_id": DIRECTIVE_ID,
        "registry_id": REGISTRY_ID,
        "prompt_id": PROMPT_ID,
        "is_acyclic": is_acyclic,
        "topological_order": topo_order,
        "synergy_gate_bps": int(synergy_gate_bps),
        "mutex_timeout_ms": int(mutex_timeout_ms),
        "embedding_dimensions": int(embedding_dimensions),
        "rrf_k_constant": int(rrf_k_constant),
        "tier_1_hitl_enforced": bool(tier_1_hitl),
        "recursion_budget": {
            "B_steps": b_steps,
            "max_B_steps": MAX_B_STEPS,
            "R_limit": r_limit,
            "max_R_limit": MAX_R_LIMIT,
            "G_pregel": CANONICAL_G_PREGEL,
            "within_bounds": b_steps <= MAX_B_STEPS and r_limit <= MAX_R_LIMIT,
        },
        "waves": waves,
    }
    plan_sha256 = hashlib.sha256(
        json.dumps(plan_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    plan_payload["plan_sha256"] = plan_sha256
    return plan_payload


def _normalize_elements(
    elements: Sequence[str],
    row_filter: Optional[int],
    allowed_families: Any,
) -> Tuple[List[str], List[str], List[str]]:
    normalized: List[str] = []
    unknown: List[str] = []
    filtered_out: List[str] = []
    for raw in elements:
        sym = str(raw or "").strip().upper()
        if not sym:
            continue
        el = ELEMENTS_BY_SYMBOL.get(sym)
        if el is None:
            if sym not in unknown:
                unknown.append(sym)
            continue
        if row_filter is not None and el["row"] != row_filter:
            filtered_out.append(sym)
            continue
        if allowed_families and el["family"] not in allowed_families:
            filtered_out.append(sym)
            continue
        if sym not in normalized:
            normalized.append(sym)
    return normalized, unknown, filtered_out


def _agent_guard_finding(
    symbol_set: Any, tier_1_hitl: bool
) -> Tuple[bool, List[Dict[str, str]]]:
    if not ({"AG", "MA"} & symbol_set):
        return False, []
    missing: List[str] = []
    if "GR" not in symbol_set:
        missing.append("GR")
    if "RT" not in symbol_set:
        missing.append("RT")
    if not tier_1_hitl:
        missing.append("TIER_1_HITL")
    if not missing:
        return False, []
    return True, [
        {
            "code": "GA01_UNGUARDED_AGENT_BLOCK",
            "severity": "BLOCK",
            "message": (
                "GA-01 BLOCK: Autonomous Agent/Multi-Agent architecture (AG/MA) "
                f"missing mandatory safeguards: {', '.join(missing)}."
            ),
        }
    ]


def _hh050_finding(
    staged: List[Dict[str, Any]], hh050_cleared: bool
) -> Tuple[bool, List[Dict[str, str]]]:
    f_block_staged = [el["symbol"] for el in staged if el["requires_hh050"]]
    if not f_block_staged or hh050_cleared:
        return False, []
    return True, [
        {
            "code": "HH050_F_BLOCK_LOCKED",
            "severity": "BLOCK",
            "message": (
                f"GA-01 BLOCK: f-Block elements ({', '.join(f_block_staged)}) "
                "require HH050 milestone clearance before execution."
            ),
        }
    ]


def _rag_finding(
    symbol_set: Any, embedding_dimensions: int, rrf_k_constant: int
) -> List[Dict[str, str]]:
    if "RG" not in symbol_set:
        return []
    rag_gaps: List[str] = []
    if "IN" not in symbol_set:
        rag_gaps.append("Interpretability (IN)")
    if "GR" not in symbol_set:
        rag_gaps.append("Guardrails (GR)")
    if int(embedding_dimensions) != DEFAULT_EMBEDDING_DIMENSIONS:
        rag_gaps.append(
            f"pgvector({DEFAULT_EMBEDDING_DIMENSIONS}) [got {embedding_dimensions}]"
        )
    if int(rrf_k_constant) != DEFAULT_RRF_K_CONSTANT:
        rag_gaps.append(f"RRF k={DEFAULT_RRF_K_CONSTANT} [got {rrf_k_constant}]")
    if not rag_gaps:
        return []
    return [
        {
            "code": "RAG_GROUNDING_WARN",
            "severity": "WARN",
            "message": (
                "WARN: RAG (RG) architecture missing citation/hybrid retrieval locks: "
                + ", ".join(rag_gaps)
            ),
        }
    ]


def _trinity_finding(
    staged: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], bool, bool, List[Dict[str, str]]]:
    trinity = compute_trinity_mosaic(staged)
    trinity_valid = (
        1 <= trinity["C"] <= 10
        and 1 <= trinity["A"] <= 10
        and 1 <= trinity["P"] <= 10
        and trinity["total"] <= 24
    )
    if trinity_valid:
        return trinity, True, False, []
    return (
        trinity,
        False,
        True,
        [
            {
                "code": "TRINITY_MOSAIC_OVERFLOW",
                "severity": "BLOCK",
                "message": f"Trinity Mosaic exceeded C+A+P<=24 bound: {trinity}",
            }
        ],
    )


def _active_bonds(staged: List[Dict[str, Any]], symbol_set: Any) -> List[str]:
    active_bonds: List[str] = []
    for el in staged:
        for partner in el.get("bonds_with", []):
            if partner in symbol_set:
                pair = "-".join(sorted((el["symbol"], partner)))
                if pair not in active_bonds:
                    active_bonds.append(pair)
    return active_bonds


def _synergy_bps(
    staged: List[Dict[str, Any]],
    symbol_set: Any,
    active_bonds: List[str],
    synergy_gate_bps: int,
) -> Tuple[int, bool, List[Dict[str, str]]]:
    bond_bps = len(active_bonds) * 2_500
    g4_bps = sum(4_500 for sym in ("GR", "RT", "IN") if sym in symbol_set)
    row_span_bps = len({el["row"] for el in staged}) * 3_500
    computed = 10_000 + bond_bps + g4_bps + row_span_bps
    cleared = computed >= int(synergy_gate_bps)
    if cleared:
        return computed, True, []
    return (
        computed,
        False,
        [
            {
                "code": "SYNERGY_BELOW_B2B_GATE_BPS",
                "severity": "WARN",
                "message": (
                    f"WARN: Computed stack synergy ({computed} bps) is below "
                    f"synergy_gate_bps ({int(synergy_gate_bps)} bps) required for auto-drafting B2B proposals."
                ),
            }
        ],
    )


def audit_aipt_architecture(
    elements: Sequence[str],
    *,
    architecture_payload: str = "",
    target_complexity_row: str = "ALL",
    active_family_codes: str = "G1, G2, G3, G4, G5",
    embedding_dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
    rrf_k_constant: int = DEFAULT_RRF_K_CONSTANT,
    mutex_timeout_ms: int = DEFAULT_MUTEX_TIMEOUT_MS,
    synergy_gate_bps: int = DEFAULT_SYNERGY_GATE_BPS,
    hh050_cleared: bool = True,
    tier_1_hitl: bool = True,
) -> Dict[str, Any]:
    """Run deterministic 03.PROMPT-SYS-310 17-Element Gap Audit & SkillStackPlan compilation."""
    row_key = str(target_complexity_row or "ALL").strip().upper()
    row_filter = _ROW_FILTER_MAP.get(row_key)
    allowed_families = {
        tok.strip().upper()
        for tok in str(active_family_codes or "G1,G2,G3,G4,G5").split(",")
        if tok.strip()
    }

    normalized, unknown, filtered_out = _normalize_elements(
        elements, row_filter, allowed_families
    )

    staged = [ELEMENTS_BY_SYMBOL[s] for s in normalized]
    symbol_set = set(normalized)

    findings: List[Dict[str, str]] = []
    blocked, found = _agent_guard_finding(symbol_set, tier_1_hitl)
    ga01_blocked = blocked
    findings.extend(found)
    blocked, found = _hh050_finding(staged, hh050_cleared)
    ga01_blocked = ga01_blocked or blocked
    findings.extend(found)
    findings.extend(_rag_finding(symbol_set, embedding_dimensions, rrf_k_constant))
    trinity, trinity_valid, blocked, found = _trinity_finding(staged)
    ga01_blocked = ga01_blocked or blocked
    findings.extend(found)
    active_bonds = _active_bonds(staged, symbol_set)
    computed_synergy_bps, synergy_gate_cleared, found = _synergy_bps(
        staged, symbol_set, active_bonds, synergy_gate_bps
    )
    findings.extend(found)

    plan = compile_acyclic_skill_stack_plan(
        normalized,
        mutex_timeout_ms=mutex_timeout_ms,
        synergy_gate_bps=synergy_gate_bps,
        embedding_dimensions=embedding_dimensions,
        rrf_k_constant=rrf_k_constant,
        tier_1_hitl=tier_1_hitl,
    )
    if not plan["is_acyclic"] or not plan["recursion_budget"]["within_bounds"]:
        ga01_blocked = True

    if ga01_blocked:
        verdict = "GA-01 BLOCK"
    elif any(f["severity"] == "WARN" for f in findings):
        verdict = "WARN"
    else:
        verdict = "PASS"

    telemetry_check = {
        "computed_synergy_bps": computed_synergy_bps,
        "synergy_gate_bps": int(synergy_gate_bps),
        "verdict_label": verdict,
    }
    currency_violations = check_currency_neutrality(telemetry_check)

    return {
        "directive_id": DIRECTIVE_ID,
        "registry_id": REGISTRY_ID,
        "prompt_id": PROMPT_ID,
        "replaces_colliding_slot": LEGACY_COLLIDING_SLOT,
        "catalog_sha256": compute_catalog_sha256(),
        "verdict": verdict,
        "ga01_blocked": ga01_blocked,
        "tier_1_hitl": bool(tier_1_hitl),
        "hh050_cleared": bool(hh050_cleared),
        "staged_elements": normalized,
        "unknown_elements": unknown,
        "filtered_out_elements": filtered_out,
        "active_bonds": active_bonds,
        "computed_synergy_bps": computed_synergy_bps,
        "synergy_gate_bps": int(synergy_gate_bps),
        "synergy_gate_cleared": synergy_gate_cleared,
        "trinity_mosaic": trinity,
        "trinity_valid": trinity_valid,
        "currency_neutral": len(currency_violations) == 0,
        "quarantined_payload": sanitize_untrusted_xml_payload(architecture_payload),
        "findings": findings,
        "skill_stack_plan": plan,
        "complexity_rows": COMPLEXITY_ROWS,
        "functional_families": FUNCTIONAL_FAMILIES,
    }
