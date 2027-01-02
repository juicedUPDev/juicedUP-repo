"""Acyclic 5-Wave SkillStackPlan DAG Orchestrator for ejesse.com Master Prompt Library.

Implements `aipt-paradigm-architect` (`meta.aipt-paradigm-sync-310`) and `skill-chain-verifier`:
- 36-Node Governed Skill Registry (29 Enterprise Skill Tree nodes + 6 Dec-28 Studio/CSA-01 skills +
    `ejesse-mpl-dag-rag-builder`)
- Kahn's Topological Sort & Cycle Detector (`canon:quarantine-alert` on cycle) across 5 Execution Waves
- Shortest-Path BFS Output-to-Input Contract Seam Auto-Healing
- AIPT `GA-01` Safety Invariant (`AG`/`MA` require `GR + RT + TIER_1_HITL`)
- Elemental Worker Routing (`He (BA-01)`, `Ne (AA-01)`, `C (GA-01)`, `Ti (SA-01)`), `WIP <= 3`, Trinity Mosaic (`C+A+P <= 24`)
- Bounded Pregel Recursion (`B_steps <= 22`, `R_limit <= 33`, `G_pregel = 7`) with automatic sub-DAG checkpoint splitting
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

MAX_B_STEPS = 22
MAX_R_LIMIT = 33
G_PREGEL = 7
MAX_WIP_PER_WAVE = 3
DEFAULT_SYNERGY_GATE_BPS = 45000  # 4.50x B2B escalation multiplier in basis points

MUTATION_SCOPES = {"read_only", "draft", "external_write", "deploy"}
HITL_GATE_SKILLS = {"iso42001-safety-sentinel", "ejesse-audit-gate-operator"}

WAVE_LABELS = {
    1: "Wave 1 · Read-Only Reconnaissance & Intake",
    2: "Wave 2 · Hybrid RAG Grounding & Domain Synthesis",
    3: "Wave 3 · Zero-Trust Authoring & SKILL.md Forge",
    4: "Wave 4 · AIPT GA-01 Guardrails, Red-Team & Gate Audit",
    5: "Wave 5 · Tier 1 HITL Tri-Surface Sync & Release",
}

WORKER_BY_BLOCK = {
    "s-Block": "He (BA-01 · Fast Recon & Ops)",
    "f-Block": "Ne (AA-01 · Vector RAG & Swarm Synthesis)",
    "d-Block": "C (GA-01 · Deterministic Schema & Code)",
    "p-Block": "Ti (SA-01 · Commercial & Distribution)",
}


def _node(
    tier: int,
    wave: int,
    block: str,
    family: str,
    accepts: Sequence[str],
    emits: Sequence[str],
    title: str,
) -> Dict[str, Any]:
    return {
        "tier": tier,
        "wave": wave,
        "status": "DEPLOYED",
        "block": block,
        "worker": WORKER_BY_BLOCK.get(block, "Ne (AA-01)"),
        "aipt_family": family,
        "accepts": list(accepts),
        "emits": list(emits),
        "title": title,
    }


GOVERNED_DAG_NODES: Dict[str, Dict[str, Any]] = {
    # Wave 1 — Recon & Intake
    "antigravity-workspace-mesh": _node(
        1,
        1,
        "s-Block",
        "PR",
        ["RAW_INTENT"],
        ["RECON_DOSSIER"],
        "Antigravity Workspace & GitHub Read-First Mesh",
    ),
    "juicedup-repos-portfolio": _node(
        1,
        1,
        "d-Block",
        "PR",
        ["RAW_INTENT", "RECON_DOSSIER"],
        ["RECON_DOSSIER", "REPO_MAP"],
        "juicedUPDev 22-Repo Portfolio Navigator",
    ),
    "autonomous-growth-inbox": _node(
        1,
        1,
        "f-Block",
        "PR",
        ["RAW_INTENT", "RECON_DOSSIER"],
        ["INBOX_SPEC", "RECON_DOSSIER"],
        "MPL Autonomous Growth Inbox",
    ),
    "readme": _node(
        1,
        1,
        "f-Block",
        "PR",
        ["RAW_INTENT"],
        ["INBOX_SPEC"],
        "Master Prompt Library Inbox Spec Loader",
    ),
    "studio-hustlehack-hq-orchestrator": _node(
        1,
        1,
        "s-Block",
        "PR",
        ["RAW_INTENT"],
        ["RECON_DOSSIER"],
        "Studio HustleHack HQ Control-Plane Orchestrator",
    ),
    "studio-appsheet-discovery-triage": _node(
        1,
        1,
        "s-Block",
        "PR",
        ["RAW_INTENT", "RECON_DOSSIER"],
        ["RECON_DOSSIER", "LEAD_SCORE"],
        "Studio AppSheet Discovery Triage",
    ),
    # Wave 2 — Hybrid RAG Grounding & Domain Engines
    "mpl-rag-vault-custodian": _node(
        1,
        2,
        "f-Block",
        "RG",
        [
            "RAW_INTENT",
            "RECON_DOSSIER",
            "INBOX_SPEC",
            "PROMPT_YAML",
            "SKILL_PACKAGE",
            "LEAD_SCORE",
        ],
        ["RAG_CONTEXT", "RECON_DOSSIER"],
        "Vector RAG & pgvector(768) RRF Vault Custodian",
    ),
    "studio-intelligent-document-review": _node(
        2,
        2,
        "s-Block",
        "RG",
        ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT"],
        ["RAG_CONTEXT", "SAFETY_ATTESTATION"],
        "Studio Intelligent Document Review",
    ),
    "ejesse-deal-underwriter": _node(
        2,
        2,
        "p-Block",
        "AG",
        ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT"],
        ["LEAD_SCORE", "RAG_CONTEXT"],
        "B2B Deal Underwriter & Loadout LD-01 Router",
    ),
    "omega-card-pipeline": _node(
        2,
        2,
        "d-Block",
        "EV",
        ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT"],
        ["CARD_SCHEMA"],
        "Omega OS 138-Card Periodic Table Pipeline",
    ),
    "studio-masterlist-schema-monitor": _node(
        2,
        2,
        "d-Block",
        "EV",
        ["RAW_INTENT", "RECON_DOSSIER", "CARD_SCHEMA"],
        ["CARD_SCHEMA"],
        "Studio 138-Card Masterlist Schema Monitor",
    ),
    "studio-hustlehack-sprint-optimizer": _node(
        2,
        2,
        "p-Block",
        "AG",
        ["RAW_INTENT", "RECON_DOSSIER", "CARD_SCHEMA"],
        ["CARD_SCHEMA", "PROMPT_YAML"],
        "Studio HustleHack Mode A Sprint Optimizer",
    ),
    # Wave 3 — Authoring, Code & SKILL.md Forge
    "mpl-prompt-architect": _node(
        0,
        3,
        "f-Block",
        "PR",
        ["RAW_INTENT", "RECON_DOSSIER", "INBOX_SPEC", "RAG_CONTEXT"],
        ["PROMPT_YAML"],
        "Zero-Trust XML Prompt & Gem Architect",
    ),
    "workspace-gem-migrator": _node(
        3,
        3,
        "s-Block",
        "PR",
        ["RAW_INTENT", "RECON_DOSSIER", "INBOX_SPEC"],
        ["INBOX_SPEC", "PROMPT_YAML"],
        "Workspace Studio Gem-to-Skill Migrator",
    ),
    "csa01-gem-skill-architect": _node(
        3,
        3,
        "f-Block",
        "PR",
        ["RAW_INTENT", "RECON_DOSSIER", "INBOX_SPEC", "PROMPT_YAML"],
        ["SKILL_PACKAGE"],
        "CSA-01 Autonomous Gem & OpenClaw Skill Architect",
    ),
    "mpl-skill-forge": _node(
        4,
        3,
        "f-Block",
        "AG",
        ["RAW_INTENT", "INBOX_SPEC", "PROMPT_YAML", "RAG_CONTEXT", "SKILL_PACKAGE"],
        ["SKILL_PACKAGE", "PROMPT_YAML"],
        "Master Prompt Library Skill Forge",
    ),
    "ejesse-mpl-dag-rag-builder": _node(
        4,
        3,
        "f-Block",
        "MA",
        ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT", "PROMPT_YAML", "SKILL_PACKAGE"],
        ["SKILL_PACKAGE", "RAG_CONTEXT", "PROMPT_YAML"],
        "ejesse.com Master Prompt Library DAG + RAG + SKILL.md Builder",
    ),
    "mpl-perpetual-evolution": _node(
        4,
        3,
        "f-Block",
        "MA",
        ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT"],
        ["PROMPT_YAML", "SKILL_PACKAGE"],
        "MPL Closed-Loop Perpetual Evolution",
    ),
    "gemini-api-dev": _node(
        2,
        3,
        "d-Block",
        "AG",
        ["RAW_INTENT", "RECON_DOSSIER", "REPO_MAP", "RAG_CONTEXT"],
        ["CODE_PATCH"],
        "Gemini API & FastAPI SDK Architect",
    ),
    "mpl-business-playbook": _node(
        2,
        3,
        "p-Block",
        "PR",
        ["RAW_INTENT", "RAG_CONTEXT", "LEAD_SCORE", "RECON_DOSSIER"],
        ["CONTENT_DRAFT", "PROMPT_YAML"],
        "MPL Canonical Business Playbook",
    ),
    "mpl-creative-playbook": _node(
        2,
        3,
        "p-Block",
        "PR",
        ["RAW_INTENT", "CARD_SCHEMA", "RAG_CONTEXT"],
        ["CONTENT_DRAFT", "CARD_SCHEMA"],
        "MPL Canonical Creative Playbook",
    ),
    "mpl-learning-playbook": _node(
        2,
        3,
        "p-Block",
        "PR",
        ["RAW_INTENT", "RAG_CONTEXT"],
        ["CONTENT_DRAFT"],
        "MPL Canonical Learning & Socratic Playbook",
    ),
    "mpl-writing-playbook": _node(
        2,
        3,
        "p-Block",
        "PR",
        ["RAW_INTENT", "RAG_CONTEXT", "CONTENT_DRAFT"],
        ["CONTENT_DRAFT"],
        "MPL Canonical Writing Playbook",
    ),
    # Wave 4 — AIPT GA-01 Guardrails, Red-Team & Verification
    "aipt-paradigm-architect": _node(
        2,
        4,
        "d-Block",
        "EV",
        ["PROMPT_YAML", "SKILL_PACKAGE", "CODE_PATCH", "RAG_CONTEXT", "RAW_INTENT"],
        ["GATE_VERDICT", "SKILL_PACKAGE"],
        "AI Periodic Table 17-Element & 5-Wave Architect",
    ),
    "skill-chain-verifier": _node(
        3,
        4,
        "f-Block",
        "EV",
        ["SKILL_PACKAGE", "PROMPT_YAML", "CODE_PATCH", "GATE_VERDICT"],
        ["GATE_VERDICT", "CODE_PATCH", "SKILL_PACKAGE"],
        "Skill Chain Seam & Recursion Verifier",
    ),
    "ejesse-audit-gate-operator": _node(
        3,
        4,
        "d-Block",
        "RT",
        ["RECON_DOSSIER", "PROMPT_YAML", "SKILL_PACKAGE", "CODE_PATCH", "GATE_VERDICT"],
        ["GATE_VERDICT", "CARD_SCHEMA", "SAFETY_ATTESTATION"],
        "ejesse.com 5-Gate & Dimension-11 Hazard Operator",
    ),
    "bento-os-design-guardian": _node(
        0,
        4,
        "d-Block",
        "EV",
        ["CARD_SCHEMA", "CODE_PATCH", "CONTENT_DRAFT", "GATE_VERDICT"],
        ["CARD_SCHEMA", "GATE_VERDICT", "CODE_PATCH"],
        "Bento OS Dark-First Token & WCAG AA Guardian",
    ),
    "iso42001-safety-sentinel": _node(
        0,
        4,
        "s-Block",
        "GR",
        [
            "RAW_INTENT",
            "PROMPT_YAML",
            "SKILL_PACKAGE",
            "CONTENT_DRAFT",
            "CODE_PATCH",
            "CARD_SCHEMA",
            "GATE_VERDICT",
            "LEAD_SCORE",
            "RAG_CONTEXT",
        ],
        ["SAFETY_ATTESTATION", "GATE_VERDICT", "CONTENT_DRAFT"],
        "ISO/IEC 42001, EU AI Act Art. 50 & ZEMT-1 Safety Sentinel",
    ),
    # Wave 5 — Tier 1 HITL Sync, Distribution & Release
    "mpl-tri-surface-sync": _node(
        3,
        5,
        "f-Block",
        "SY",
        ["SAFETY_ATTESTATION", "GATE_VERDICT", "SKILL_PACKAGE", "PROMPT_YAML"],
        ["SYNC_MANIFEST", "RELEASE_BUNDLE"],
        "Tri-Surface GitHub / Sheets / Docs / ejesse.com Synchronizer",
    ),
    "juiceflow-appsheet-ops": _node(
        3,
        5,
        "s-Block",
        "SY",
        ["SAFETY_ATTESTATION", "GATE_VERDICT", "SKILL_PACKAGE", "LEAD_SCORE"],
        ["SYNC_MANIFEST"],
        "JuiceFlow & AppSheet 5-Table Operations Sync",
    ),
    "juicedup-dam-ops": _node(
        2,
        5,
        "d-Block",
        "SY",
        ["CARD_SCHEMA", "GATE_VERDICT", "SAFETY_ATTESTATION"],
        ["DAM_ASSET", "CONTENT_DRAFT"],
        "JuicedUP DAM & Tier 4 SHA-256 Asset Pipeline",
    ),
    "juicebot2-swarm-orchestrator": _node(
        4,
        5,
        "f-Block",
        "MA",
        ["SAFETY_ATTESTATION", "GATE_VERDICT"],
        ["RELEASE_BUNDLE"],
        "JuiceBot2 v3.0.0 Vertex AI Swarm Release Orchestrator",
    ),
    "release-notes-style": _node(
        2,
        5,
        "p-Block",
        "SY",
        ["CODE_PATCH", "GATE_VERDICT", "SAFETY_ATTESTATION", "RELEASE_BUNDLE"],
        ["CONTENT_DRAFT"],
        "House-Voice Release Notes & Changelog Drafter",
    ),
    "blog-style": _node(
        2,
        5,
        "p-Block",
        "SY",
        ["CONTENT_DRAFT", "RAG_CONTEXT", "SAFETY_ATTESTATION"],
        ["CONTENT_DRAFT"],
        "House-Voice Long-Form Technical Blog Drafter",
    ),
    "linkedin-style": _node(
        2,
        5,
        "p-Block",
        "SY",
        ["CONTENT_DRAFT", "SAFETY_ATTESTATION"],
        ["CONTENT_DRAFT"],
        "House-Voice B2B LinkedIn Post Drafter",
    ),
    "x-style": _node(
        2,
        5,
        "p-Block",
        "SY",
        ["DAM_ASSET", "CARD_SCHEMA", "CONTENT_DRAFT", "SAFETY_ATTESTATION"],
        ["CONTENT_DRAFT"],
        "House-Voice X Thread Drafter",
    ),
    "newsletter-style": _node(
        2,
        5,
        "p-Block",
        "SY",
        ["CONTENT_DRAFT", "DAM_ASSET", "SAFETY_ATTESTATION"],
        ["CONTENT_DRAFT"],
        "House-Voice Email Newsletter Drafter",
    ),
}

MASTER_DAG_BLUEPRINTS: List[Dict[str, Any]] = [
    {
        "id": "dag-mpl-rag-skill-build",
        "title": "ejesse.com Master Prompt Library Build (Skills + DAG + RAG + SKILL.md)",
        "mutation_scope": "external_write",
        "hops_per_step": 2,
        "steps": [
            "antigravity-workspace-mesh",
            "mpl-rag-vault-custodian",
            "mpl-prompt-architect",
            "mpl-skill-forge",
            "aipt-paradigm-architect",
            "iso42001-safety-sentinel",
            "mpl-tri-surface-sync",
        ],
    },
    {
        "id": "chain-gap-to-skill",
        "title": "Gap SOP to Certified Enterprise SKILL.md & SST Sync",
        "mutation_scope": "external_write",
        "hops_per_step": 3,
        "steps": [
            "autonomous-growth-inbox",
            "mpl-prompt-architect",
            "mpl-skill-forge",
            "iso42001-safety-sentinel",
            "mpl-tri-surface-sync",
        ],
    },
    {
        "id": "chain-b2b-lead-engine",
        "title": "ejesse.com B2B Inbound Lead Underwriting & HITL Proposal",
        "mutation_scope": "draft",
        "hops_per_step": 3,
        "steps": [
            "antigravity-workspace-mesh",
            "ejesse-deal-underwriter",
            "mpl-rag-vault-custodian",
            "mpl-business-playbook",
            "iso42001-safety-sentinel",
        ],
    },
    {
        "id": "chain-pblock-sprint-pack",
        "title": "HustleHack Mode A p-Block Card Sprint & Multi-Channel Drop",
        "mutation_scope": "draft",
        "hops_per_step": 3,
        "steps": [
            "omega-card-pipeline",
            "mpl-creative-playbook",
            "bento-os-design-guardian",
            "juicedup-dam-ops",
            "x-style",
            "newsletter-style",
        ],
    },
    {
        "id": "chain-repo-ship-announce",
        "title": "juicedUPDev Feature PR Verification & Release Announcement",
        "mutation_scope": "draft",
        "hops_per_step": 3,
        "steps": [
            "juicedup-repos-portfolio",
            "gemini-api-dev",
            "skill-chain-verifier",
            "release-notes-style",
            "linkedin-style",
        ],
    },
    {
        "id": "chain-march2027-migration",
        "title": "Workspace Studio Gem-to-Skill Pre-March 2027 Migration",
        "mutation_scope": "external_write",
        "hops_per_step": 3,
        "steps": [
            "antigravity-workspace-mesh",
            "workspace-gem-migrator",
            "mpl-skill-forge",
            "iso42001-safety-sentinel",
            "juiceflow-appsheet-ops",
        ],
    },
    {
        "id": "chain-perpetual-swarm-heal",
        "title": "Closed-Loop MPL Perpetual Heal, RAG Re-Chunk & Swarm Stage",
        "mutation_scope": "deploy",
        "hops_per_step": 3,
        "steps": [
            "mpl-perpetual-evolution",
            "mpl-rag-vault-custodian",
            "skill-chain-verifier",
            "iso42001-safety-sentinel",
            "juicebot2-swarm-orchestrator",
        ],
    },
    {
        "id": "chain-audit-gate-closure",
        "title": "ejesse.com 5 Credibility Gates & Dimension-11 Closure",
        "mutation_scope": "external_write",
        "hops_per_step": 3,
        "steps": [
            "antigravity-workspace-mesh",
            "ejesse-audit-gate-operator",
            "bento-os-design-guardian",
            "iso42001-safety-sentinel",
            "juiceflow-appsheet-ops",
        ],
    },
]


def _find_bfs_adapter(emits: Set[str], target_accepts: Set[str]) -> Optional[str]:
    """Find a single intermediate skill bridging an Output-to-Input contract mismatch via shortest path."""
    if emits & target_accepts:
        return None
    for cand_id, meta in GOVERNED_DAG_NODES.items():
        if (emits & set(meta["accepts"])) and (set(meta["emits"]) & target_accepts):
            return cand_id
    return None


def kahn_topological_sort(
    nodes: Sequence[str], edges: Sequence[Tuple[str, str]]
) -> Tuple[bool, List[str], List[str]]:
    """Run Kahn's algorithm to prove acyclicity and produce a deterministic topological order."""
    adj: Dict[str, List[str]] = {n: [] for n in nodes}
    in_deg: Dict[str, int] = {n: 0 for n in nodes}
    seen_edges: Set[Tuple[str, str]] = set()

    for u, v in edges:
        if u in adj and v in adj and (u, v) not in seen_edges:
            seen_edges.add((u, v))
            adj[u].append(v)
            in_deg[v] += 1

    queue = deque(
        sorted([n for n, d in in_deg.items() if d == 0], key=lambda x: nodes.index(x))
    )
    topo: List[str] = []

    while queue:
        curr = queue.popleft()
        topo.append(curr)
        for nxt in adj[curr]:
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                queue.append(nxt)

    is_acyclic = len(topo) == len(nodes)
    cycle_nodes = [n for n in nodes if n not in topo]
    return is_acyclic, topo, cycle_nodes


