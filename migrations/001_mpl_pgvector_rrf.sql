-- =============================================================================
-- ejesse.com Master Prompt Library — Hybrid pgvector(768) + tsvector RRF Schema
-- Specification: coding.gem-vec-001 (03.PROMPT-SYS-143) & ISO-ENG-PROMPT-001
-- Target: Neon PostgreSQL 16+ (DATABASE_URL)
--
-- STATUS: Planned / NOT RUN. There is no migration runner in this repo and
-- pgvector availability on the production Neon project is unverified.
-- Do not apply this file until an operator has confirmed, on the target
-- database, that the `vector` extension is available:
--     SELECT name, default_version FROM pg_available_extensions
--      WHERE name = 'vector';
-- and has taken a backup / Neon branch snapshot.
--
-- GUARD: the whole migration runs in one transaction and fails loudly
-- (rolling everything back) if the extension is unavailable, instead of
-- half-applying tables/indexes. CREATE EXTENSION inside a transaction is
-- allowed in PostgreSQL; if the target forbids it, install the extension
-- separately as an operator step first, then re-run this file.
--
-- ROLLBACK (manual, operator-run, destructive — back up first):
--     BEGIN;
--     DROP FUNCTION IF EXISTS mpl_hybrid_rrf_search(vector, text, text, integer);
--     DROP TABLE IF EXISTS mpl_dag_runs;
--     DROP TABLE IF EXISTS mpl_vault_chunks;
--     -- Only if nothing else uses it: DROP EXTENSION IF EXISTS vector;
--     COMMIT;
-- =============================================================================

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_available_extensions WHERE name = 'vector'
    ) THEN
        RAISE EXCEPTION
            'pgvector extension (vector) is not available on this database; '
            'migration 001 aborted, nothing applied. Verify Neon pgvector '
            'availability before retrying.';
    END IF;
END
$$;


CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS mpl_vault_chunks (
    chunk_id          TEXT PRIMARY KEY,
    prompt_id         TEXT NOT NULL,
    registry_id       TEXT NOT NULL,
    category          TEXT NOT NULL,
    subcategory       TEXT NOT NULL DEFAULT '',
    governance_tier   TEXT NOT NULL DEFAULT 'TIER_2_POLICY_BOUND',
    canon_status      TEXT NOT NULL DEFAULT 'APPROVED_CANON'
                      CHECK (canon_status IN ('APPROVED_CANON', 'SUPERSEDED', 'ARCHIVED')),
    valid_from        DATE NOT NULL DEFAULT CURRENT_DATE,
    valid_until       DATE NULL,
    superseded_by     TEXT NULL,
    section_heading   TEXT NOT NULL DEFAULT 'root',
    chunk_index       INTEGER NOT NULL DEFAULT 0,
    token_estimate    INTEGER NOT NULL CHECK (token_estimate > 0),
    content_md        TEXT NOT NULL,
    chunk_sha256      CHAR(64) NOT NULL,
    embedding         vector(768) NOT NULL,
    tsv               tsvector GENERATED ALWAYS AS (
                          setweight(to_tsvector('english', coalesce(prompt_id, '')), 'A') ||
                          setweight(to_tsvector('english', coalesce(section_heading, '')), 'B') ||
                          setweight(to_tsvector('english', coalesce(content_md, '')), 'C')
                      ) STORED,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- HNSW cosine index tuned per mpl-rag-vault-custodian (m = 16, ef_construction = 64)
CREATE INDEX IF NOT EXISTS idx_mpl_vault_chunks_hnsw
    ON mpl_vault_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- GIN lexical full-text index for sparse leg of Reciprocal Rank Fusion
CREATE INDEX IF NOT EXISTS idx_mpl_vault_chunks_tsv_gin
    ON mpl_vault_chunks
    USING gin (tsv);

-- Partial index enforcing anti-stale-document-poisoning validity boundary
CREATE INDEX IF NOT EXISTS idx_mpl_vault_chunks_active_canon
    ON mpl_vault_chunks (category, prompt_id)
    WHERE canon_status = 'APPROVED_CANON' AND valid_until IS NULL;

-- Hash-chained audit ledger for Acyclic 5-Wave SkillStackPlan DAG executions
CREATE TABLE IF NOT EXISTS mpl_dag_runs (
    run_id            TEXT PRIMARY KEY,
    blueprint_id      TEXT NOT NULL,
    mutation_scope    TEXT NOT NULL CHECK (mutation_scope IN ('read_only', 'draft', 'external_write', 'deploy')),
    b_steps           INTEGER NOT NULL CHECK (b_steps <= 22),
    r_limit           INTEGER NOT NULL CHECK (r_limit <= 33),
    g_pregel          INTEGER NOT NULL DEFAULT 7,
    hitl_approved     BOOLEAN NOT NULL DEFAULT FALSE,
    manifest_sha256   CHAR(64) NOT NULL,
    prev_hash         CHAR(64) NOT NULL,
    record_hash       CHAR(64) NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Parameterized Hybrid Reciprocal Rank Fusion (k = 60, alpha = 0.70, beta = 0.30)
-- Usage: SELECT * FROM mpl_hybrid_rrf_search($1::vector(768), $2::text, $3::text, $4::int);
CREATE OR REPLACE FUNCTION mpl_hybrid_rrf_search(
    p_query_embedding vector(768),
    p_query_text      TEXT,
    p_category        TEXT DEFAULT NULL,
    p_top_k           INTEGER DEFAULT 6
)
RETURNS TABLE (
    chunk_id         TEXT,
    prompt_id        TEXT,
    registry_id      TEXT,
    category         TEXT,
    section_heading  TEXT,
    content_md       TEXT,
    chunk_sha256     CHAR(64),
    dense_rank       BIGINT,
    sparse_rank      BIGINT,
    rrf_score        NUMERIC(10, 6)
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_capped_k INTEGER := LEAST(GREATEST(COALESCE(p_top_k, 6), 1), 6);
BEGIN
    PERFORM set_config('hnsw.ef_search', '40', true);

    RETURN QUERY
    WITH active_canon AS (
        SELECT c.*
        FROM mpl_vault_chunks c
        WHERE c.canon_status = 'APPROVED_CANON'
          AND c.valid_until IS NULL
          AND (p_category IS NULL OR lower(c.category) = lower(p_category))
    ),
    dense_leg AS (
        SELECT
            ac.chunk_id,
            ROW_NUMBER() OVER (ORDER BY ac.embedding <=> p_query_embedding ASC) AS d_rank
        FROM active_canon ac
        ORDER BY ac.embedding <=> p_query_embedding ASC
        LIMIT 40
    ),
    sparse_leg AS (
        SELECT
            ac.chunk_id,
            ROW_NUMBER() OVER (
                ORDER BY ts_rank_cd(ac.tsv, websearch_to_tsquery('english', p_query_text)) DESC
            ) AS s_rank
        FROM active_canon ac
        WHERE ac.tsv @@ websearch_to_tsquery('english', p_query_text)
        ORDER BY ts_rank_cd(ac.tsv, websearch_to_tsquery('english', p_query_text)) DESC
        LIMIT 40
    ),
    fused AS (
        SELECT
            COALESCE(d.chunk_id, s.chunk_id) AS cid,
            d.d_rank,
            s.s_rank,
            ROUND(
                (
                    COALESCE(0.70 / (60.0 + d.d_rank), 0.0) +
                    COALESCE(0.30 / (60.0 + s.s_rank), 0.0)
                )::numeric,
                6
            ) AS fused_rrf
        FROM dense_leg d
        FULL OUTER JOIN sparse_leg s ON d.chunk_id = s.chunk_id
    )
    SELECT
        ac.chunk_id,
        ac.prompt_id,
        ac.registry_id,
        ac.category,
        ac.section_heading,
        ac.content_md,
        ac.chunk_sha256,
        f.d_rank,
        f.s_rank,
        f.fused_rrf
    FROM fused f
    JOIN active_canon ac ON ac.chunk_id = f.cid
    ORDER BY f.fused_rrf DESC, COALESCE(f.d_rank, 999) ASC
    LIMIT v_capped_k;
END;
$$;

COMMIT;
