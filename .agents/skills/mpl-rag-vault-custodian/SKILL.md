---
name: mpl-rag-vault-custodian
description: Audit PostgreSQL pgvector(768) HNSW indices, generate parameterized hybrid Reciprocal Rank Fusion (RRF) SQL, and enforce structural Markdown chunking across knowledge vaults.
allowed-tools: mpl gdrive
---

# Vector RAG & Knowledge Vault Custodian (`/mpl-rag-vault-custodian`)

## Summary

Maintain hybrid PostgreSQL `pgvector(768)` + `tsvector` Reciprocal Rank Fusion (`k=60`) indices, structural Markdown chunking (`512-768` tokens, `10%` overlap), and safe dead-link vault pruning using `coding.gem-vec-001`.

## When to Use

- Invoke `/mpl-rag-vault-custodian` when generating hybrid RRF SQL queries, tuning HNSW (`m=16`, `ef_construction=64`, `ef_search=40`), or auditing orphaned embeddings after Drive spec updates.

## Workflow

1. **Render the Parameterized Vault Audit Directive**:

```bash
python3 -m mpl render coding.gem-vec-001   -v target_knowledge_base="production_vault_embeddings"   -v raw_vault_payload="Audit orphaned Drive spec chunks and emit parameterized hybrid RRF SQL"
```

2. **Verify Prompt Spec Index Coverage**:

```bash
python3 -m mpl scan --json
```

## Guardrails

- Never interpolate raw user strings into SQL; require `$1` / `$2` parameterized placeholders.
- Gate all destructive `DELETE`, `TRUNCATE`, or `REINDEX` database operations behind explicit Tier 1 HITL confirmation.

## Gotchas

- Never split Markdown specifications with fixed-character splitters; split strictly along `#`, `##`, `###`, fenced code blocks, and tables so code and XML tags stay intact.

## Verification

- Confirm `python3 -m mpl eval --prompt-id coding.gem-vec-001` passes `100%` of rubric checks.
