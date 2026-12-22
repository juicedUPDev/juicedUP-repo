// Prompt Finder: no-account visitor tool for JuiceBot2.
// Visitor types a task -> safety guard first (JuiceRouter) -> existing
// POST /api/route over the prompt catalog -> shareable result card.
// Share link encodes task + chosen prompt id in URL params, so opening
// the link reproduces the same result. No key, no account, no storage.
(function (root) {
  "use strict";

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

  function findPrompts(task, fetchFn) {
    var routed = root.JuiceRouter.route(task);
    if (routed.hold) {
      return Promise.resolve({ hold: true, guard: routed.guard, reason: routed.reason, results: [] });
    }
    return fetchFn("/api/route", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ query: task, limit: 3 })
    }).then(function (res) {
      if (!res.ok) throw new Error("Prompt catalog returned " + res.status);
      return res.json();
    }).then(function (data) {
      return {
        hold: false,
        catalog_prompts: data.catalog_prompts,
        results: data.results || []
      };
    });
  }

  var api = {
    buildShareUrl: buildShareUrl,
    parseParams: parseParams,
    pickResult: pickResult,
    shareText: shareText,
    findPrompts: findPrompts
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
    if (!outcome.results.length) {
      card.textContent = "No prompt matched that task yet. Try describing the outcome you want.";
      return null;
    }
    var best = pickResult(outcome.results, wantedPromptId);
    var h = document.createElement("h3");
    h.textContent = "Best prompt: " + best.title;
    var meta = document.createElement("p");
    meta.className = "note";
    meta.textContent = best.id + " · " + best.category + " · matched from " +
      outcome.catalog_prompts + " prompts · confidence " +
      Math.round((best.confidence || 0) * 100) + "%";
    var desc = document.createElement("p");
    desc.textContent = best.description;
    card.appendChild(h); card.appendChild(meta); card.appendChild(desc);
    if (best.variables && best.variables.length) {
      var vars = document.createElement("p");
      vars.className = "note";
      vars.textContent = "Fill in: " + best.variables.join(", ");
      card.appendChild(vars);
    }
    var others = outcome.results.filter(function (r) { return r.id !== best.id; });
    if (others.length) {
      var alt = document.createElement("p");
      alt.className = "note";
      alt.textContent = "Also close: " + others.map(function (r) { return r.title; }).join(" · ");
      card.appendChild(alt);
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
