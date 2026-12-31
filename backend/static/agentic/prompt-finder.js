// Prompt Finder: no-account visitor tool for JuiceBot2.
// Visitor types a task -> safety guard first (JuiceRouter) -> inference
// router POST /api/route over the prompt catalog -> shareable result card.
// Router integration: TF-IDF ranking (score + matched terms), clarify
// top-3 when the API/local router is unsure or the top two are a close
// call, route latency, and best-effort GET /api/route/metrics.
// Share link encodes task + chosen prompt id in URL params, so opening
// the link reproduces the same result. No key, no account, no storage.
(function (root) {
  "use strict";

  // Second result at >=85% of the top score is a close call: ask the
  // visitor to pick from the top 3 instead of declaring a winner.
  var CLOSE_CALL_RATIO = 0.85;
  // Metrics are decoration: bound the wait so a stalled metrics
  // request can never block rendering catalog results.
  var METRICS_TIMEOUT_MS = 1500;

  function buildShareUrl(base, task, promptId) {
    var url = new URL(base);
    url.searchParams.set("task", String(task || ""));
    if (promptId) url.searchParams.set("prompt", String(promptId));
    url.hash = "prompt-finder";
    return url.toString();
  }

  function parseParams(search) {
    var p = new URLSearchParams(search || "");
    return { task: p.get("task") || "", prompt: p.get("prompt") || "" };
  }

  function pickResult(results, promptId) {
    if (!results || !results.length) return null;
    for (var i = 0; i < results.length; i++) {
      if (results[i].id === promptId) return results[i];
    }
    return results[0];
  }

  function shareText(task, result, catalogCount) {
    if (!result) return "Prompt Finder on JuiceBot2: " + task;
    return (
      "JuiceBot2 Prompt Finder — task: \"" + task + "\"\n" +
      "Best prompt: " + result.title + " (" + result.id + ")\n" +
      result.description + "\n" +
      "Matched from the " + catalogCount + "-prompt ejesse.com library. Stack the Juice!"
    );
  }

  function matchedTerms(result) {
    if (!result || !result.matched_terms) return [];
    return result.matched_terms.map(function (m) {
      return typeof m === "string" ? m : m.term;
    }).filter(Boolean);
  }

  // Clarify when: API says clarify / no results, local JuiceRouter was
  // low-confidence, or #2 scores within CLOSE_CALL_RATIO of #1.
  function clarifyState(outcome) {
    var results = (outcome && outcome.results) || [];
    if (!results.length) return { clarify: true, reason: "no_match" };
    if (outcome.clarify) return { clarify: true, reason: "router_clarify" };
    if (outcome.route && outcome.route.clarify) {
      return { clarify: true, reason: "low_confidence" };
    }
    var second = results[1];
    if (second && typeof second.confidence === "number" &&
        second.confidence >= CLOSE_CALL_RATIO) {
      return { clarify: true, reason: "close_call" };
    }
    return { clarify: false, reason: "" };
  }

  function routerSummary(outcome) {
    var parts = [];
    if (outcome.route && outcome.route.agent) {
      parts.push("agent " + outcome.route.agent + " (" +
        Math.round((outcome.route.confidence || 0) * 100) + "%)");
    }
    if (typeof outcome.latency_ms === "number") {
      parts.push("routed in " + outcome.latency_ms + "ms");
    }
    var m = outcome.metrics;
    if (m && typeof m.indexed_terms === "number") {
      parts.push(m.catalog_prompts + " prompts · " + m.indexed_terms +
        " indexed terms · " + m.routes + " routes · cache " +
        m.cache_hits + "/" + (m.cache_hits + m.cache_misses) + " hits");
      if (m.latency_ms && typeof m.latency_ms.p50 === "number") {
        parts.push("router p50 " + m.latency_ms.p50 + "ms");
      }
    }
    return parts.join(" · ");
  }

  function isSelected(results, promptId) {
    return !!promptId && (results || []).some(function (r) {
      return r.id === promptId;
    });
  }

  function clarifyAskText(outcome, state) {
    var n = ((outcome && outcome.results) || []).length;
    if (n <= 1) {
      return "Low router confidence — only one prompt matched. " +
        "Refine the task to narrow it down:";
    }
    return state.reason === "close_call"
      ? "Close call — the router ranked these top " + n +
        " nearly even. Pick the closest:"
      : "Low router confidence — pick the closest of these top " + n + ":";
  }

  function findPrompts(task, fetchFn, metricsTimeoutMs) {
    var routed = root.JuiceRouter.route(task);
    if (routed.hold) {
      return Promise.resolve({
        hold: true, guard: routed.guard, reason: routed.reason,
        route: routed, clarify: false, results: []
      });
    }
    return fetchFn("/api/route", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ query: task, limit: 3 })
    }).then(function (res) {
      if (!res.ok) throw new Error("Prompt catalog returned " + res.status);
      return res.json();
    }).then(function (data) {
      var outcome = {
        hold: false,
        catalog_prompts: data.catalog_prompts,
        results: data.results || [],
        clarify: !!data.clarify,
        latency_ms: data.latency_ms,
        weights: data.weights || null,
        route: routed,
        metrics: null
      };
      // Metrics are decoration: never fail or stall the finder.
      var metricsWait = fetchFn("/api/route/metrics", { method: "GET" })
        .then(function (res) { return res.ok ? res.json() : null; })
        .then(function (metrics) {
          if (metrics && typeof metrics.indexed_terms === "number") {
            outcome.metrics = metrics;
          }
          return outcome;
        })
        .catch(function () { return outcome; });
      var bound = new Promise(function (resolve) {
        setTimeout(function () { resolve(outcome); },
          typeof metricsTimeoutMs === "number"
            ? metricsTimeoutMs : METRICS_TIMEOUT_MS);
      });
      return Promise.race([metricsWait, bound]);
    });
  }

  var api = {
    buildShareUrl: buildShareUrl,
    parseParams: parseParams,
    pickResult: pickResult,
    shareText: shareText,
    findPrompts: findPrompts,
    matchedTerms: matchedTerms,
    clarifyState: clarifyState,
    clarifyAskText: clarifyAskText,
    isSelected: isSelected,
    routerSummary: routerSummary,
    CLOSE_CALL_RATIO: CLOSE_CALL_RATIO
  };
  root.PromptFinder = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;

  if (typeof document === "undefined") return;

  function el(id) { return document.getElementById(id); }

  function render(task, outcome, wantedPromptId) {
    var card = el("finder-result");
    card.innerHTML = "";
    card.hidden = false;
    if (outcome.hold) {
      var hold = document.createElement("p");
      hold.className = "finder-hold";
      hold.textContent = "HOLD (" + outcome.guard + "): " + outcome.reason;
      card.appendChild(hold);
      return null;
    }
    var state = clarifyState(outcome);
    if (!outcome.results.length) {
      card.textContent = "No prompt matched that task yet. " +
        "Clarify the outcome you want and try again.";
      return null;
    }
    var best = pickResult(outcome.results, wantedPromptId);
    // Unknown ?prompt= id falls back to #1; it is not a selection, so
    // it must not suppress clarification or claim "Best prompt".
    var selected = isSelected(outcome.results, wantedPromptId);
    if (state.clarify && !selected) {
      var ask = document.createElement("p");
      ask.className = "finder-clarify";
      ask.textContent = clarifyAskText(outcome, state);
      card.appendChild(ask);
    }
    var h = document.createElement("h3");
    h.textContent = (state.clarify && !selected ? "Top match: " : "Best prompt: ") + best.title;
    var meta = document.createElement("p");
    meta.className = "note";
    meta.textContent = best.id + " · " + best.category + " · matched from " +
      outcome.catalog_prompts + " prompts · confidence " +
      Math.round((best.confidence || 0) * 100) + "%" +
      (typeof best.score === "number" ? " · score " + best.score : "");
    var desc = document.createElement("p");
    desc.textContent = best.description;
    card.appendChild(h); card.appendChild(meta); card.appendChild(desc);
    var terms = matchedTerms(best);
    if (terms.length) {
      var why = document.createElement("p");
      why.className = "note";
      why.textContent = "Why this matched: " + terms.join(", ");
      card.appendChild(why);
    }
    if (best.variables && best.variables.length) {
      var vars = document.createElement("p");
      vars.className = "note";
      vars.textContent = "Fill in: " + best.variables.join(", ");
      card.appendChild(vars);
    }
    // Top-3 are selectable: picking one re-renders + updates share link.
    var others = outcome.results.filter(function (r) { return r.id !== best.id; });
    if (others.length) {
      var altLabel = document.createElement("p");
      altLabel.className = "note";
      altLabel.textContent = state.clarify ? "Or pick:" : "Also close:";
      card.appendChild(altLabel);
      var altRow = document.createElement("div");
      altRow.className = "row";
      others.forEach(function (r) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = r.title + " (" +
          Math.round((r.confidence || 0) * 100) + "%)";
        btn.onclick = function () { render(task, outcome, r.id); };
        altRow.appendChild(btn);
      });
      card.appendChild(altRow);
    }
    var summary = routerSummary(outcome);
    if (summary) {
      var routerLine = document.createElement("p");
      routerLine.className = "note finder-router";
      routerLine.textContent = "Router: " + summary;
      card.appendChild(routerLine);
    }
    var shareUrl = buildShareUrl(window.location.href, task, best.id);
    var row = document.createElement("div");
    row.className = "row";
    var shareBtn = document.createElement("button");
    shareBtn.type = "button"; shareBtn.textContent = "Share result";
    var copyBtn = document.createElement("button");
    copyBtn.type = "button"; copyBtn.textContent = "Copy link";
    var status = document.createElement("span");
    status.className = "note"; status.setAttribute("aria-live", "polite");
    function copied(msg) { status.textContent = msg; }
    copyBtn.onclick = function () {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(shareUrl).then(
          function () { copied("Link copied."); },
          function () { copied(shareUrl); });
      } else { copied(shareUrl); }
    };
    shareBtn.onclick = function () {
      var text = shareText(task, best, outcome.catalog_prompts);
      if (navigator.share) {
        navigator.share({ title: "JuiceBot2 Prompt Finder", text: text, url: shareUrl })
          .catch(function () { /* visitor cancelled share sheet */ });
      } else if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text + "\n" + shareUrl).then(
          function () { copied("Result copied — paste it anywhere."); },
          function () { copied(shareUrl); });
      } else { copied(shareUrl); }
    };
    row.appendChild(shareBtn); row.appendChild(copyBtn); row.appendChild(status);
    card.appendChild(row);
    try { window.history.replaceState(null, "", shareUrl); } catch (e) {}
    return best;
  }

  function run(task, wantedPromptId) {
    var card = el("finder-result");
    card.hidden = false;
    card.textContent = "Finding your prompt…";
    return findPrompts(task, window.fetch.bind(window))
      .then(function (outcome) { return render(task, outcome, wantedPromptId); })
      .catch(function (err) {
        card.textContent = "Prompt Finder could not reach the catalog: " + err.message;
      });
  }

  document.addEventListener("DOMContentLoaded", function () {
    var form = el("finder-form");
    if (!form) return;
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var task = el("finder-input").value.trim();
      if (task) run(task, "");
    });
    var params = parseParams(window.location.search);
    if (params.task) {
      el("finder-input").value = params.task;
      run(params.task, params.prompt);
    }
  });
})(typeof window !== "undefined" ? window : globalThis);
