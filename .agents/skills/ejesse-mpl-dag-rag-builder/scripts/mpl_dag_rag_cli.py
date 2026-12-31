#!/usr/bin/env python3
"""Self-contained CLI for ejesse-mpl-dag-rag-builder:
- `rag-query`: Structural chunking + Hybrid 768-d Cosine & BM25 RRF (`k=60, 0.70/0.30`) + `$1..$4` pgvector SQL
- `dag-compile`: Kahn 5-Wave Topological DAG compiler + BFS seam healer + Pregel (`B_steps <= 22, R_limit <= 33, G_pregel = 7`)
- `lint-skill`: 6-Gate Enterprise `SKILL.md` validator + ZEMT-1 `[ZEMT-1-REDACTED]` scrubber
- `manifest-stats`: SHA-256 & Dimension-11 Jules/taxonomy parity verifier
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

EMBEDDING_DIM = 768
RRF_K = 60
RRF_ALPHA = 0.70
RRF_BETA = 0.30
MAX_B_STEPS = 22
MAX_R_LIMIT = 33
G_PREGEL = 7

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{1,40}")
_ZEMT1_RE = re.compile(
    r"(\$\s?\d[\d,]*(?:\.\d{2})?\s?(?:/gal|/yd3|/hr|wholesale|rebate)"
    r"|sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z\-_]{20,}|ghp_[A-Za-z0-9]{20,})",
    re.IGNORECASE,
)

PARAMETERIZED_RRF_SQL = """BEGIN;
SET LOCAL hnsw.ef_search = 40;
WITH active_canon AS (
    SELECT chunk_id, prompt_id, registry_id, category, section_heading, content_md, chunk_sha256, embedding, tsv
    FROM mpl_vault_chunks
    WHERE canon_status = 'APPROVED_CANON'
      AND valid_until IS NULL
      AND ($3::text IS NULL OR lower(category) = lower($3::text))
),
dense_leg AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY embedding <=> $1::vector(768) ASC) AS dense_rank
    FROM active_canon ORDER BY embedding <=> $1::vector(768) ASC LIMIT 40
),
sparse_leg AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', $2::text)) DESC) AS sparse_rank
    FROM active_canon WHERE tsv @@ websearch_to_tsquery('english', $2::text)
    ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', $2::text)) DESC LIMIT 40
)
SELECT ac.chunk_id, ac.prompt_id, ac.category, ac.section_heading, ac.chunk_sha256,
       ROUND((COALESCE(0.70 / (60.0 + d.dense_rank), 0.0) + COALESCE(0.30 / (60.0 + s.sparse_rank), 0.0))::numeric, 6) AS rrf_score