def _build_mermaid_dag(
    waves: Dict[int, Dict[str, List[str]]], edges: Sequence[Tuple[str, str]]
) -> str:
    lines = ["flowchart LR"]
    for w_num in sorted(waves.keys()):
        active = waves[w_num]["active"]
        if not active:
            continue
        lines.append(
            f'  subgraph W{w_num}["{WAVE_LABELS.get(w_num, f"Wave {w_num}")}"]'
        )
        for nid in active:
            safe_id = nid.replace("-", "_")
            worker = GOVERNED_DAG_NODES.get(nid, {}).get("worker", "Ne").split(" ")[0]
            lines.append(f'    {safe_id}["{nid}<br/>[{worker}]"]')
        lines.append("  end")
    for u, v in edges:
        lines.append(f"  {u.replace('-', '_')} --> {v.replace('-', '_')}")
    return "\n".join(lines)


def _heal_dag_steps(
    ordered_steps: List[str],
    mutation_scope: str,
) -> Tuple[List[str], List[str], List[str]]:
    """Auto-heal contract seams and missing AIPT GA-01 / HITL gates."""
    healed: List[str] = []
    injected: List[str] = []
    seam_warnings: List[str] = []

    for step in ordered_steps:
        if step not in GOVERNED_DAG_NODES:
            healed.append(step)
            continue
        if healed and healed[-1] in GOVERNED_DAG_NODES:
            prev_emits = set(GOVERNED_DAG_NODES[healed[-1]]["emits"])
            curr_accepts = set(GOVERNED_DAG_NODES[step]["accepts"])
            if not (prev_emits & curr_accepts):
                adapter = _find_bfs_adapter(prev_emits, curr_accepts)
                if adapter and adapter not in healed:
                    healed.append(adapter)
                    injected.append(adapter)
                else:
                    seam_warnings.append(
                        f"Seam mismatch between '{healed[-1]}' and '{step}'."
                    )
        if not healed or healed[-1] != step:
            healed.append(step)

    families = {
        GOVERNED_DAG_NODES[s]["aipt_family"] for s in healed if s in GOVERNED_DAG_NODES
    }
    needs_ga01 = bool(families & {"AG", "MA"}) or mutation_scope in {
        "external_write",
        "deploy",
    }
    has_gr = any(s in HITL_GATE_SKILLS for s in healed)
    if needs_ga01 and not has_gr:
        # Insert iso42001-safety-sentinel immediately before Wave 5 terminal step (or at end)
        insert_pos = len(healed)
        for idx, s in enumerate(healed):
            if GOVERNED_DAG_NODES.get(s, {}).get("wave", 3) == 5:
                insert_pos = idx
                break
        healed.insert(insert_pos, "iso42001-safety-sentinel")
        injected.append("iso42001-safety-sentinel")

    return healed, injected, seam_warnings


