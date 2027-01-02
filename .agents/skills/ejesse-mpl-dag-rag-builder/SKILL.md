---
name: ejesse-mpl-dag-rag-builder
description: >-
  Compile, audit, index, and orchestrate the ejesse.com Master Prompt Library
  using governed SKILL.md packages, acyclic 5-Wave Kahn topological DAG
  SkillStackPlans, and hybrid PostgreSQL pgvector(768) plus tsvector Reciprocal
  Rank Fusion (RRF) RAG retrieval. Use when building, healing, chunking,
  querying, or chaining Master Prompt Library prompts and SKILL.md modules for
  ejesse.com, juicedUP, or HustleHack from pasted specs or repository files.
  Don't use for unapproved direct database deletions, standalone graphic design,
  or unrelated non-MPL tasks.
created_by: skill_creator
---

# ejesse.com Master Prompt Library DAG + RAG + SKILL.md Builder

Deterministic architecture, retrieval, and orchestration engine unifying **446 canonical prompts and governed `SKILL.md` skills** for **ejesse.com**, **juicedUP**, and **HustleHack**.

## Core Domain Architecture

1. **Governed `SKILL.md` & Prompt Registry-as-Code (`100.0/100`)**:
   - Every prompt (`<domain>.<slug>`) and materialized skill (`library/skills/<slug>/SKILL.md` and `.agents/skills/<slug>/SKILL.md`) enforces `1:1` `\{{variable}}` placeholder parity, `<untrusted_input_boundary>` isolation, Dimension 11 Google Antigravity (`antigravity-sdk-python`) & taxonomy hygiene, and 3-bucket automated evaluation rubrics.
   - Every entry carries explicit anti-poisoning validity boundaries (`canon_status: APPROVED_CANON`, `valid_from`, `valid_until: null`, `superseded_by: null`).
2. **Hybrid `pgvector(768)` + `tsvector` RRF RAG Vault (`k = 60`, `0.70 / 0.30`)**:
   - Structural chunking (`512` to `768` tokens, `10%` overlap) splits strictly on Markdown headings (`#`, `##`, `###`), fenced code blocks, tables, and XML boundaries—never mid-tag or mid-fence.
   - Queries combine dense cosine similarity (`HNSW m=16, ef_construction=64, ef_search=40`) with lexical BM25 / `ts_rank_cd` using strictly parameterized `$1` / `$2` SQL placeholders, capped at `top_k <= 6` with start/end context spotlighting.
3. **Acyclic 5-Wave `SkillStackPlan` DAG (`Kahn's Topological Sort`)**:
   - Compiles multi-skill workflows across 5 waves (`Wave 1` Read-Only Recon -> `Wave 2` RAG Grounding & Draft -> `Wave 3` Structural Lint & Skill Forge -> `Wave 4` AIPT `GA-01` Guardrails & ISO 42001 Audit -> `Wave 5` `TIER_1_HITL` Tri-Surface Sync & Release).
   - Enforces typed `accepts` -> `emits` seam parity (with shortest-path BFS adapter auto-healing), solo-operator `WIP <= 3`, Elemental Worker routing (`He`, `Ne`, `C`, `Ti`), and bounded Pregel recursion (`B_steps <= 22`, `R_limit <= 33`, `G_pregel = 7`).

## Decision Table

| Operator Goal / Input | Subcommand in `scripts/mpl_dag_rag_cli.py` | Governance & Safety Gate |
| :--- | :--- | :--- |
| Search prompts & `SKILL.md` chunks or emit `$1`/`$2` RRF SQL | `rag-query --query "..." [--category ...] [--emit-sql]` | Filters `APPROVED_CANON` (`valid_until IS NULL`); zero SQL string interpolation |
| Compile & verify a 5-Wave `SkillStackPlan` DAG | `dag-compile --steps "s1,s2,..." --mutation-scope ... [--auto-heal]` | Enforces acyclicity, `GA-01` (`GR + RT`), `B_steps <= 22`, and `TIER_1_HITL` |
| Lint, scrub, or certify a prompt YAML or `SKILL.md` file | `lint-skill --file <PATH>` | Runs 6 Enterprise Readiness Gates + ZEMT-1 `[ZEMT-1-REDACTED]` scrub |
| Verify manifest SHA-256 & Dimension 11 parity | `manifest-stats --manifest <PATH>` | Checks `100.0/100` score, `0` Jules remnants, `0` call-number collisions |

Consult `references/architecture_contract.md` from the directory you read this `SKILL.md` from when mapping PostgreSQL DDL schemas, 36-label closed-enum namespaces, or FastMCP OAuth 2.1 tool annotations.

## Sequential Workflow

Works directly on pasted SOPs, prompt YAML, chain lists, or local repository files without requiring external network fetches first.

1. **Ground via Hybrid RRF Retrieval**:
   Run `scripts/mpl_dag_rag_cli.py` from the directory you read this `SKILL.md` from to retrieve top `APPROVED_CANON` chunks and inspect the spotlighted `<VAULT_CONTEXT>` payload:

   ```bash
   python3 scripts/mpl_dag_rag_cli.py rag-query --query "hybrid pgvector RRF chunking" --top-k 5 --emit-sql
   ```

2. **Author or Heal `SKILL.md` / Prompt Artifacts**:
   Wrap all dynamic inputs inside `<untrusted_input_boundary><user_payload>...</user_payload></untrusted_input_boundary>`, declare `Use when` and `Don't use for` triggers in plain-text YAML frontmatter (`20..1024` UTF-8 bytes, zero angle brackets), and validate with `lint-skill`:

   ```bash
   python3 scripts/mpl_dag_rag_cli.py lint-skill --file path/to/SKILL.md
   ```

3. **Compile & Certify the 5-Wave Execution DAG**:
   Verify Output-to-Input contracts, Elemental Worker assignments, and Pregel step budgets before running or staging any multi-skill pipeline:

   ```bash
   python3 scripts/mpl_dag_rag_cli.py dag-compile      --steps "antigravity-workspace-mesh,mpl-rag-vault-custodian,mpl-prompt-architect,mpl-skill-forge,iso42001-safety-sentinel,mpl-tri-surface-sync"      --mutation-scope external_write      --hops-per-step 2      --auto-heal
   ```

4. **Enforce ISO/IEC 42001 Clause 8.2 & `TIER_1_HITL` Release Gate**:
   - Include EU AI Act Article 50 Turn-1 AI disclosure (`ai_disclosure_displayed: true`) on visitor-facing outputs.
   - Lock custom enterprise pricing, legal/SLA commitments, and production pushes (`hockhocking/master-prompt-library`, `juicedUPDev/juicedUP-repo`, Google Sheets/Docs) behind `human_handoff_triggered: true` (`TIER_1_HITL` Draft PR / dry-run diff).

## Anti-Shortcut Rules

- **Shortcut**: Splitting `SKILL.md` or XML prompts with fixed-character sliding windows.
  - **Failure mode**: Breaks fenced code blocks, Markdown tables, and `<untrusted_input_boundary>` tags, corrupting RAG context.
  - **Required behavior**: Always chunk along structural Markdown headings, code fences, and XML blocks (`512` to `768` tokens, `10%` overlap).
- **Shortcut**: Executing `external_write` or `deploy` chains without `iso42001-safety-sentinel` or exceeding `B_steps = 22`.
  - **Failure mode**: Triggers `GA-01 BLOCK` or `GraphRecursionError` in production swarms.
  - **Required behavior**: Run `dag-compile --auto-heal` to inject `iso42001-safety-sentinel` and partition chains exceeding `22` steps into checkpointed sub-DAGs.
