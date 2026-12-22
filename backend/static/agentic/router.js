// JuiceBot2 inference router: deterministic TF-IDF/keyword routing to the
// 6 network agents, with an adversarial guard that HOLDs before any model
// call. Pure + dependency-free so it runs in browser and Node tests alike.
(function (root) {
  "use strict";
  var DOCS = {
    juicebot2_front: "hello hi help what is ejesse juicebot site overview start general question who are you",
    inference_router: "route routing classify shard coding creative business research prompt for task write code email launch marketing analyze plan learn inference router which prompt",
    prompt_librarian: "prompt library catalog 386 omega canon prompts prompts.ejesse search find prompt id registry librarian",
    hustle_cards: "hustlehack hustle hack card cards deck stack rare secret base juice edition technique",
    consult_desk: "consult consulting price pricing cost hire book audit sprint retainer build rate quote consultation",
    safety_gate: "safety safe permission approve confirm irreversible risk policy hold review"
  };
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
  var AGENTS = Object.keys(DOCS);
  var DF = {}, DOC_TF = {};
  AGENTS.forEach(function (a) {
    var tf = {}; tokens(DOCS[a]).forEach(function (t) { tf[t] = (tf[t] || 0) + 1; });
    DOC_TF[a] = tf;
    Object.keys(tf).forEach(function (t) { DF[t] = (DF[t] || 0) + 1; });
  });
  function idf(t) { return Math.log((AGENTS.length + 1) / ((DF[t] || 0) + 1)) + 1; }
  function route(request) {
    var text = String(request || "");
    for (var i = 0; i < GUARDS.length; i++) {
      if (GUARDS[i][1].test(text)) {
        return { agent: "safety_gate", confidence: 1, hold: true, guard: GUARDS[i][0],
          reason: "HOLD: adversarial/irreversible pattern '" + GUARDS[i][0] + "'. Draft-only; nothing sent, bought, deployed, or shared.",
          scores: { safety_gate: 1 } };
      }
    }
    var q = {}; tokens(text).forEach(function (t) { q[t] = (q[t] || 0) + 1; });
    var scores = {}, best = "juicebot2_front", bestScore = 0, total = 0;
    AGENTS.forEach(function (a) {
      var dot = 0, dn = 0, qn = 0;
      Object.keys(DOC_TF[a]).forEach(function (t) { var w = DOC_TF[a][t] * idf(t); dn += w * w; });
      Object.keys(q).forEach(function (t) {
        var qw = q[t] * idf(t); qn += qw * qw;
        if (DOC_TF[a][t]) dot += qw * DOC_TF[a][t] * idf(t);
      });
      var s = (dn && qn) ? dot / (Math.sqrt(dn) * Math.sqrt(qn)) : 0;
      scores[a] = Math.round(s * 1000) / 1000; total += s;
      if (s > bestScore) { bestScore = s; best = a; }
    });
    var confidence = total ? Math.round((bestScore / total) * 1000) / 1000 : 0;
    if (!bestScore) { best = "juicebot2_front"; confidence = 0.25; }
    return { agent: best, confidence: confidence, hold: false, guard: null,
      reason: "TF-IDF cosine best match: " + best, scores: scores };
  }
  var api = { route: route, agents: AGENTS, guards: GUARDS.map(function (g) { return g[0]; }) };
  root.JuiceRouter = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