def _validate_compile_inputs(
    clean_steps: List[str],
    mutation_scope: str,
    trinity_mosaic: Tuple[int, int, int],
) -> Tuple[List[str], bool, List[str]]:
    errors: List[str] = []
    if not clean_steps:
        errors.append("DAG contains zero skill steps.")
    if mutation_scope not in MUTATION_SCOPES:
        errors.append(f"Invalid mutation_scope '{mutation_scope}'.")
    c_val, a_val, p_val = trinity_mosaic
    mosaic_ok = all(1 <= x <= 10 for x in (c_val, a_val, p_val)) and (
        c_val + a_val + p_val <= 24
    )
    if not mosaic_ok:
        errors.append(
            f"Trinity Mosaic {trinity_mosaic} violates 1<=C,A,P<=10 or C+A+P<=24 (canon:quarantine-alert)."
        )
    missing = [step for step in clean_steps if step not in GOVERNED_DAG_NODES]
    if missing:
        errors.append(f"Unknown skill IDs not in governed registry: {missing}")
    return errors, mosaic_ok, missing


def _seam_warnings(clean_steps: List[str]) -> List[str]:
    warnings: List[str] = []
    for i in range(1, len(clean_steps)):
        u, v = clean_steps[i - 1], clean_steps[i]
        if u in GOVERNED_DAG_NODES and v in GOVERNED_DAG_NODES:
            if not (
                set(GOVERNED_DAG_NODES[u]["emits"])
                & set(GOVERNED_DAG_NODES[v]["accepts"])
            ):
                warnings.append(f"Contract seam warning: {u} -> {v}.")
    return warnings


