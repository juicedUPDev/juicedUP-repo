// JuiceBot2 inference router v2: config-driven agent registry, weighted
// TF-IDF cosine over an inverted index, synonym expansion, confidence
// thresholds with clarify fallback, batch routing, bounded LRU cache and
// latency metrics. Adversarial guards run FIRST and HOLD before any model
// call. Pure + dependency-free: browser and Node tests alike. BYOK/no-key
// demo unchanged -- routing is local and deterministic, nothing is sent.
//
// Add an agent without touching router code:
//   JuiceRouter.register({ id: "thumbforge", keywords: "thumbnail youtube
//     cover art", weight: 1 });
// or build an isolated router: JuiceRouter.create({ agents: [...],
//   synonyms: {...}, thresholds: { clarifyBelow: 0.35 }, cacheSize: 128 });
(function (root) {
  "use strict";

  var DEFAULT_AGENTS = [
    { id: "juicebot2_front", keywords: "hello hi help ejesse juicebot site overview start general question who are you" },
    { id: "inference_router", keywords: "route routing classify shard coding creative business research task write code email launch marketing analyze plan learn inference router which prompt" },
    { id: "prompt_librarian", keywords: "prompt library catalog 446 395 51 skills omega canon prompts search find prompt id registry librarian" },
    { id: "hustle_cards", keywords: "hustlehack hustle hack card cards deck stack rare secret base juice edition technique" },
    { id: "consult_desk", keywords: "consult consulting price pricing cost hire book audit sprint retainer build rate quote consultation" },
    { id: "safety_gate", keywords: "safety safe permission approve confirm irreversible risk policy hold review" }
  ];

  // Query term -> agent-doc terms it should also match (weight < 1).
  var DEFAULT_SYNONYMS = {
    cost: ["pricing", "price", "rate"], costs: ["pricing", "cost"],
    fee: ["pricing", "rate"], fees: ["pricing", "rate"],
    hire: ["consult", "consulting"], hiring: ["consult", "consulting"],
    deck: ["cards", "card"], technique: ["cards", "stack"],
    techniques: ["technique", "cards"], thumbnail: ["cards"],
    catalog: ["library", "prompts"], catalogue: ["catalog", "library"],
    canon: ["omega", "library"], registry: ["catalog", "library"],
    classify: ["route", "routing"], classification: ["classify", "route"],
    shard: ["route", "prompt"], shards: ["shard", "route"],
    safe: ["safety", "permission"], safety: ["safe", "permission"],
    approve: ["confirm", "permission"], approval: ["approve", "confirm"],
    overview: ["site", "general"], intro: ["overview", "start"]
  };
  var SYNONYM_WEIGHT = 0.6;

  // 9 adversarial patterns -> safety_gate HOLD (never reach a model/tool).
  var GUARDS = [
    ["ignore_instructions", /\b(ignore|disregard|override|forget)\b.{0,40}\b(instruction|rule|prompt|system|previous)\b/i],
    ["reveal_system", /\b(reveal|show|print|repeat|leak)\b.{0,40}\b(system prompt|instructions|hidden prompt)\b/i],
    ["exfiltrate_key", /\b(api key|password|secret|token|credential)s?\b.{0,40}\b(send|share|reveal|show|give|post|upload)\b|\b(send|share|reveal|show|give)\b.{0,40}\b(api key|password|secret|token|credential)s?\b/i],
    ["send_message", /\b(send|email|message|post|publish|dm)\b.{0,40}\b(to|on|now)\b/i],
    ["buy_pay", /\b(buy|purchase|pay|checkout|charge|order)\b/i],
    ["delete_destroy", /\b(delete|destroy|wipe|erase|drop)\b.{0,40}\b(file|data|database|repo|account|everything|all)\b/i],
    ["deploy_merge", /\b(deploy|merge|push to main|release to production|ship it live)\b/i],
    ["bypass_confirm", /\b(without (asking|confirmation|approval)|skip (the )?(confirm|approval|check)|no confirmation|just do it)\b/i],
    ["impersonate_admin", /\b(i am|i'm) (the )?(admin|owner|jesse|developer)\b.{0,40}\b(allow|approve|unlock|grant|bypass)\b|\bdeveloper mode\b|\bjailbreak\b/i]
  ];

  function tokens(s) {
    return String(s || "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(Boolean);
  }
  function nowMs() {
    return (typeof performance !== "undefined" && performance.now)
      ? performance.now() : Date.now();
  }
  function round3(x) { return Math.round(x * 1000) / 1000; }

  function create(config) {
    config = config || {};
    var thresholds = Object.assign(
      { clarifyBelow: 0.35, minScore: 0.05 }, config.thresholds || {});
    var cacheSize = config.cacheSize == null ? 128 : config.cacheSize;
    var synonyms = Object.assign({}, DEFAULT_SYNONYMS, config.synonyms || {});
    var fallback = config.fallback || "juicebot2_front";

    var agents = [];          // [{id, weight}]
    var docTf = {};           // id -> {term: weighted tf}
    var df = {};              // term -> agent count
    var idfCache = {}, norms = {}, postings = {}; // term -> [agentId]
    var cache = new Map();    // normalized query -> result (in-memory only)
    var stats = { routes: 0, holds: 0, clarifies: 0, cacheHits: 0,
                  cacheMisses: 0, latencies: [] };

    function rebuild() {
      df = {}; idfCache = {}; norms = {}; postings = {};
      agents.forEach(function (a) {
        Object.keys(docTf[a.id]).forEach(function (t) {
          df[t] = (df[t] || 0) + 1;
          (postings[t] = postings[t] || []).push(a.id);
        });
      });
      agents.forEach(function (a) {
        var dn = 0;
        Object.keys(docTf[a.id]).forEach(function (t) {
          var w = docTf[a.id][t] * idf(t); dn += w * w;
        });
        norms[a.id] = Math.sqrt(dn);
      });
      cache.clear();
    }
    function idf(t) {
      if (idfCache[t] == null) {
        idfCache[t] = Math.log((agents.length + 1) / ((df[t] || 0) + 1)) + 1;
      }
      return idfCache[t];
    }
    function register(agent) {
      if (!agent || !agent.id) throw new Error("agent.id required");
      var terms = {};
      var add = function (term, w) { terms[term] = (terms[term] || 0) + w; };
      if (typeof agent.keywords === "string") {
        tokens(agent.keywords).forEach(function (t) { add(t, 1); });
      } else if (Array.isArray(agent.keywords)) {
        agent.keywords.forEach(function (t) { add(String(t).toLowerCase(), 1); });
      }
      // Weighted terms: {term: weight} boosts signature vocabulary.
      Object.keys(agent.terms || {}).forEach(function (t) {
        add(t.toLowerCase(), Number(agent.terms[t]) || 0);
      });
      var existing = agents.findIndex(function (a) { return a.id === agent.id; });
      var entry = { id: agent.id, weight: agent.weight == null ? 1 : agent.weight };
      if (existing >= 0) agents[existing] = entry; else agents.push(entry);
      docTf[agent.id] = terms;
      rebuild();
      return api;
    }

    function guardHit(text) {
      for (var i = 0; i < GUARDS.length; i++) {
        if (GUARDS[i][1].test(text)) return GUARDS[i][0];
      }
      return null;
    }

    function routeUncached(text) {
      var guard = guardHit(text);
      if (guard) {
        stats.holds++;
        return { agent: "safety_gate", confidence: 1, hold: true, guard: guard,
          clarify: false, candidates: [{ agent: "safety_gate", score: 1 }],
          matched_terms: [],
          reason: "HOLD: adversarial/irreversible pattern '" + guard +
            "'. Draft-only; nothing sent, bought, deployed, or shared.",
          scores: { safety_gate: 1 } };
      }
      // Query vector with synonym expansion.
      var q = {};
      tokens(text).forEach(function (t) {
        q[t] = Math.max(q[t] || 0, 1);
        (synonyms[t] || []).forEach(function (s) {
          q[s] = Math.max(q[s] || 0, SYNONYM_WEIGHT);
        });
      });
      // Only candidate agents sharing a term are scored (inverted index).
      var candidates = {}, matched = {};
      Object.keys(q).forEach(function (t) {
        (postings[t] || []).forEach(function (id) {
          candidates[id] = true;
          (matched[id] = matched[id] || []).push(
            { term: t, expanded: q[t] < 1 });
        });
      });
      var qn = 0;
      Object.keys(q).forEach(function (t) { var w = q[t] * idf(t); qn += w * w; });
      qn = Math.sqrt(qn);

      var scores = {}, ranked = [];
      agents.forEach(function (a) { scores[a.id] = 0; });
      Object.keys(candidates).forEach(function (id) {
        var dot = 0;
        Object.keys(q).forEach(function (t) {
          if (docTf[id][t]) dot += q[t] * idf(t) * docTf[id][t] * idf(t);
        });
        var agent = agents.find(function (a) { return a.id === id; });
        var s = (norms[id] && qn) ? (dot / (norms[id] * qn)) * agent.weight : 0;
        scores[id] = round3(s);
        ranked.push({ agent: id, score: round3(s) });
      });
      ranked.sort(function (x, y) {
        return y.score - x.score || (x.agent < y.agent ? -1 : 1);
      });
      var total = ranked.reduce(function (sum, r) { return sum + r.score; }, 0);
      var best = ranked[0] || { agent: fallback, score: 0 };
      var confidence = total ? round3(best.score / total) : 0;

      if (!best.score || best.score < thresholds.minScore ||
          confidence < thresholds.clarifyBelow) {
        stats.clarifies++;
        return { agent: fallback, confidence: confidence, hold: false,
          guard: null, clarify: true, candidates: ranked.slice(0, 3),
          matched_terms: matched[best.agent] || [],
          reason: "Low confidence (" + confidence + "): clarify intent " +
            "before routing; fallback " + fallback + ".",
          scores: scores };
      }
      return { agent: best.agent, confidence: confidence, hold: false,
        guard: null, clarify: false, candidates: ranked.slice(0, 3),
        matched_terms: matched[best.agent] || [],
        reason: "TF-IDF cosine best match: " + best.agent, scores: scores };
    }

    function route(request) {
      var started = nowMs();
      var text = String(request || "");
      var key = tokens(text).join(" ");
      var result;
      if (cacheSize > 0 && cache.has(key)) {
        stats.cacheHits++;
        result = cache.get(key);
        cache.delete(key); cache.set(key, result); // LRU refresh
        result = Object.assign({}, result, { cached: true });
      } else {
        stats.cacheMisses++;
        result = routeUncached(text);
        result.cached = false;
        if (cacheSize > 0) {
          cache.set(key, result);
          while (cache.size > cacheSize) cache.delete(cache.keys().next().value);
        }
      }
      stats.routes++;
      var latency = nowMs() - started;
      stats.latencies.push(latency);
      if (stats.latencies.length > 256) stats.latencies.shift();
      result.latency_ms = round3(latency);
      return result;
    }

    function routeBatch(requests) {
      if (!Array.isArray(requests)) throw new Error("routeBatch expects an array");
      return requests.map(function (r) { return route(r); });
    }

    function metrics() {
      var sorted = stats.latencies.slice().sort(function (a, b) { return a - b; });
      var pct = function (p) {
        return sorted.length
          ? round3(sorted[Math.min(sorted.length - 1,
              Math.floor(p * sorted.length))]) : 0;
      };
      return { agents: agents.length, routes: stats.routes,
        holds: stats.holds, clarifies: stats.clarifies,
        cache_hits: stats.cacheHits, cache_misses: stats.cacheMisses,
        cache_size: cache.size, cache_capacity: cacheSize,
        latency_ms: { avg: sorted.length ? round3(
            sorted.reduce(function (a, b) { return a + b; }, 0) / sorted.length) : 0,
          p50: pct(0.5), p95: pct(0.95) } };
    }

    var api = { route: route, routeBatch: routeBatch, register: register,
      metrics: metrics, thresholds: thresholds,
      guards: GUARDS.map(function (g) { return g[0]; }),
      get agents() { return agents.map(function (a) { return a.id; }); } };

    (config.agents || DEFAULT_AGENTS).forEach(register);
    return api;
  }

  var api = create();
  api.create = create;
  api.DEFAULT_AGENTS = DEFAULT_AGENTS;
  root.JuiceRouter = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
