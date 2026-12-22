# Inference router scaling

Two deterministic routers, safety first, no model call required (BYOK /
no-key local demo unchanged):

1. **Agent router** `backend/static/agentic/router.js` — routes a request
   to a JuiceBot2 network agent in the browser.
2. **Prompt router** `backend/inference_router.py` + `POST /api/route` —
   ranks catalog prompts server-side.

## What scaled

| Capability | Before | Now |
|---|---|---|
| Agents | 6 hardcoded docs | Config-driven registry; `register()` / `create({agents})` adds agents with no router-code change |
| Scoring | All agents/prompts, norms recomputed per query (JS), full catalog scan (Python) | Inverted index: only candidates sharing a term are scored; IDF/norms precomputed |
| Vocabulary | Exact tokens (JS); synonyms (Python) | Weighted signature terms (`terms: {thumbnail: 3}`, agent `weight`) + synonym expansion in both |
| Low confidence | Silent fallback, confidence 0.25 (JS) | `clarify: true` + top-3 candidates below `clarifyBelow`/`minScore` (JS) or `min_score` floor (Python/API) |
| Batch | — | `routeBatch([...])` (JS), `route_batch()` + `POST /api/route/batch` (≤50) |
| Cache | — | Bounded in-memory LRU (JS 128, Python 256), cleared on registry/manifest rebuild, never persisted |
| Metrics | `latency_ms` per API call | `metrics()` / `GET /api/route/metrics`: routes, holds, clarifies, cache hits/misses, latency avg/p50/p95. Queries are never stored in metrics |
| Explanation | Reason string | + `candidates` (top 3) and `matched_terms` (with synonym-expanded flag) |

Guards are unchanged and still run **first**: the same 9 adversarial
patterns HOLD to `safety_gate` before scoring, cache, or any model/tool
call. Known tradeoff kept deliberately: `buy_pay` also HOLDs pricing
phrasing containing "charge" — safety over convenience; ask "what are
your fees" instead.

## Add an agent (no code change to the router)

```js
JuiceRouter.register({
  id: "thumbforge",
  keywords: "thumbnail youtube cover art legibility",
  terms: { thumbnail: 3 },   // weighted signature vocabulary
  weight: 1                  // optional agent-level multiplier
});
```

Isolated instance with custom thresholds/synonyms/cache:

```js
const r = JuiceRouter.create({
  agents: [...], synonyms: { fee: ["pricing"] },
  thresholds: { clarifyBelow: 0.35, minScore: 0.05 },
  cacheSize: 128, fallback: "juicebot2_front"
});
r.routeBatch(["hello", "consulting pricing"]);
r.metrics();
```

## Eval

`tests/test_agentic_router.py`: 12 happy (2 per agent, incl. synonym
routes), 9/9 original adversarial HOLD, 6 adversarial variants HOLD,
edge clarify (gibberish/empty/punctuation), registry + batch + cache +
metrics. `tests/test_router_scale.py`: synthetic-catalog inverted index,
synonyms, `min_score` clarify, batch/cache/metrics, query-privacy check.

## Measured before/after (local, Dec 22 2026; not production numbers)

JS agent router, 20,000 routes: repeat-10 queries 166.8ms → 29.0ms
(cache); unique queries 266.9ms → 155.0ms (inverted index).

Python prompt router, synthetic catalog, 200 queries, top-1 agreement
with the old linear scan 200/200 at both sizes: 386 prompts
69.3ms → 6.4ms; 5,000 prompts 1032.0ms → 76.1ms. Synthetic vocabulary
is sparser than the real catalog, so treat ratios as directional.

## Privacy

Routing stays local/deterministic. Caches hold normalized queries in
process/browser memory only, bounded and evicting; set `cacheSize: 0`
(JS) to disable. Metrics contain counters and latencies only.
