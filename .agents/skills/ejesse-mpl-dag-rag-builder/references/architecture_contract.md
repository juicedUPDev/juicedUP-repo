# ejesse.com Master Prompt Library — DAG, RAG & SKILL.md Architecture Contract

## 1. PostgreSQL 16 `pgvector(768)` + `tsvector` Hybrid RRF Contract

- **Table**: `mpl_vault_chunks`
- **Dense Vector Column**: `embedding vector(768)` (`HNSW` cosine index with `m = 16`, `ef_construction = 64`, query-time `SET LOCAL hnsw.ef_search = 40`).
- **Sparse Lexical Column**: `tsv tsvector GENERATED ALWAYS AS (...) STORED` (`GIN` index weighted `A` on `prompt_id`, `B` on `section_heading`, `C` on `content_md`).
- **Reciprocal Rank Fusion Formula**:
  $$\text{RRF}(d) = \frac{0.70}{60 + \text{rank}_{\text{dense}}(d)} + \frac{0.30}{60 + \text{rank}_{\text{sparse}}(d)}$$
- **Anti-Stale-Document-Poisoning Filter**: Every query enforces `WHERE canon_status = 'APPROVED_CANON' AND valid_until IS NULL` and caps returned chunks at `LEAST($4, 6)` with start/end `<VAULT_CONTEXT>` spotlighting.
- **Zero SQL Interpolation**: All queries bind `$1` (`vector(768)`), `$2` (`websearch_to_tsquery` string), `$3` (`category` filter), and `$4` (`top_k`).

## 2. Acyclic 5-Wave `SkillStackPlan` DAG & Elemental Workers

| Wave | Execution Role | Elemental Workers | Governance Invariant |
| :--- | :--- | :--- | :--- |
| **Wave 1** | Read-Only Recon & Intake | `He (BA-01)`, `C (GA-01)` | Strictly `readonly` subcommands; zero state mutation |
| **Wave 2** | Hybrid RAG Grounding & Domain Math | `Ne (AA-01)`, `Ti (SA-01)` | `APPROVED_CANON` chunks only; `k <= 6` |
| **Wave 3** | Zero-Trust XML & `SKILL.md` Forge | `Ne (AA-01)`, `C (GA-01)` | `100/100` 10-Dim lint + 6 Enterprise Readiness Gates |
| **Wave 4** | AIPT `GA-01` Guardrails & Gate Audit | `He (BA-01)`, `C (GA-01)` | Mandatory `GR + RT` (`iso42001-safety-sentinel`) |
| **Wave 5** | `TIER_1_HITL` Sync & Release | `Ti (SA-01)`, `Ne (AA-01)` | Draft PR / dry-run diff; `30,000 ms` LockService mutex |

- **Pregel Recursion Ceiling**: `B_steps = 2 + (Steps * Hops) + 2 <= 22`, `R_limit = floor(1.5 * B_steps) <= 33`, `G_pregel = 7`.
- **WIP Cap**: At most `3` active skills per wave (`WAITLIST_NEXT_SPRINT` overflow queue).

## 3. Closed-Enum 36 AI Governance Labels (9 Namespaces)

- `eco:` (`eco:ejesse-com`, `eco:juicedup`, `eco:hustlehack`)
- `pillar:` (`pillar:01-eco` through `pillar:07-hh`)
- `cohort:` (`cohort:b2b-enterprise`, `cohort:pro-operator`, `cohort:developer`, `cohort:creator`)
- `gov:` (`gov:tier-1-hitl`, `gov:tier-2-policy-bound`, `gov:tier-3-autonomous`)
- `canon:` (`canon:verified-locked`, `canon:omega-sync`, `canon:pro-vault`, `canon:quarantine-alert`)
- `status:` (`status:stable`, `status:draft`, `status:deprecated`)
- `fw:` (`fw:zero-trust-xml`, `fw:costar-6d`, `fw:skill-md`, `fw:dag-rag`)
- `budget:` (`budget:spark-fast`, `budget:standard-8k`, `budget:deep-32k`)
- `audit:` (`audit:iso42001-certified`, `audit:eu-ai-act-art50`, `audit:zemt1-clean`, `audit:collision-fix`, `audit:audit-required`)

## 4. FastMCP OAuth 2.1 Scopes & Tool Annotations

- `mpl_rag_hybrid_search` -> `mcp:tool:mpl_rag:read` (`readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`)
- `mpl_dag_compile_plan` -> `mcp:tool:mpl_dag:compile` (`readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`)
- `mpl_skill_audit_zemt1` -> `mcp:tool:mpl_skill:lint` (`readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`)