FROM dense_leg d FULL OUTER JOIN sparse_leg s ON d.chunk_id = s.chunk_id
JOIN active_canon ac ON ac.chunk_id = COALESCE(d.chunk_id, s.chunk_id)
ORDER BY rrf_score DESC LIMIT LEAST(GREATEST($4::int, 1), 6);
COMMIT;"""

NODES: Dict[str, Dict[str, Any]] = {
    "antigravity-workspace-mesh": {"wave": 1, "worker": "He (BA-01)", "family": "PR", "accepts": ["RAW_INTENT"], "emits": ["RECON_DOSSIER"]},
    "juicedup-repos-portfolio": {"wave": 1, "worker": "C (GA-01)", "family": "PR", "accepts": ["RAW_INTENT", "RECON_DOSSIER"], "emits": ["RECON_DOSSIER", "REPO_MAP"]},
    "autonomous-growth-inbox": {"wave": 1, "worker": "Ne (AA-01)", "family": "PR", "accepts": ["RAW_INTENT", "RECON_DOSSIER"], "emits": ["INBOX_SPEC", "RECON_DOSSIER"]},
    "mpl-rag-vault-custodian": {"wave": 2, "worker": "Ne (AA-01)", "family": "RG", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "INBOX_SPEC", "PROMPT_YAML", "SKILL_PACKAGE", "LEAD_SCORE"], "emits": ["RAG_CONTEXT", "RECON_DOSSIER"]},
    "ejesse-deal-underwriter": {"wave": 2, "worker": "Ti (SA-01)", "family": "AG", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT"], "emits": ["LEAD_SCORE", "RAG_CONTEXT"]},
    "omega-card-pipeline": {"wave": 2, "worker": "C (GA-01)", "family": "EV", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT"], "emits": ["CARD_SCHEMA"]},
    "mpl-prompt-architect": {"wave": 3, "worker": "Ne (AA-01)", "family": "PR", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "INBOX_SPEC", "RAG_CONTEXT"], "emits": ["PROMPT_YAML"]},
    "workspace-gem-migrator": {"wave": 3, "worker": "He (BA-01)", "family": "PR", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "INBOX_SPEC"], "emits": ["INBOX_SPEC", "PROMPT_YAML"]},
    "csa01-gem-skill-architect": {"wave": 3, "worker": "Ne (AA-01)", "family": "PR", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "INBOX_SPEC", "PROMPT_YAML"], "emits": ["SKILL_PACKAGE"]},
    "mpl-skill-forge": {"wave": 3, "worker": "Ne (AA-01)", "family": "AG", "accepts": ["RAW_INTENT", "INBOX_SPEC", "PROMPT_YAML", "RAG_CONTEXT", "SKILL_PACKAGE"], "emits": ["SKILL_PACKAGE", "PROMPT_YAML"]},
    "ejesse-mpl-dag-rag-builder": {"wave": 3, "worker": "Ne (AA-01)", "family": "MA", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT", "PROMPT_YAML", "SKILL_PACKAGE"], "emits": ["SKILL_PACKAGE", "RAG_CONTEXT", "PROMPT_YAML"]},
    "mpl-perpetual-evolution": {"wave": 3, "worker": "Ne (AA-01)", "family": "MA", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "RAG_CONTEXT"], "emits": ["PROMPT_YAML", "SKILL_PACKAGE"]},
    "gemini-api-dev": {"wave": 3, "worker": "C (GA-01)", "family": "AG", "accepts": ["RAW_INTENT", "RECON_DOSSIER", "REPO_MAP", "RAG_CONTEXT"], "emits": ["CODE_PATCH"]},
    "mpl-business-playbook": {"wave": 3, "worker": "Ti (SA-01)", "family": "PR", "accepts": ["RAW_INTENT", "RAG_CONTEXT", "LEAD_SCORE"], "emits": ["CONTENT_DRAFT", "PROMPT_YAML"]},
    "mpl-creative-playbook": {"wave": 3, "worker": "Ti (SA-01)", "family": "PR", "accepts": ["RAW_INTENT", "CARD_SCHEMA", "RAG_CONTEXT"], "emits": ["CONTENT_DRAFT", "CARD_SCHEMA"]},
    "aipt-paradigm-architect": {"wave": 4, "worker": "C (GA-01)", "family": "EV", "accepts": ["PROMPT_YAML", "SKILL_PACKAGE", "CODE_PATCH", "RAG_CONTEXT", "RAW_INTENT"], "emits": ["GATE_VERDICT", "SKILL_PACKAGE"]},
    "skill-chain-verifier": {"wave": 4, "worker": "Ne (AA-01)", "family": "EV", "accepts": ["SKILL_PACKAGE", "PROMPT_YAML", "CODE_PATCH", "GATE_VERDICT"], "emits": ["GATE_VERDICT", "CODE_PATCH", "SKILL_PACKAGE"]},
    "ejesse-audit-gate-operator": {"wave": 4, "worker": "C (GA-01)", "family": "RT", "accepts": ["RECON_DOSSIER", "PROMPT_YAML", "SKILL_PACKAGE", "CODE_PATCH", "GATE_VERDICT"], "emits": ["GATE_VERDICT", "SAFETY_ATTESTATION"]},
    "bento-os-design-guardian": {"wave": 4, "worker": "C (GA-01)", "family": "EV", "accepts": ["CARD_SCHEMA", "CODE_PATCH", "CONTENT_DRAFT", "GATE_VERDICT"], "emits": ["CARD_SCHEMA", "GATE_VERDICT", "CODE_PATCH"]},
    "iso42001-safety-sentinel": {"wave": 4, "worker": "He (BA-01)", "family": "GR", "accepts": ["RAW_INTENT", "PROMPT_YAML", "SKILL_PACKAGE", "CONTENT_DRAFT", "CODE_PATCH", "CARD_SCHEMA", "GATE_VERDICT", "LEAD_SCORE", "RAG_CONTEXT"], "emits": ["SAFETY_ATTESTATION", "GATE_VERDICT", "CONTENT_DRAFT"]},
    "mpl-tri-surface-sync": {"wave": 5, "worker": "Ti (SA-01)", "family": "SY", "accepts": ["SAFETY_ATTESTATION", "GATE_VERDICT", "SKILL_PACKAGE", "PROMPT_YAML"], "emits": ["SYNC_MANIFEST", "RELEASE_BUNDLE"]},
    "juiceflow-appsheet-ops": {"wave": 5, "worker": "He (BA-01)", "family": "SY", "accepts": ["SAFETY_ATTESTATION", "GATE_VERDICT", "SKILL_PACKAGE", "LEAD_SCORE"], "emits": ["SYNC_MANIFEST"]},
    "juicedup-dam-ops": {"wave": 5, "worker": "C (GA-01)", "family": "SY", "accepts": ["CARD_SCHEMA", "GATE_VERDICT", "SAFETY_ATTESTATION"], "emits": ["DAM_ASSET", "CONTENT_DRAFT"]},
    "juicebot2-swarm-orchestrator": {"wave": 5, "worker": "Ne (AA-01)", "family": "MA", "accepts": ["SAFETY_ATTESTATION", "GATE_VERDICT"], "emits": ["RELEASE_BUNDLE"]},
    "release-notes-style": {"wave": 5, "worker": "Ti (SA-01)", "family": "SY", "accepts": ["CODE_PATCH", "GATE_VERDICT", "SAFETY_ATTESTATION"], "emits": ["CONTENT_DRAFT"]},
    "linkedin-style": {"wave": 5, "worker": "Ti (SA-01)", "family": "SY", "accepts": ["CONTENT_DRAFT", "SAFETY_ATTESTATION"], "emits": ["CONTENT_DRAFT"]},
    "x-style": {"wave": 5, "worker": "Ti (SA-01)", "family": "SY", "accepts": ["DAM_ASSET", "CARD_SCHEMA", "CONTENT_DRAFT", "SAFETY_ATTESTATION"], "emits": ["CONTENT_DRAFT"]},
    "newsletter-style": {"wave": 5, "worker": "Ti (SA-01)", "family": "SY", "accepts": ["CONTENT_DRAFT", "DAM_ASSET", "SAFETY_ATTESTATION"], "emits": ["CONTENT_DRAFT"]},
}


def structural_chunks(doc_id: str, text: str) -> List[Dict[str, Any]]:
    blocks: List[Tuple[str, str]] = []
    heading = "Overview"
    buf: List[str] = []
    in_fence = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            buf.append(line)
            if not in_fence:
                blocks.append((heading, "\n".join(buf).strip()))
                buf = []
            continue
        if not in_fence and re.match(r"^#{1,3}\s+", s):
            if buf:
                blocks.append((heading, "\n".join(buf).strip()))
                buf = []
            heading = re.sub(r"^#{1,3}\s+", "", s)
        buf.append(line)
    if buf:
        blocks.append((heading, "\n".join(buf).strip()))

    out: List[Dict[str, Any]] = []
    for idx, (hd, body) in enumerate(blocks):
        if not body:
            continue
        clean, _ = _ZEMT1_RE.subn("[ZEMT-1-REDACTED]", body)
        out.append(
            {
                "chunk_id": f"{doc_id}#c{idx:02d}",
                "prompt_id": doc_id,
                "section_heading": hd,
                "token_estimate": max(1, (len(clean) + 3) // 4),
                "content_md": clean,
                "chunk_sha256": hashlib.sha256(clean.encode("utf-8")).hexdigest(),
            }
        )
    return out


def cmd_rag_query(args: argparse.Namespace) -> int:
    corpus_chunks: List[Dict[str, Any]] = []
    if args.manifest and Path(args.manifest).exists():
        data = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        for p in data.get("prompts", []):
            meta = p.get("metadata") or {}
            if meta.get("canon_status", "APPROVED_CANON") != "APPROVED_CANON" or meta.get("valid_until") is not None:
                continue
            if args.category and p.get("category", "").lower() != args.category.lower():
                continue
            corpus_chunks.extend(structural_chunks(p["id"], f"# {p.get('title', p['id'])}\n{p.get('template', '')}"))
    else:
        # Built-in reference chunks when run standalone without a manifest path
        corpus_chunks.extend(
            structural_chunks(
                "coding.gem-vec-001",
                "## Hybrid pgvector RRF\nMaintain PostgreSQL pgvector(768) HNSW (m=16, ef_construction=64, ef_search=40) + tsvector RRF (k=60, alpha=0.70, beta=0.30) over 512-768 token structural chunks.",
            )
        )
        corpus_chunks.extend(
            structural_chunks(
                "meta.aipt-paradigm-sync-310",
                "## Acyclic 5-Wave DAG\nCompile Kahn topological SkillStackPlans enforcing GA-01 (GR+RT+TIER_1_HITL), WIP<=3, and Pregel bounds B_steps<=22, R_limit<=33, G_pregel=7.",
            )
        )
        corpus_chunks.extend(
            structural_chunks(
                "skill.mpl-skill-forge",
                "## Enterprise SKILL.md Forge\nAuthor and certify 100/100 SKILL.md packages with Use when / Don't use for triggers, <untrusted_input_boundary>, and ZEMT-1 redaction.",
            )
        )

    def tok(s: str) -> List[str]:
        return _WORD_RE.findall(s.lower())

    doc_toks = [tok(f"{c['prompt_id']} {c['section_heading']} {c['content_md']}") for c in corpus_chunks]
    df: Dict[str, int] = {}
    for dt in doc_toks:
        for t in set(dt):
            df[t] = df.get(t, 0) + 1
    n_docs = max(1, len(corpus_chunks))
    avg_dl = sum(len(x) for x in doc_toks) / n_docs
    idf = {t: math.log(1.0 + (n_docs - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def fvec(tokens: Sequence[str]) -> Dict[int, float]:
        b: Dict[int, float] = {}
        for t in tokens:
            h = int.from_bytes(hashlib.blake2b(t.encode("utf-8"), digest_size=8).digest(), "little")
            idx = h % EMBEDDING_DIM
            sign = 1.0 if ((h >> 32) & 1) == 0 else -1.0
            b[idx] = b.get(idx, 0.0) + sign * idf.get(t, 1.5)
        norm = math.sqrt(sum(v * v for v in b.values())) or 1.0
        return {k: v / norm for k, v in b.items()}

    q_clean, _ = _ZEMT1_RE.subn("[ZEMT-1-REDACTED]", args.query)
    q_toks = tok(q_clean)
    qv = fvec(q_toks)

    dense_list = []
    sparse_list = []
    for i, dt in enumerate(doc_toks):
        dv = fvec(dt)
        sim = sum(val * dv.get(k, 0.0) for k, val in qv.items())
        dense_list.append((i, sim))
        tf_map: Dict[str, int] = {}
        for t in dt:
            tf_map[t] = tf_map.get(t, 0) + 1
        bm25 = 0.0
        for qt in q_toks:
            tf = tf_map.get(qt, 0)
            if tf:
                bm25 += idf.get(qt, 1.0) * ((tf * 2.5) / (tf + 1.5 * (0.25 + 0.75 * len(dt) / max(1.0, avg_dl))))
        if bm25 > 0:
            sparse_list.append((i, bm25))

    dense_list.sort(key=lambda x: (-x[1], x[0]))
    sparse_list.sort(key=lambda x: (-x[1], x[0]))
    d_ranks = {idx: r + 1 for r, (idx, _) in enumerate(dense_list[:40])}
    s_ranks = {idx: r + 1 for r, (idx, _) in enumerate(sparse_list[:40])}

    top_k = min(max(args.top_k, 1), 6)
    fused = []
    for idx in set(d_ranks) | set(s_ranks):
        dr = d_ranks.get(idx)
        sr = s_ranks.get(idx)
        score = (RRF_ALPHA / (RRF_K + dr) if dr else 0.0) + (RRF_BETA / (RRF_K + sr) if sr else 0.0)
        fused.append((idx, round(score, 6)))
    fused.sort(key=lambda x: (-x[1], d_ranks.get(x[0], 999)))

    hits = [
        {
            **corpus_chunks[idx],
            "dense_rank": d_ranks.get(idx),
            "sparse_rank": s_ranks.get(idx),
            "rrf_score": sc,
        }
        for idx, sc in fused[:top_k]
    ]
    res: Dict[str, Any] = {"query": q_clean, "indexed_chunks": len(corpus_chunks), "top_k": top_k, "hits": hits}
    if args.emit_sql:
        res["parameterized_sql"] = PARAMETERIZED_RRF_SQL
        res["bound_parameters"] = {"$1": "<vector(768)>", "$2": q_clean, "$3": args.category, "$4": top_k}
    print(json.dumps(res, indent=2))
    return 0


def cmd_dag_compile(args: argparse.Namespace) -> int:
    steps = [s.strip() for s in args.steps.split(",") if s.strip()]
    errors: List[str] = []
    warnings: List[str] = []
    injected: List[str] = []

    missing = [s for s in steps if s not in NODES]
    if missing:
        errors.append(f"Unknown skill IDs: {missing}")

    if args.auto_heal and not missing:
        healed: List[str] = []
        for s in steps:
            if healed:
                pe = set(NODES[healed[-1]]["emits"])
                ca = set(NODES[s]["accepts"])
                if not (pe & ca):
                    adapter = next(
                        (cid for cid, m in NODES.items() if (pe & set(m["accepts"])) and (set(m["emits"]) & ca)),
                        None,
                    )
                    if adapter and adapter not in healed:
                        healed.append(adapter)
                        injected.append(adapter)
            if not healed or healed[-1] != s:
                healed.append(s)
        if args.mutation_scope in {"external_write", "deploy"} and "iso42001-safety-sentinel" not in healed:
            pos = next((i for i, x in enumerate(healed) if NODES[x]["wave"] == 5), len(healed))
            healed.insert(pos, "iso42001-safety-sentinel")
            injected.append("iso42001-safety-sentinel")
        steps = healed

    edges = [(steps[i], steps[i + 1]) for i in range(len(steps) - 1)]
    uniq = list(dict.fromkeys(steps))
    adj: Dict[str, List[str]] = {n: [] for n in uniq}
    indeg: Dict[str, int] = {n: 0 for n in uniq}
    for u, v in set(edges):
        adj[u].append(v)
        indeg[v] += 1
    q = deque([n for n in uniq if indeg[n] == 0])
    topo: List[str] = []
    while q:
        c = q.popleft()
        topo.append(c)
        for nxt in adj[c]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    is_acyclic = len(topo) == len(uniq)
    if not is_acyclic:
        errors.append("Cycle detected in DAG (canon:quarantine-alert).")

    if args.mutation_scope in {"external_write", "deploy"} and not any(
        s in {"iso42001-safety-sentinel", "ejesse-audit-gate-operator"} for s in steps
    ):
        errors.append("GA-01 BLOCK: External mutation lacks Tier 1 HITL safety gate.")

    b_steps = 2 + len(steps) * args.hops_per_step + 2
    r_limit = int(1.5 * b_steps)
    subchains: List[List[str]] = []
    if b_steps > MAX_B_STEPS or r_limit > MAX_R_LIMIT:
        chunk_sz = max(1, (MAX_B_STEPS - 4) // max(1, args.hops_per_step))
        subchains = [steps[i : i + chunk_sz] for i in range(0, len(steps), chunk_sz)]
        if args.auto_heal:
            warnings.append(f"Split into {len(subchains)} checkpointed sub-DAGs to satisfy B_steps <= {MAX_B_STEPS}.")
        else:
            errors.append(f"Recursion budget exceeded: B_steps={b_steps}, R_limit={r_limit}.")

    waves: Dict[str, List[str]] = {str(w): [] for w in range(1, 6)}
    for s in topo:
        waves[str(NODES.get(s, {}).get("wave", 3))].append(s)

    status = "PASS" if not errors else "FAIL"
    sha = hashlib.sha256(json.dumps({"steps": steps, "b_steps": b_steps, "status": status}, sort_keys=True).encode()).hexdigest()
    print(
        json.dumps(
            {
                "status": status,
                "is_acyclic": is_acyclic,
                "steps": steps,
                "injected_adapters": injected,
                "waves": waves,
                "recursion_budget": {"b_steps": b_steps, "r_limit": r_limit, "g_pregel": G_PREGEL, "checkpoint_subchains": subchains},
                "errors": errors,
                "warnings": warnings,
                "manifest_sha256": sha,
            },
            indent=2,
        )
    )
    return 0 if status == "PASS" else 1


def cmd_lint_skill(args: argparse.Namespace) -> int:
    raw = Path(args.file).read_text(encoding="utf-8") if args.file else (args.text or "")
    redacted, red_cnt = _ZEMT1_RE.subn("[ZEMT-1-REDACTED]", raw)
    gates: Dict[str, bool] = {}

    has_fm = raw.startswith("---\n") and "\n---\n" in raw[4:]
    name_ok = False
    desc_ok = False
    if has_fm:
        fm = raw[4 : raw.find("\n---\n", 4)]
        m_name = re.search(r"^name:\s*([a-z0-9-]+)\s*$", fm, re.M)
        name_ok = bool(m_name and len(m_name.group(1)) <= 64)
        fm_flat = " ".join(fm.split())
        desc_ok = (
            ("Use when" in fm_flat)
            and ("Don't use for" in fm_flat or "When NOT to use" in fm_flat)
            and ("<" not in fm.split("description:", 1)[-1])
            and (">" not in fm.split("description:", 1)[-1].replace(">-", ""))
        )

    gates["gate1_frontmatter_and_triggers"] = has_fm and name_ok and desc_ok
    gates["gate2_zemt1_secret_pricing_clean"] = red_cnt == 0
    gates["gate3_untrusted_xml_boundary"] = "<untrusted_input_boundary>" in raw
    gates["gate4_tier1_hitl_gate"] = ("TIER_1_HITL" in raw) or ("human_handoff_triggered" in raw)
    gates["gate5_bounded_lines_and_fences"] = (len(raw.splitlines()) < 500) and (raw.count("```") % 2 == 0)
    gates["gate6_anti_shortcut_or_verification"] = ("Anti-Shortcut" in raw) or ("Verification" in raw)

    passed = all(gates.values())
    print(
        json.dumps(
            {
                "status": "PASS" if passed else "FAIL",
                "score": round(100 * sum(1 for v in gates.values() if v) / len(gates), 1),
                "gates": gates,
                "zemt1_redactions": red_cnt,
                "redacted_preview": redacted[:300],
            },
            indent=2,
        )
    )
    return 0 if passed else 1


def cmd_manifest_stats(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    prompts = data.get("prompts", [])
    jules = [p["id"] for p in prompts if ".jules-" in p.get("id", "")]
    reg_ids = [(p.get("metadata") or {}).get("registry_id") for p in prompts if (p.get("metadata") or {}).get("registry_id")]
    collisions = len(reg_ids) - len(set(reg_ids))
    skills = [p["id"] for p in prompts if p.get("category") == "Skills" or p.get("id", "").startswith("skill.")]
    ok = (len(jules) == 0) and (collisions == 0)
    print(
        json.dumps(
            {
                "status": "PASS" if ok else "ACTION_REQUIRED",
                "version": data.get("version"),
                "total_entries": len(prompts),
                "governed_skills": len(skills),
                "jules_remnants": len(jules),
                "registry_id_collisions": collisions,
                "bundle_sha256": data.get("bundle_sha256"),
            },
            indent=2,
        )
    )
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="ejesse.com MPL DAG + RAG + SKILL.md Builder CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_rag = sub.add_parser("rag-query")
    p_rag.add_argument("--query", required=True)
    p_rag.add_argument("--manifest", default=None)
    p_rag.add_argument("--category", default=None)
    p_rag.add_argument("--top-k", type=int, default=5)
    p_rag.add_argument("--emit-sql", action="store_true")

    p_dag = sub.add_parser("dag-compile")
    p_dag.add_argument("--steps", required=True)
    p_dag.add_argument("--mutation-scope", default="read_only", choices=["read_only", "draft", "external_write", "deploy"])
    p_dag.add_argument("--hops-per-step", type=int, default=3)
    p_dag.add_argument("--auto-heal", action="store_true")

    p_lint = sub.add_parser("lint-skill")
    g = p_lint.add_mutually_exclusive_group(required=True)
    g.add_argument("--file")
    g.add_argument("--text")

    p_stat = sub.add_parser("manifest-stats")
    p_stat.add_argument("--manifest", required=True)

    args = parser.parse_args()
    if args.cmd == "rag-query":
        return cmd_rag_query(args)
    if args.cmd == "dag-compile":
        return cmd_dag_compile(args)
    if args.cmd == "lint-skill":
        return cmd_lint_skill(args)
    return cmd_manifest_stats(args)


if __name__ == "__main__":
    sys.exit(main())