def _group_waves(
    ordered_nodes: List[str],
) -> Tuple[Dict[int, Dict[str, List[str]]], List[str]]:
    waves: Dict[int, Dict[str, List[str]]] = {
        w: {"active": [], "waitlist_next_sprint": []} for w in range(1, 6)
    }
    warnings: List[str] = []
    for nid in ordered_nodes:
        w_num = GOVERNED_DAG_NODES.get(nid, {}).get("wave", 3)
        if len(waves[w_num]["active"]) < MAX_WIP_PER_WAVE:
            waves[w_num]["active"].append(nid)
        else:
            waves[w_num]["waitlist_next_sprint"].append(nid)
            warnings.append(
                f"Wave {w_num} exceeds WIP <= {MAX_WIP_PER_WAVE}; queued '{nid}' to WAITLIST_NEXT_SPRINT."
            )
    return waves, warnings


def _hitl_check(
    clean_steps: List[str], mutation_scope: str
) -> Tuple[List[str], Any, bool, bool, bool]:
    families = {
        GOVERNED_DAG_NODES[step]["aipt_family"]
        for step in clean_steps
        if step in GOVERNED_DAG_NODES
    }
    requires_hitl = mutation_scope in {"external_write", "deploy"}
    has_hitl_gate = any(step in HITL_GATE_SKILLS for step in clean_steps)
    ga01_blocked = bool(families & {"AG", "MA"}) and requires_hitl and not has_hitl_gate
    errors: List[str] = []
    if ga01_blocked:
        errors.append(
            "GA-01 BLOCK: AG/MA external pipeline lacks GR/HITL gate (iso42001-safety-sentinel)."
        )
    elif requires_hitl and not has_hitl_gate:
        errors.append(
            f"Mutation scope '{mutation_scope}' requires Tier 1 HITL gate skill (iso42001-safety-sentinel)."
        )
    return errors, families, requires_hitl, has_hitl_gate, ga01_blocked


