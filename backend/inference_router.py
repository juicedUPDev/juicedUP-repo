"""Field-weighted TF-IDF intent router over the 446-entry catalog
(395 prompts + 51 governed SKILL.md packages; not 446 prompts).

Ported from the ejesse.com Inference Model Space (Dec 15, 2026): synonym
expansion, tunable title/description/ID weights, ranked results with
confidence and matched-term explanations. Pure stdlib, deterministic,
no network and no storage. The index is built from the same manifest
``/api/prompts/`` serves and rebuilt when that file's mtime changes.
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
from collections import Counter, OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA_DIR = Path(__file__).resolve().parent / "data"
MANIFEST_PATH = DATA_DIR / "prompt_library_master_manifest.json"

_TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = frozenset(
    "a an and are as at be by for from how i in into is it me my of on or "
    "please that the this to use using want with you your".split()
)

# Query term -> catalog terms it should also match (expansion weight < 1).
SYNONYMS: Dict[str, List[str]] = {
    "bug": ["debug", "debugging", "root", "cause"],
    "fix": ["debug", "debugging", "repair"],
    "test": ["tests", "unit", "testing"],
    "tests": ["test", "unit", "testing"],
    "review": ["audit", "critique"],
    "plan": ["planning", "strategy", "roadmap"],
    "launch": ["go", "market", "gtm"],
    "sell": ["sales", "marketing", "funnel"],
    "write": ["writing", "draft", "copy"],
    "story": ["narrative", "fiction"],
    "name": ["naming", "brand", "tagline"],
    "meeting": ["notes", "action", "items"],
    "decide": ["decision", "matrix", "options"],
    "choose": ["decision", "matrix", "compare"],
    "data": ["dataset", "analysis", "statistics"],
    "explain": ["explanation", "understand"],
    "clean": ["refactor", "readability"],
    "idea": ["ideas", "brainstorm"],
    "ideas": ["idea", "brainstorm"],
    "strengths": ["swot", "weaknesses", "opportunities", "threats"],
    "competitor": ["competitive", "competitors"],
    "competitors": ["competitive", "competitor"],
}

DEFAULT_WEIGHTS = {"title": 3.0, "description": 1.0, "id": 2.0}
SYNONYM_WEIGHT = 0.6


def tokenize(text: str) -> List[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]


class RouterIndex:
    """TF-IDF index over title / description(+tags, category) / id fields."""

    def __init__(self, prompts: List[Dict[str, Any]]) -> None:
        self.prompts = prompts
        self.fields: List[Dict[str, Counter]] = []
        doc_freq: Counter = Counter()
        for prompt in prompts:
            field_counts = {
                "title": Counter(tokenize(prompt.get("title", ""))),
                "description": Counter(
                    tokenize(
                        " ".join(
                            [
                                prompt.get("description", ""),
                                prompt.get("category", ""),
                                prompt.get("subcategory", ""),
                                " ".join(prompt.get("tags", [])),
                            ]
                        )
                    )
                ),
                "id": Counter(tokenize(prompt.get("id", "").replace(".", " "))),
            }
            self.fields.append(field_counts)
            seen = set()
            for counts in field_counts.values():
                seen.update(counts)
            doc_freq.update(seen)
        # Inverted index: term -> prompt positions, so a query scores only
        # candidate prompts sharing a term instead of scanning the catalog.
        self.postings: Dict[str, List[int]] = {}
        for pos, field_counts in enumerate(self.fields):
            seen_terms = set()
            for counts in field_counts.values():
                seen_terms.update(counts)
            for term in seen_terms:
                self.postings.setdefault(term, []).append(pos)
        self._cache: "OrderedDict[Any, List[Dict[str, Any]]]" = OrderedDict()
        self.cache_capacity = 256
        self._stats = {
            "routes": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "clarifies": 0,
            "latencies_ms": [],
        }
        total = max(len(prompts), 1)
        self.idf = {
            term: math.log((total + 1) / (df + 1)) + 1.0
            for term, df in doc_freq.items()
        }

    @staticmethod
    def _merged_weights(
        weights: Optional[Dict[str, float]],
    ) -> Dict[str, float]:
        merged = dict(DEFAULT_WEIGHTS)
        if weights:
            for key in merged:
                if weights.get(key) is not None:
                    merged[key] = float(weights[key])
        return merged

    @staticmethod
    def _query_terms(query: str) -> Dict[str, float]:
        query_terms: Dict[str, float] = {}
        for term in tokenize(query):
            query_terms[term] = max(query_terms.get(term, 0.0), 1.0)
            for synonym in SYNONYMS.get(term, []):
                if synonym not in STOPWORDS:
                    query_terms[synonym] = max(
                        query_terms.get(synonym, 0.0), SYNONYM_WEIGHT
                    )
        return query_terms

    def _term_score(
        self,
        term: str,
        field_counts: Dict[str, Counter],
        weights: Dict[str, float],
    ) -> Any:
        idf = self.idf.get(term)
        if idf is None:
            return 0.0, []
        term_score = 0.0
        hit_fields = []
        for field, counts in field_counts.items():
            count = counts.get(term, 0)
            if count:
                term_score += weights[field] * (1.0 + math.log(count)) * idf
                hit_fields.append(field)
        return term_score, hit_fields

    def _score_prompt(
        self,
        field_counts: Dict[str, Counter],
        query_terms: Dict[str, float],
        weights: Dict[str, float],
    ) -> Any:
        score = 0.0
        matched: List[Dict[str, Any]] = []
        for term, query_weight in query_terms.items():
            term_score, hit_fields = self._term_score(term, field_counts, weights)
            if term_score:
                score += query_weight * term_score
                matched.append(
                    {
                        "term": term,
                        "fields": hit_fields,
                        "expanded": query_weight < 1.0,
                    }
                )
        return score, matched

    @staticmethod
    def _result(
        score: float,
        top: float,
        prompt: Dict[str, Any],
        matched: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        return {
            "id": prompt["id"],
            "title": prompt.get("title", prompt["id"]),
            "category": prompt.get("category", "Uncategorized"),
            "description": prompt.get("description", ""),
            "score": round(score, 4),
            "confidence": round(score / top, 4) if top else 0.0,
            "matched_terms": matched,
            "variable_count": len(prompt.get("variables", [])),
            "variables": [v.get("name") for v in prompt.get("variables", [])],
        }

    def route(
        self,
        query: str,
        weights: Optional[Dict[str, float]] = None,
        limit: int = 5,
        min_score: float = 0.0,
    ) -> List[Dict[str, Any]]:
        """Rank prompts; only inverted-index candidates are scored.

        ``min_score`` is an absolute TF-IDF floor: below it the result is
        empty, which callers surface as a clarify fallback rather than a
        low-confidence guess. Results are LRU-cached in memory only
        (bounded, never persisted or logged).
        """
        started = time.perf_counter()
        merged = self._merged_weights(weights)
        cache_key = (
            query.strip().lower(),
            tuple(sorted(merged.items())),
            limit,
            min_score,
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            self._cache.move_to_end(cache_key)
            self._stats["cache_hits"] += 1
            self._record_latency(started)
            return [dict(r) for r in cached]
        self._stats["cache_misses"] += 1

        query_terms = self._query_terms(query)
        if not query_terms:
            self._record_latency(started)
            return []
        candidate_positions = set()
        for term in query_terms:
            candidate_positions.update(self.postings.get(term, []))

        scored = []
        for pos in candidate_positions:
            prompt, field_counts = self.prompts[pos], self.fields[pos]
            score, matched = self._score_prompt(field_counts, query_terms, merged)
            if score > 0 and score >= min_score:
                scored.append((score, prompt, matched))

        scored.sort(key=lambda item: (-item[0], item[1].get("id", "")))
        top = scored[0][0] if scored else 0.0
        if not scored:
            self._stats["clarifies"] += 1
        results = [
            self._result(score, top, prompt, matched)
            for score, prompt, matched in scored[:limit]
        ]
        if self.cache_capacity > 0:
            self._cache[cache_key] = [dict(r) for r in results]
            while len(self._cache) > self.cache_capacity:
                self._cache.popitem(last=False)
        self._record_latency(started)
        return results

    def _record_latency(self, started: float) -> None:
        self._stats["routes"] += 1
        latencies = self._stats["latencies_ms"]
        latencies.append((time.perf_counter() - started) * 1000)
        del latencies[:-256]

    def route_batch(
        self,
        queries: List[str],
        weights: Optional[Dict[str, float]] = None,
        limit: int = 5,
        min_score: float = 0.0,
    ) -> List[List[Dict[str, Any]]]:
        """Route many queries against the shared index/cache."""
        return [
            self.route(q, weights=weights, limit=limit, min_score=min_score)
            for q in queries
        ]

    def metrics(self) -> Dict[str, Any]:
        """In-memory counters only; queries are never stored in metrics."""
        latencies = sorted(self._stats["latencies_ms"])

        def pct(p: float) -> float:
            if not latencies:
                return 0.0
            return round(latencies[min(len(latencies) - 1, int(p * len(latencies)))], 3)

        return {
            "catalog_prompts": len(self.prompts),
            "indexed_terms": len(self.postings),
            "routes": self._stats["routes"],
            "clarifies": self._stats["clarifies"],
            "cache_hits": self._stats["cache_hits"],
            "cache_misses": self._stats["cache_misses"],
            "cache_size": len(self._cache),
            "cache_capacity": self.cache_capacity,
            "latency_ms": {
                "avg": round(sum(latencies) / len(latencies), 3) if latencies else 0.0,
                "p50": pct(0.5),
                "p95": pct(0.95),
            },
        }


_lock = threading.Lock()
_cached: Dict[str, Any] = {"mtime_ns": None, "index": None}


def get_index() -> RouterIndex:
    """Return the catalog index, rebuilding when the manifest changes."""
    try:
        mtime_ns: Optional[int] = MANIFEST_PATH.stat().st_mtime_ns
    except OSError:
        mtime_ns = None
    with _lock:
        if _cached["index"] is None or _cached["mtime_ns"] != mtime_ns:
            prompts: List[Dict[str, Any]] = []
            if MANIFEST_PATH.exists():
                manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
                prompts = manifest.get("prompts", [])
            _cached["index"] = RouterIndex(prompts)
            _cached["mtime_ns"] = mtime_ns
        return _cached["index"]
