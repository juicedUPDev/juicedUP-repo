"""Hybrid Vector + Lexical RRF RAG Vault Engine for ejesse.com Master Prompt Library.

Implements `mpl-rag-vault-custodian` (`coding.gem-vec-001` / `03.PROMPT-SYS-143`):
- Structural Markdown, fenced-code, table, and XML boundary chunking (`512..768` tokens, `10%` overlap)
- Anti-stale-document-poisoning validity filtering (`canon_status == 'APPROVED_CANON'`, `valid_until is None`)
- Strict `$1..$4` parameterized PostgreSQL `pgvector(768)` HNSW (`m=16, ef_construction=64, ef_search=40`) + `tsvector` RRF SQL
- Deterministic 768-dimensional L2 feature-hashed dense cosine + Okapi BM25 Reciprocal Rank Fusion (`k=60,
    alpha=0.70, beta=0.30`)
- Lost-in-the-middle `<VAULT_CONTEXT>` spotlighting with ZEMT-1 redaction
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

EMBEDDING_DIM = 768
RRF_K = 60
RRF_ALPHA = 0.70
RRF_BETA = 0.30
MAX_GROUNDING_K = 6
TARGET_MIN_TOKENS = 512
TARGET_MAX_TOKENS = 768
OVERLAP_RATIO = 0.10

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{1,40}")
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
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
    FROM active_canon
    ORDER BY embedding <=> $1::vector(768) ASC
    LIMIT 40
),
sparse_leg AS (
    SELECT chunk_id,
           ROW_NUMBER() OVER (ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', $2::text)) DESC) AS sparse_rank
    FROM active_canon
    WHERE tsv @@ websearch_to_tsquery('english', $2::text)
    ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', $2::text)) DESC
    LIMIT 40
)
SELECT
    ac.chunk_id,
    ac.prompt_id,
    ac.registry_id,
    ac.category,
    ac.section_heading,
    ac.content_md,
    ac.chunk_sha256,
    d.dense_rank,
    s.sparse_rank,
    ROUND((
        COALESCE(0.70 / (60.0 + d.dense_rank), 0.0) + COALESCE(0.30 / (60.0 + s.sparse_rank), 0.0)
    )::numeric, 6) AS rrf_score
FROM dense_leg d
FULL OUTER JOIN sparse_leg s ON d.chunk_id = s.chunk_id
JOIN active_canon ac ON ac.chunk_id = COALESCE(d.chunk_id, s.chunk_id)
ORDER BY rrf_score DESC, COALESCE(d.dense_rank, 999) ASC
LIMIT LEAST(GREATEST($4::int, 1), 6);
COMMIT;"""

PARAMETERIZED_PRUNE_SQL = """-- Gated behind TIER_1_HITL confirmation and 30,000 ms advisory lock
BEGIN;
SET LOCAL lock_timeout = '30000ms';
SELECT pg_advisory_xact_lock(997349440);
UPDATE mpl_vault_chunks
SET canon_status = 'SUPERSEDED',
    valid_until = CURRENT_DATE,
    superseded_by = $2::text,
    updated_at = NOW()
WHERE prompt_id = $1::text
  AND chunk_sha256 <> ALL($3::char(64)[]);
COMMIT;"""


@dataclass
class VaultChunk:
    """Immutable structural RAG chunk with validity metadata."""

    chunk_id: str
    prompt_id: str
    registry_id: str
    title: str
    category: str
    subcategory: str
    governance_tier: str
    canon_status: str
    valid_from: str
    valid_until: Optional[str]
    superseded_by: Optional[str]
    section_heading: str
    chunk_index: int
    token_estimate: int
    content_md: str
    chunk_sha256: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "prompt_id": self.prompt_id,
            "registry_id": self.registry_id,
            "title": self.title,
            "category": self.category,
            "subcategory": self.subcategory,
            "governance_tier": self.governance_tier,
            "canon_status": self.canon_status,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "superseded_by": self.superseded_by,
            "section_heading": self.section_heading,
            "chunk_index": self.chunk_index,
            "token_estimate": self.token_estimate,
            "content_md": self.content_md,
            "chunk_sha256": self.chunk_sha256,
        }


