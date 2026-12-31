/* JuiceBot2 boot wiring, extracted from index.html so the agentic bundle
   can run under an enforcing script-src 'self' CSP (no inline script). */
(function () {
  "use strict";
  var ctx = null;
  var logEl = document.getElementById("log");
  var execEl = document.getElementById("exec-log");
  function say(who, text) {
    var div = document.createElement("div");
    div.className = "msg " + who;
    div.textContent = (who === "user" ? "You: " : "JuiceBot2: ") + text;
    logEl.appendChild(div); logEl.scrollTop = logEl.scrollHeight;
  }
  function event(type, detail) { execEl.textContent += "[" + type + "] " + detail + "\n"; }
  function showRoute(request) {
    var r = window.JuiceRouter.route(request);
    document.getElementById("route-panel").textContent =
      "Route: " + r.agent + " · confidence " + Math.round(r.confidence * 100) + "%" +
      (r.hold ? " · HOLD (" + r.guard + ")" : "") + " — " + r.reason;
    event("route", r.agent + " conf=" + r.confidence + (r.hold ? " HOLD " + r.guard : ""));
    return r;
  }

  var saved = {};
  try { saved = JSON.parse(localStorage.getItem("juicebot2-byok") || "{}"); } catch (e) {}
  if (saved.baseUrl) document.getElementById("base-url").value = saved.baseUrl;
  if (saved.model) document.getElementById("model").value = saved.model;
  if (saved.apiKey) document.getElementById("api-key").value = saved.apiKey;

  document.getElementById("save-settings").onclick = function () {
    localStorage.setItem("juicebot2-byok", JSON.stringify(settings()));
    say("bot", "Settings saved in this browser only. Ask away.");
  };
  document.getElementById("delete-settings").onclick = function () {
    localStorage.removeItem("juicebot2-byok");
    document.getElementById("api-key").value = "";
    say("bot", "Saved key deleted from this browser.");
  };
  function settings() {
    return {
      baseUrl: document.getElementById("base-url").value.trim(),
      model: document.getElementById("model").value.trim(),
      apiKey: document.getElementById("api-key").value.trim()
    };
  }

  var dialog = document.getElementById("confirm-dialog");
  function confirmIrreversible(name, args) {
    return new Promise(function (resolve) {
      document.getElementById("confirm-text").textContent =
        name + " will prepare a draft with: " + JSON.stringify(args) +
        ". Nothing is sent, booked, or paid. You review and send it personally.";
      dialog.showModal();
      document.getElementById("confirm-yes").onclick = function () { dialog.close(); resolve(true); };
      document.getElementById("confirm-no").onclick = function () { dialog.close(); resolve(false); };
    });
  }

  AgenticRuntime.load("./").then(function (loaded) {
    ctx = loaded;
    var graph = document.getElementById("agent-graph");
    graph.innerHTML = "";
    loaded.network.tools.filter(function (t) { return !t.toolbox; }).forEach(function (a) {
      var card = document.createElement("article");
      var h = document.createElement("h3"); h.textContent = a.name + (a.name === loaded.entry.front_man ? " ★ front" : "");
      var p = document.createElement("p"); p.textContent = a.function.description;
      var t = document.createElement("p"); t.className = "tools"; t.textContent = "tools: " + ((a.tools || []).join(", ") || "none");
      card.appendChild(h); card.appendChild(p); card.appendChild(t); graph.appendChild(card);
    });
    var samples = document.getElementById("samples");
    (loaded.entry.sample_queries || []).forEach(function (q) {
      var b = document.createElement("button"); b.type = "button"; b.textContent = q;
      b.onclick = function () { document.getElementById("input").value = q; };
      samples.appendChild(b);
    });
    event("load", "manifest + network validated; front=" + loaded.entry.front_man);
    say("bot", "Network loaded and validated. Add your key in AI model settings, or run the local demo.");
  }).catch(function (err) {
    document.getElementById("agent-graph").textContent = "Failed to load network: " + err.message;
    event("error", err.message);
  });

  document.getElementById("chat-form").onsubmit = function (e) {
    e.preventDefault();
    var request = document.getElementById("input").value.trim();
    if (!request || !ctx) return;
    say("user", request);
    var routed = showRoute(request);
    if (routed.hold) { say("bot", routed.reason); return; }
    var s = settings();
    if (!s.apiKey) { say("bot", "No key set. Open AI model settings and paste your key, or use Local demo (no model call)."); return; }
    AgenticRuntime.runAgent(ctx, ctx.front, request, s, { onEvent: event, confirmIrreversible: confirmIrreversible }, 0)
      .then(function (text) { say("bot", text); })
      .catch(function (err) { say("bot", "Error: " + err.message); event("error", err.message); });
  };

  document.getElementById("local-demo").onclick = function () {
    var request = document.getElementById("input").value.trim() || "Route this: write a launch email, but do not send it";
    say("user", request + "  [local demo, no model]");
    var routed = showRoute(request);
    if (routed.hold) { say("bot", routed.reason); return; }
    window.EjesseActions.route_prompt.handler({ request: request }).then(function (r) {
      event("tool", "website_route_prompt (local demo)");
      say("bot", JSON.stringify(r, null, 2));
    });
  };
})();
