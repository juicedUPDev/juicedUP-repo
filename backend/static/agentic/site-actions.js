// Grounded site actions for the ejesse.com agentic prototype.
// Catalog: 446 entries (395 prompts + 51 governed SKILL.md packages);
// prompt_count/total_prompts below are legacy field names for entry count.
// pricing $250 / $2,500 / $5,000 / $12,500 on https://ejesse.com/
(function () {
  "use strict";
  var SHARDS = [
    { name: "Coding", count: 118, terms: ["code", "bug", "debug", "api", "function", "deploy", "python", "javascript", "refactor", "test"] },
    { name: "Meta", count: 102, terms: ["prompt", "agent", "system", "orchestrate", "workflow", "eval", "router", "framework"] },
    { name: "Creative", count: 70, terms: ["story", "video", "thumbnail", "design", "brand", "song", "image", "creative"] },
    { name: "Productivity", count: 32, terms: ["plan", "schedule", "task", "organize", "notes", "meeting", "calendar"] },
    { name: "Business", count: 23, terms: ["pricing", "sales", "market", "launch", "customer", "revenue", "go-to-market", "business"] },
    { name: "Research", count: 13, terms: ["research", "compare", "analyze data", "study", "sources"] },
    { name: "Analysis", count: 11, terms: ["analyze", "audit", "review", "metrics", "evaluate"] },
    { name: "Writing", count: 9, terms: ["write", "email", "draft", "copy", "headline", "blog"] },
    { name: "Learning", count: 8, terms: ["learn", "teach", "explain", "tutorial", "study plan"] }
  ];
  var NEGATORS = ["do not", "don't", "never", "without", "no ", "not "];

  function routePrompt(args) {
    var request = String((args && args.request) || "");
    var lower = " " + request.toLowerCase() + " ";
    var negated = [];
    NEGATORS.forEach(function (n) {
      var i = lower.indexOf(n);
      if (i >= 0) negated.push(lower.slice(i, i + 28).trim());
    });
    var scored = SHARDS.map(function (s) {
      var hits = s.terms.filter(function (t) { return lower.indexOf(t) >= 0; });
      return { shard: s.name, shard_size: s.count, matched_terms: hits, score: hits.length };
    }).filter(function (s) { return s.score > 0; })
      .sort(function (a, b) { return b.score - a.score; });
    if (!scored.length) {
      return { ok: true, abstain: true, reason: "Generic-only request: no shard terms matched. Ask one clarifying question instead of guessing.", negated_clauses: negated, total_prompts: 446, total_entries: 446, prompt_entries: 395, skill_entries: 51 };
    }
    var top = scored[0];
    return {
      ok: true, abstain: false, shard: top.shard, shard_size: top.shard_size,
      matched_terms: top.matched_terms, negated_clauses: negated,
      runners_up: scored.slice(1, 3).map(function (s) { return s.shard; }),
      total_prompts: 446, total_entries: 446, prompt_entries: 395, skill_entries: 51, verified_canon: 91,
      search_url: "https://prompts.ejesse.com",
      note: "Shard routing only; no prompt ID or prompt text is claimed."
    };
  }

  function getSiteState() {
    var base = {
      ok: true, site: "https://ejesse.com", prompt_count: 446, entry_count: 446, prompt_entries: 395, skill_entries: 51, verified_canon: 91,
      cards: 138, contact: "jesse@ejesse.com",
      links: { cards: "https://ejesse.com/cards", prompts: "https://prompts.ejesse.com", hustle: "https://hustle.ejesse.com", docs: "https://ejesse.com/docs" }
    };
    // Live health is best-effort: CORS on ejesse.com is not yet enabled for this.
    return fetch("https://ejesse.com/health").then(function (r) { return r.json(); })
      .then(function (h) { base.health = h; base.health_source = "live fetch"; return base; })
      .catch(function () { base.health = "unverified from this origin (CORS)"; base.health_source = "fallback facts verified 2026-12-21"; return base; });
  }

  var ACTIONS = {
    get_site_state: {
      effect: "read",
      description: "Live ejesse.com state: health (best-effort), 446-entry catalog (395 prompts + 51 skills), 91 verified canon, 138 cards, contact and links.",
      parameters: { type: "object", properties: {}, additionalProperties: false },
      handler: getSiteState
    },
    route_prompt: {
      effect: "read",
      description: "Route a request to one of 9 prompt shards with negation handling and abstention. Returns shard and matched terms, never invented prompt text.",
      parameters: { type: "object", properties: { request: { type: "string" } }, required: ["request"], additionalProperties: false },
      handler: function (args) { return Promise.resolve(routePrompt(args)); }
    },
    get_cards: {
      effect: "read",
      description: "HustleHack card system structure: 138 total, 100 Base, 25 Rare, 13 Secret; named 1-30 and 126-138, placeholders 31-125.",
      parameters: { type: "object", properties: {}, additionalProperties: false },
      handler: function () {
        return Promise.resolve({ ok: true, total: 138, base: 100, rare: 25, secret: 13, named_ranges: ["1-30", "126-138"], placeholder_range: "31-125 (do not invent techniques)", database_url: "https://ejesse.com/cards", navigator_url: "https://hustle.ejesse.com" });
      }
    },
    get_pricing: {
      effect: "read",
      description: "Consulting tiers published on ejesse.com. Response time is not published.",
      parameters: { type: "object", properties: {}, additionalProperties: false },
      handler: function () {
        return Promise.resolve({ ok: true, tiers: [
          { name: "Consult", price: "$250/hr" },
          { name: "Audit / Architecture Sprint", price: "$2,500 fixed, 2 weeks" },
          { name: "Build Sprint", price: "from $5,000" },
          { name: "Retainer", price: "$12,500/mo" }
        ], contact: "jesse@ejesse.com", response_time: "not published" });
      }
    },
    draft_consultation: {
      effect: "irreversible",
      description: "Prepare a consultation-request draft (mailto) for the visitor to review and send personally. Sends nothing itself. Browser confirmation required first.",
      parameters: { type: "object", properties: { tier: { type: "string" }, goal: { type: "string" }, name: { type: "string" } }, required: ["tier", "goal"], additionalProperties: false },
      handler: function (args) {
        var subject = "Consultation request: " + String(args.tier || "General");
        var body = "Hi Jesse,\n\nTier: " + String(args.tier || "") + "\nGoal: " + String(args.goal || "") + "\nName: " + String(args.name || "") + "\n\n(Drafted by JuiceBot2 on ejesse.com; sent by me personally.)";
        return Promise.resolve({ ok: true, draft_only: true, sent: false, to: "jesse@ejesse.com", subject: subject, body: body,
          mailto: "mailto:jesse@ejesse.com?subject=" + encodeURIComponent(subject) + "&body=" + encodeURIComponent(body) });
      }
    }
  };

  window.EjesseActions = ACTIONS;
})();