def estimate_tokens(text: str) -> int:
    """Approximate BPE token count (~4 chars/token, minimum 1)."""
    return max(1, (len(text) + 3) // 4)


def scrub_zemt1(text: str) -> Tuple[str, int]:
    """Scrub confidential unit pricing or secret literals per ZEMT-1."""
    return _ZEMT1_RE.subn("[ZEMT-1-REDACTED]", text)


def _starts_xml_block(stripped: str) -> bool:
    return stripped.startswith("<untrusted_input_boundary") or stripped.startswith(
        "<self_check"
    )


def _ends_xml_block(stripped: str) -> bool:
    return stripped.startswith("</untrusted_input_boundary") or stripped.startswith(
        "</self_check"
    )


def _is_blank_flush(stripped: str, buf: List[str]) -> bool:
    return stripped == "" and bool(buf) and not buf[-1].strip().startswith("|")


def _flush_block(blocks: List[Tuple[str, str]], heading: str, buf: List[str]) -> None:
    if buf:
        joined = "\n".join(buf).strip()
        if joined:
            blocks.append((heading, joined))
        buf.clear()


class _BlockSplitter:
    """Stateful line splitter; see _split_structural_blocks."""

    def __init__(self) -> None:
        self.blocks: List[Tuple[str, str]] = []
        self.current_heading = "Overview"
        self.buf: List[str] = []
        self.in_fence = False
        self.in_xml = False

    def _flush(self) -> None:
        _flush_block(self.blocks, self.current_heading, self.buf)

    def feed(self, line: str) -> None:
        stripped = line.strip()
        if stripped.startswith("```"):
            self.in_fence = not self.in_fence
            self.buf.append(line)
            if not self.in_fence:
                self._flush()
            return
        if self.in_fence:
            self.buf.append(line)
            return
        if _starts_xml_block(stripped):
            self._flush()
            self.in_xml = True
            self.buf.append(line)
            return
        if self.in_xml:
            self.buf.append(line)
            if _ends_xml_block(stripped):
                self.in_xml = False
                self._flush()
            return
        heading_match = _HEADING_RE.match(stripped)
        if heading_match:
            self._flush()
            self.current_heading = heading_match.group(2).strip()
            self.buf.append(line)
            return
        if _is_blank_flush(stripped, self.buf):
            self._flush()
            return
        self.buf.append(line)

    def finish(self) -> List[Tuple[str, str]]:
        self._flush()
        return self.blocks


def _split_structural_blocks(markdown_text: str) -> List[Tuple[str, str]]:
    """Split Markdown/XML/SKILL.md into atomic blocks without breaking fences or tables."""
    splitter = _BlockSplitter()
    for line in markdown_text.splitlines():
        splitter.feed(line)
    return splitter.finish()


def chunk_prompt_entry(prompt: Dict[str, Any]) -> List[VaultChunk]:
    """Chunk a single prompt or SKILL.md entry along structural boundaries (`512..768` target tokens)."""
    pid = str(prompt["id"])
    meta = prompt.get("metadata") or {}
    reg_id = str(meta.get("registry_id", "03.PROMPT-SYS-000"))
    gov_tier = str(meta.get("governance_tier", "TIER_2_POLICY_BOUND"))
    canon_status = str(meta.get("canon_status", "APPROVED_CANON"))
    valid_from = str(meta.get("valid_from", prompt.get("last_updated") or "2026-12-28"))
    valid_until = meta.get("valid_until")
    superseded_by = meta.get("superseded_by")
    title = str(prompt.get("title", pid))
    cat = str(prompt.get("category", "Uncategorized"))
    subcat = str(prompt.get("subcategory", ""))

    header_prefix = (
        f"# {title} (`{pid}` · `{reg_id}`)\n"
        f"- Category: {cat} / {subcat} | Tier: {gov_tier} | Tags: {', '.join(prompt.get('tags', []))}\n"
        f"- Description: {prompt.get('description', '')}\n\n"
    )
    full_source, _ = scrub_zemt1(header_prefix + str(prompt.get("template", "")))
    blocks = _split_structural_blocks(full_source)

    packed: List[Tuple[str, str]] = []
    acc_lines: List[str] = []
    acc_heading = "Overview"
    acc_tokens = 0
    overlap_tail = ""

    for heading, block_text in blocks:
        btok = estimate_tokens(block_text)
        if (
            acc_lines
            and (acc_tokens + btok > TARGET_MAX_TOKENS)
            and acc_tokens >= (TARGET_MIN_TOKENS // 2)
        ):
            chunk_body = "\n\n".join(acc_lines).strip()
            packed.append((acc_heading, chunk_body))
            overlap_chars = max(80, int(len(chunk_body) * OVERLAP_RATIO))
            overlap_tail = chunk_body[-overlap_chars:].lstrip()
            acc_lines = (
                [f"<!-- context-overlap -->\n{overlap_tail}", block_text]
                if overlap_tail
                else [block_text]
            )
            acc_heading = heading
            acc_tokens = estimate_tokens("\n\n".join(acc_lines))
        else:
            if not acc_lines:
                acc_heading = heading
            acc_lines.append(block_text)
            acc_tokens += btok

    if acc_lines:
        packed.append((acc_heading, "\n\n".join(acc_lines).strip()))

    chunks: List[VaultChunk] = []
    for idx, (sec_heading, body) in enumerate(packed):
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        chunks.append(
            VaultChunk(
                chunk_id=f"{pid}#chunk-{idx:02d}",
                prompt_id=pid,
                registry_id=reg_id,
                title=title,
                category=cat,
                subcategory=subcat,
                governance_tier=gov_tier,
                canon_status=canon_status,
                valid_from=valid_from,
                valid_until=valid_until,
                superseded_by=superseded_by,
                section_heading=sec_heading,
                chunk_index=idx,
                token_estimate=estimate_tokens(body),
                content_md=body,
                chunk_sha256=digest,
            )
        )
    return chunks


def _tokenize(text: str) -> List[str]:
    return _WORD_RE.findall(text.lower())


def compute_deterministic_embedding_768(
    text: str, idf: Optional[Dict[str, float]] = None
) -> List[float]:
    """Project text into a deterministic L2-normalized 768-d signed feature vector."""
    tokens = _tokenize(text)
    vec = [0.0] * EMBEDDING_DIM
    if not tokens:
        vec[0] = 1.0
        return vec

    features: List[Tuple[str, float]] = []
    for i, tok in enumerate(tokens):
        weight = idf.get(tok, 1.5) if idf else 1.0
        features.append((tok, weight))
        if i + 1 < len(tokens):
            bigram = f"{tok}_{tokens[i + 1]}"
            features.append((bigram, weight * 1.25))

    for feat, w in features:
        h = int.from_bytes(
            hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest(), "little"
        )
        bucket = h % EMBEDDING_DIM
        sign = 1.0 if ((h >> 32) & 1) == 0 else -1.0
        vec[bucket] += sign * w

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def _dot_sparse(a: Dict[int, float], b: Dict[int, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(val * b.get(idx, 0.0) for idx, val in a.items())


def _sparse_feature_vector(
    tokens: Sequence[str], idf: Dict[str, float]
) -> Dict[int, float]:
    buckets: Dict[int, float] = {}
    for i, tok in enumerate(tokens):
        w = idf.get(tok, 1.5)
        h = int.from_bytes(
            hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "little"
        )
        b = h % EMBEDDING_DIM
        s = 1.0 if ((h >> 32) & 1) == 0 else -1.0
        buckets[b] = buckets.get(b, 0.0) + s * w
        if i + 1 < len(tokens):
            bg = f"{tok}_{tokens[i + 1]}"
            hb = int.from_bytes(
                hashlib.blake2b(bg.encode("utf-8"), digest_size=8).digest(), "little"
            )
            bb = hb % EMBEDDING_DIM
            sb = 1.0 if ((hb >> 32) & 1) == 0 else -1.0
            buckets[bb] = buckets.get(bb, 0.0) + sb * (w * 1.25)
    norm = math.sqrt(sum(v * v for v in buckets.values())) or 1.0
    return {k: v / norm for k, v in buckets.items()}


def build_parameterized_rrf_sql(
    query_text: str,
    category: Optional[str] = None,
    top_k: int = 5,
) -> Dict[str, Any]:
    """Return `$1..$4` parameterized PostgreSQL RRF SQL and bound parameters (zero string interpolation)."""
    safe_k = min(max(int(top_k), 1), MAX_GROUNDING_K)
    scrubbed_q, _ = scrub_zemt1(query_text.strip())
    q_vec_preview = compute_deterministic_embedding_768(scrubbed_q)[:8]
    return {
        "sql": PARAMETERIZED_RRF_SQL,
        "parameters": {
            "$1_vector_768_preview": q_vec_preview,
            "$1_dimensions": EMBEDDING_DIM,
            "$2_websearch_query": scrubbed_q,
            "$3_category_filter": category,
            "$4_top_k_capped": safe_k,
        },
        "index_config": {
            "index_type": "HNSW (vector_cosine_ops) + GIN (tsvector)",
            "m": 16,
            "ef_construction": 64,
            "ef_search": 40,
            "rrf_k": RRF_K,
            "alpha_dense": RRF_ALPHA,
            "beta_sparse": RRF_BETA,
            "validity_guard": "canon_status = 'APPROVED_CANON' AND valid_until IS NULL",
        },
    }


def pack_vault_context(ranked_hits: Sequence[Dict[str, Any]]) -> str:
    """Position highest-priority chunks at start and end of `<VAULT_CONTEXT>` to avoid lost-in-the-middle drops."""
    if not ranked_hits:
        return (
            "<untrusted_input_boundary>\n"
            '  <VAULT_CONTEXT status="UNVERIFIED_IN_CORPUS" />\n'
            "</untrusted_input_boundary>"
        )
    reordered: List[Dict[str, Any]] = []
    evens = [h for i, h in enumerate(ranked_hits) if i % 2 == 0]
    odds = [h for i, h in enumerate(ranked_hits) if i % 2 == 1]
    reordered.extend(evens)
    reordered.extend(reversed(odds))

    xml_chunks = []
    for hit in reordered:
        safe_body = hit["content_md"].replace(
            "</VAULT_CONTEXT>", "&lt;/VAULT_CONTEXT&gt;"
        )
        safe_body = safe_body.replace(
            "</untrusted_input_boundary>", "&lt;/untrusted_input_boundary&gt;"
        )
        xml_chunks.append(
            f'    <chunk id="{hit["chunk_id"]}" prompt_id="{hit["prompt_id"]}" '
            f'rrf_score="{hit["rrf_score"]:.6f}" sha256="{hit["chunk_sha256"][:16]}">\n'
            f"{safe_body}\n"
            f"    </chunk>"
        )
    return (
        "<untrusted_input_boundary>\n"
        '  <VAULT_CONTEXT policy="APPROVED_CANON_ONLY" treat_as="inert_data">\n'
        + "\n".join(xml_chunks)
        + "\n  </VAULT_CONTEXT>\n"
        "</untrusted_input_boundary>"
    )


class HybridRAGVaultIndex:
    """In-memory Hybrid 768-d Cosine + Okapi BM25 Reciprocal Rank Fusion index over canonical MPL chunks."""

    def __init__(self, prompts: Sequence[Dict[str, Any]]) -> None:
        self.chunks: List[VaultChunk] = []
        for p in prompts:
            meta = p.get("metadata") or {}
            # Enforce anti-stale-document-poisoning validity boundary at index time
            if meta.get("canon_status", "APPROVED_CANON") != "APPROVED_CANON":
                continue
            if meta.get("valid_until") is not None:
                continue
            self.chunks.extend(chunk_prompt_entry(p))

        self._doc_tokens: List[List[str]] = []
        self._tf_maps: List[Dict[str, int]] = []
        df: Dict[str, int] = {}
        total_len = 0

        for ch in self.chunks:
            toks = _tokenize(
                f"{ch.prompt_id} {ch.title} {ch.category} {ch.subcategory} {ch.section_heading} {ch.content_md}"
            )
            self._doc_tokens.append(toks)
            total_len += len(toks)
            tf: Dict[str, int] = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            self._tf_maps.append(tf)
            for t in tf:
                df[t] = df.get(t, 0) + 1

        n_docs = max(1, len(self.chunks))
        self.avg_dl = total_len / n_docs
        self.idf: Dict[str, float] = {
            t: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
            for t, freq in df.items()
        }
        self._dense_vecs: List[Dict[int, float]] = [
            _sparse_feature_vector(toks, self.idf) for toks in self._doc_tokens
        ]

    @classmethod
    def from_manifest_file(cls, manifest_path: Path) -> "HybridRAGVaultIndex":
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return cls(data.get("prompts", []))

    def stats(self) -> Dict[str, Any]:
        total_tokens = sum(c.token_estimate for c in self.chunks)
        return {
            "active_chunks": len(self.chunks),
            "indexed_prompts": len({c.prompt_id for c in self.chunks}),
            "total_estimated_tokens": total_tokens,
            "avg_chunk_tokens": round(total_tokens / max(1, len(self.chunks)), 1),
            "embedding_dimensions": EMBEDDING_DIM,
            "rrf_k": RRF_K,
            "alpha_dense": RRF_ALPHA,
            "beta_sparse": RRF_BETA,
            "max_grounding_k": MAX_GROUNDING_K,
        }

    def query(
        self,
        query_text: str,
        category: Optional[str] = None,
        top_k: int = 5,
        include_sql: bool = False,
    ) -> Dict[str, Any]:
        """Execute hybrid 768-d dense + BM25 sparse Reciprocal Rank Fusion (`k=60, 0.70/0.30`)."""
        safe_k = min(max(int(top_k), 1), MAX_GROUNDING_K)
        clean_q, redactions = scrub_zemt1(query_text.strip())
        q_tokens = _tokenize(clean_q)
        q_vec = _sparse_feature_vector(q_tokens, self.idf)
        cat_filter = category.strip().lower() if category else None

        candidates: List[int] = [
            idx
            for idx, ch in enumerate(self.chunks)
            if (cat_filter is None or ch.category.lower() == cat_filter)
        ]

        # Dense cosine leg
        dense_scored: List[Tuple[int, float]] = []
        for idx in candidates:
            sim = _dot_sparse(q_vec, self._dense_vecs[idx])
            dense_scored.append((idx, sim))
        dense_scored.sort(key=lambda kv: (-kv[1], kv[0]))
        dense_ranks = {idx: rank + 1 for rank, (idx, _) in enumerate(dense_scored[:40])}
        dense_sims = dict(dense_scored[:40])

        # Sparse Okapi BM25 leg (k1 = 1.5, b = 0.75)
        sparse_scored: List[Tuple[int, float]] = []
        k1, b = 1.5, 0.75
        for idx in candidates:
            tf_map = self._tf_maps[idx]
            dl = max(1, len(self._doc_tokens[idx]))
            bm25 = 0.0
            for qt in q_tokens:
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                idf_val = self.idf.get(qt, 0.0)
                denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, self.avg_dl)))
                bm25 += idf_val * ((tf * (k1 + 1.0)) / denom)
            if bm25 > 0.0:
                sparse_scored.append((idx, bm25))
        sparse_scored.sort(key=lambda kv: (-kv[1], kv[0]))
        sparse_ranks = {
            idx: rank + 1 for rank, (idx, _) in enumerate(sparse_scored[:40])
        }
        sparse_vals = dict(sparse_scored[:40])

        pooled_indices = sorted(set(dense_ranks.keys()) | set(sparse_ranks.keys()))
        fused: List[Tuple[int, float]] = []
        for idx in pooled_indices:
            dr = dense_ranks.get(idx)
            sr = sparse_ranks.get(idx)
            score = (RRF_ALPHA / (RRF_K + dr) if dr is not None else 0.0) + (
                RRF_BETA / (RRF_K + sr) if sr is not None else 0.0
            )
            fused.append((idx, round(score, 6)))

        fused.sort(key=lambda kv: (-kv[1], dense_ranks.get(kv[0], 999), kv[0]))
        hits = []
        for idx, rrf_score in fused[:safe_k]:
            ch = self.chunks[idx]
            hits.append(
                {
                    **ch.to_dict(),
                    "dense_rank": dense_ranks.get(idx),
                    "sparse_rank": sparse_ranks.get(idx),
                    "dense_cosine": round(dense_sims.get(idx, 0.0), 4),
                    "bm25_score": round(sparse_vals.get(idx, 0.0), 4),
                    "rrf_score": rrf_score,
                }
            )

        out: Dict[str, Any] = {
            "query": clean_q,
            "zemt1_redactions_applied": redactions > 0,
            "category_filter": category,
            "top_k": safe_k,
            "hit_count": len(hits),
            "hits": hits,
            "spotlighted_vault_context": pack_vault_context(hits),
        }
        if include_sql:
            out["pgvector_sql_plan"] = build_parameterized_rrf_sql(
                clean_q, category=category, top_k=safe_k
            )
        return out