def _pregel_budget(
    clean_steps: List[str], hops_per_step: int, auto_heal: bool
) -> Tuple[int, int, bool, List[List[str]], List[str], List[str]]:
    b_steps = 2 + (len(clean_steps) * int(hops_per_step)) + 2
    r_limit = int(1.5 * b_steps)
    within_bounds = (b_steps <= MAX_B_STEPS) and (r_limit <= MAX_R_LIMIT)
    checkpoint_subchains: List[List[str]] = []
    errors: List[str] = []
    warnings: List[str] = []
    if not within_bounds:
        max_steps_per_chunk = max(1, (MAX_B_STEPS - 4) // max(1, int(hops_per_step)))
        for idx in range(0, len(clean_steps), max_steps_per_chunk):
            checkpoint_subchains.append(clean_steps[idx : idx + max_steps_per_chunk])
        if auto_heal:
            warnings.append(
                f"Auto-partitioned {len(clean_steps)} steps into {len(checkpoint_subchains)} checkpointed sub-DAGs "
                f"(05_Archives .bak snapshot between sub-DAGs) to stay within B_steps <= {MAX_B_STEPS}."
            )
            within_bounds = True
        else:
            errors.append(
                f"Pregel budget exceeded: B_steps={b_steps} (max {MAX_B_STEPS}), R_limit={r_limit} (max {MAX_R_LIMIT})."
            )
    return b_steps, r_limit, within_bounds, checkpoint_subchains, errors, warnings


def compile_skill_stack_dag(
    steps: Sequence[str],
    mutation_scope: str = "read_only",
    hops_per_step: int = 3,
    explicit_edges: Optional[Sequence[Tuple[str, str]]] = None,
    auto_heal: bool = False,
    trinity_mosaic: Tuple[int, int, int] = (8, 8, 8),
    synergy_gate_bps: int = DEFAULT_SYNERGY_GATE_BPS,
) -> Dict[str, Any]:
    """Compile, topologically sort, and verify a 5-Wave Acyclic SkillStackPlan DAG."""
    warnings: List[str] = []
    clean_steps = [s.strip() for s in steps if s.strip()]
    c_val, a_val, p_val = trinity_mosaic
    errors, mosaic_ok, missing = _validate_compile_inputs(
        clean_steps, mutation_scope, trinity_mosaic
    )

    injected_adapters: List[str] = []
    if auto_heal and not missing and clean_steps:
        clean_steps, injected_adapters, seam_warns = _heal_dag_steps(
            clean_steps, mutation_scope
        )
        warnings.extend(seam_warns)
    else:
        warnings.extend(_seam_warnings(clean_steps))

    unique_nodes = list(dict.fromkeys(clean_steps))
    edges: List[Tuple[str, str]] = (
        list(explicit_edges)
        if explicit_edges is not None
        else [(clean_steps[i], clean_steps[i + 1]) for i in range(len(clean_steps) - 1)]
    )
    is_acyclic, topo_order, cycle_nodes = kahn_topological_sort(unique_nodes, edges)
    if not is_acyclic:
        errors.append(
            f"Cycle detected in SkillStackPlan (canon:quarantine-alert): {cycle_nodes}"
        )

    waves, wave_warnings = _group_waves(topo_order if is_acyclic else unique_nodes)
    warnings.extend(wave_warnings)

    hitl_errors, families, requires_hitl, has_hitl_gate, ga01_blocked = _hitl_check(
        clean_steps, mutation_scope
    )
    errors.extend(hitl_errors)

    (
        b_steps,
        r_limit,
        within_bounds,
        checkpoint_subchains,
        pregel_errors,
        pregel_warnings,
    ) = _pregel_budget(clean_steps, hops_per_step, auto_heal)
    errors.extend(pregel_errors)
    warnings.extend(pregel_warnings)

    score = max(0, min(100, 100 - len(errors) * 25 - len(warnings) * 5))
    status = "PASS" if not errors else "FAIL"
    canonical_payload = json.dumps(
        {
            "steps": clean_steps,
            "edges": edges,
            "mutation_scope": mutation_scope,
            "hops_per_step": hops_per_step,
            "b_steps": b_steps,
            "r_limit": r_limit,
            "g_pregel": G_PREGEL,
            "status": status,
        },
        sort_keys=True,
    )
    manifest_sha256 = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    return {
        "status": status,
        "readiness_score": score,
        "is_acyclic": is_acyclic,
        "topological_order": topo_order,
        "steps": clean_steps,
        "injected_adapters": injected_adapters,
        "edges": edges,
        "waves": {
            str(w): {
                "label": WAVE_LABELS[w],
                "active": waves[w]["active"],
                "waitlist_next_sprint": waves[w]["waitlist_next_sprint"],
            }
            for w in range(1, 6)
        },
        "worker_assignments": [
            {
                "skill_id": s,
                "worker": GOVERNED_DAG_NODES.get(s, {}).get("worker", "Unknown"),
            }
            for s in clean_steps
        ],
        "aipt_check": {
            "active_families": sorted(families),
            "ga01_status": "BLOCK" if ga01_blocked else "PASS",
            "trinity_mosaic": {
                "C": c_val,
                "A": a_val,
                "P": p_val,
                "sum": c_val + a_val + p_val,
                "valid": mosaic_ok,
            },
            "synergy_gate_bps": synergy_gate_bps,
        },
        "hitl_check": {
            "required": requires_hitl,
            "satisfied": (not requires_hitl) or has_hitl_gate,
            "gate_skills_present": [s for s in clean_steps if s in HITL_GATE_SKILLS],
        },
        "recursion_budget": {
            "b_steps": b_steps,
            "max_b_steps": MAX_B_STEPS,
            "r_limit": r_limit,
            "max_r_limit": MAX_R_LIMIT,
            "g_pregel": G_PREGEL,
            "within_bounds": within_bounds,
            "checkpoint_subchains": checkpoint_subchains,
        },
        "mermaid_dag": _build_mermaid_dag(waves, edges),
        "errors": errors,
        "warnings": warnings,
        "manifest_sha256": manifest_sha256,
    }
