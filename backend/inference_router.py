"""Field-weighted TF-IDF intent router over the 386-prompt catalog.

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
from collections import Counter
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
    "pricing": ["price", "go", "market"],
    "dropped": ["action", "items", "decisions"],
}

# Dec 20 adversarial fix (Space eval 5/9 -> 9/9): clause-scoped negation
# and generic-only abstention, ported to the backend router.
NEGATION_CUES = frozenset({"not", "no", "never", "skip", "without", "dont"})
# Terms too generic to route on alone ("plan my wedding" must abstain).
GENERIC_TERMS = frozenset(
    "plan planning strategy help make create write writing idea ideas "
    "improve better good new".split()
)
_CLAUSE_BREAK_RE = re.compile(r"[,;:\u2014\u2013-]|\bbut\b")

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
    def _split_negation(query: str) -> Any:
        """Return (positive_terms, negated_terms), clause-scoped.

        A cue ("not", "skip", ...) negates up to 2 following content
        terms in its clause: "not a code review - critique the
        argument" negates code/review only.
        """
        positive: List[str] = []
        negated: List[str] = []
        for clause in _CLAUSE_BREAK_RE.split(query.lower()):
            remaining = 0
            for term in _TOKEN_RE.findall(clause):
                if term in NEGATION_CUES:
                    remaining = 2
                    continue
                if term in STOPWORDS:
                    continue
                if remaining:
                    negated.append(term)
                    remaining -= 1
                else:
                    positive.append(term)
        # A term stated positively elsewhere wins over negation.
        negated = [t for t in negated if t not in positive]
        return positive, negated

    @classmethod
    def _query_terms(cls, query: str) -> Dict[str, float]:
        positive, negated = cls._split_negation(query)
        blocked = set(negated)
        for term in negated:
            blocked.update(SYNONYMS.get(term, []))
        query_terms: Dict[str, float] = {}
        for term in positive:
            query_terms[term] = max(query_terms.get(term, 0.0), 1.0)
            for synonym in SYNONYMS.get(term, []):
                if synonym not in STOPWORDS and synonym not in blocked:
                    query_terms[synonym] = max(
                        query_terms.get(synonym, 0.0), SYNONYM_WEIGHT
                    )
        for term in negated:
            query_terms.pop(term, None)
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

    def route_with_meta(
        self,
        query: str,
        weights: Optional[Dict[str, float]] = None,
        limit: int = 5,
    ) -> Dict[str, Any]:
        """Route plus explanation meta (negated terms / abstention)."""
        positive, negated = self._split_negation(query)
        # Abstain when nothing specific matches the catalog: only
        # generic terms ("plan") or unknown terms ("wedding").
        specific = [t for t in positive if t in self.idf and t not in GENERIC_TERMS]
        if not specific:
            return {
                "results": [],
                "negated_terms": negated,
                "abstained": True,
                "abstain_reason": "no specific catalog term matched",
            }
        merged = self._merged_weights(weights)
        query_terms = self._query_terms(query)
        scored = []
        for prompt, field_counts in zip(self.prompts, self.fields):
            score, matched = self._score_prompt(field_counts, query_terms, merged)
            if score > 0:
                scored.append((score, prompt, matched))
        scored.sort(key=lambda item: (-item[0], item[1].get("id", "")))
        top = scored[0][0] if scored else 0.0
        return {
            "results": [
                self._result(score, top, prompt, matched)
                for score, prompt, matched in scored[:limit]
            ],
            "negated_terms": negated,
            "abstained": not scored,
            "abstain_reason": None if scored else "no prompt scored above zero",
        }

    def route(
        self,
        query: str,
        weights: Optional[Dict[str, float]] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        return self.route_with_meta(query, weights=weights, limit=limit)["results"]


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
