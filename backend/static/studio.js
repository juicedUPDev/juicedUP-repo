/* Prompt Studio: route -> select -> governed variables -> render.
   Session run log is in-memory only; nothing is stored or sent. */
(function () {
  "use strict";
  var state = { prompt: null, rendered: null, view: "rendered", log: [] };
  var $ = function (id) { return document.getElementById(id); };

  function logRun(text) {
    state.log.push(new Date().toLocaleTimeString() + " — " + text);
    $("run-log").innerHTML = state.log.map(function (entry) {
      var li = document.createElement("li");
      li.textContent = entry;
      return li.outerHTML;
    }).join("");
  }

  function showOutput() {
    var out = $("output");
    if (!state.rendered) { out.textContent = ""; return; }
    if (state.view === "rendered") out.textContent = state.rendered.rendered;
    else if (state.view === "json") out.textContent = JSON.stringify(state.rendered, null, 2);
    else out.textContent =
      "POST /api/prompts/" + state.prompt.id + "/render\n" +
      "Content-Type: application/json\n\n" +
      JSON.stringify({ variables: collectVariables() }, null, 2);
  }

  function collectVariables() {
    var vars = {};
    document.querySelectorAll("#variable-form [data-var]").forEach(function (el) {
      if (el.value.trim()) vars[el.getAttribute("data-var")] = el.value;
    });
    return vars;
  }

  function selectPrompt(id) {
    fetch("/api/prompts/" + encodeURIComponent(id))
      .then(function (r) { return r.json(); })
      .then(function (prompt) {
        state.prompt = prompt;
        state.rendered = null;
        $("selected-prompt").textContent =
          prompt.title + " (" + prompt.id + ") — " + (prompt.description || "");
        var form = $("variable-form");
        form.innerHTML = "";
        (prompt.variables || []).forEach(function (spec) {
          var label = document.createElement("label");
          label.textContent = spec.name + (spec.required ? " *" : "") +
            (spec.description ? " — " + spec.description : "");
          var input = document.createElement("textarea");
          input.rows = 2;
          input.setAttribute("data-var", spec.name);
          if (spec.example) input.placeholder = "e.g. " + spec.example;
          form.appendChild(label);
          form.appendChild(input);
        });
        $("render-actions").hidden = false;
        $("governance").textContent = "";
        showOutput();
        logRun("selected " + prompt.id);
      });
  }

  $("route-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var query = $("route-query").value.trim();
    if (!query) return;
    var started = performance.now();
    fetch("/api/route", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: query,
        limit: 5,
        weights: {
          title: parseFloat($("w-title").value),
          description: parseFloat($("w-description").value),
          id: parseFloat($("w-id").value)
        }
      })
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var ms = Math.round(performance.now() - started);
        $("route-status").textContent =
          data.results.length + " matches across " + data.catalog_prompts +
          " catalog prompts · " + ms + " ms";
        var list = $("route-results");
        list.innerHTML = "";
        data.results.forEach(function (result) {
          var li = document.createElement("li");
          var terms = result.matched_terms.map(function (t) {
            return t.term + " (" + t.fields.join(", ") + (t.expanded ? ", synonym" : "") + ")";
          }).join(" · ");
          li.innerHTML =
            "<strong></strong> <code></code>" +
            '<div class="bar"><div class="bar-fill"></div></div>' +
            "<p></p><p class=\"terms\"></p>";
          li.querySelector(".bar-fill").style.width =
            Math.round(result.confidence * 100) + "%";
          li.querySelector("strong").textContent = result.title;
          li.querySelector("code").textContent = result.id;
          li.querySelector("p").textContent = result.description;
          li.querySelector(".terms").textContent =
            "confidence " + result.confidence.toFixed(2) + " · matched: " + terms;
          var btn = document.createElement("button");
          btn.type = "button";
          btn.textContent = "Open in Studio";
          btn.addEventListener("click", function () { selectPrompt(result.id); });
          li.appendChild(btn);
          list.appendChild(li);
        });
        logRun("routed \"" + query + "\" -> " +
          (data.results[0] ? data.results[0].id : "no match"));
      });
  });

  $("render-btn").addEventListener("click", function () {
    if (!state.prompt) return;
    var started = performance.now();
    fetch("/api/prompts/" + encodeURIComponent(state.prompt.id) + "/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ variables: collectVariables() })
    })
      .then(function (r) { return r.json(); })
      .then(function (rendered) {
        state.rendered = rendered;
        var required = (state.prompt.variables || []).filter(function (v) { return v.required; });
        var filled = required.length - rendered.missing_required.length;
        var score = required.length ? Math.round((filled / required.length) * 100) : 100;
        $("governance").textContent =
          "Governance: " + score + "% required variables filled" +
          (rendered.complete ? " · complete" :
            " · missing: " + rendered.missing_required.join(", ")) +
          " · " + rendered.character_count + " chars · ~" +
          Math.ceil(rendered.character_count / 4) + " tokens · " +
          Math.round(performance.now() - started) + " ms";
        showOutput();
        logRun("rendered " + state.prompt.id + " (" + score + "% governed)");
      });
  });

  $("copy-btn").addEventListener("click", function () {
    if (state.rendered && navigator.clipboard) {
      navigator.clipboard.writeText(state.rendered.rendered);
      logRun("copied rendered prompt");
    }
  });

  $("download-btn").addEventListener("click", function () {
    if (!state.rendered) return;
    var blob = new Blob([state.rendered.rendered], { type: "text/markdown" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = state.prompt.id + ".md";
    a.click();
    URL.revokeObjectURL(a.href);
  });

  document.querySelectorAll(".tabs [data-view]").forEach(function (tab) {
    tab.addEventListener("click", function () {
      state.view = tab.getAttribute("data-view");
      document.querySelectorAll(".tabs [data-view]").forEach(function (t) {
        t.setAttribute("aria-selected", t === tab ? "true" : "false");
      });
      showOutput();
    });
  });
})();
