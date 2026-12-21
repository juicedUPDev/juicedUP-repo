// Minimal browser runtime for the Open Agentic Web MVP profile (0.2/0.3).
// Loads agent-manifest.json + the resolved .network.json, validates the graph,
// runs the front agent in the browser against a visitor-chosen
// OpenAI-compatible router (BYOK), dispatches grounded website_* actions,
// delegates to internal agents, confirms irreversible actions in the browser,
// and sends the visitor key only to the chosen router. No peer contact:
// peer_policy is closed in this prototype ([Pending Update] peer demo).
(function () {
  "use strict";
  var MAX_STEPS = 12;

  function fail(msg) { throw new Error(msg); }

  function validate(manifest, network) {
    if (!manifest || !Array.isArray(manifest.networks) || !manifest.networks.length) fail("Manifest has no networks.");
    var entry = manifest.networks[0];
    ["name", "front_man", "hocon"].forEach(function (k) {
      if (!entry[k] || typeof entry[k] !== "string") fail("Manifest network missing " + k + ".");
    });
    if (!network || !Array.isArray(network.tools) || !network.tools.length) fail("Network has no tools/agents.");
    var names = {};
    network.tools.forEach(function (t) {
      if (!t.name) fail("Agent/tool without a name.");
      if (names[t.name]) fail("Duplicate agent name: " + t.name);
      names[t.name] = t;
    });
    var front = names[entry.front_man];
    if (!front || front.toolbox || front.class) fail("front_man is not an agent in the network.");
    if (!front.instructions) fail("Front agent has no instructions.");
    network.tools.forEach(function (t) {
      (t.tools || []).forEach(function (ref) {
        if (typeof ref !== "string") fail("Unsupported tool reference in " + t.name + " (MCP descriptors are [Pending Update]).");
        if (/^https?:\/\//.test(ref)) fail("Peer/MCP URL not allowed while peer_policy is closed: " + ref);
        if (!names[ref]) fail("Missing tool reference " + ref + " from " + t.name + ".");
      });
      var allow = t.allow || {};
      ["to_downstream", "to_upstream"].forEach(function (dir) {
        var rule = allow[dir] && allow[dir].sly_data;
        if (rule === true || rule === "*") fail("Private-context rule must name fields or be false (" + t.name + ").");
      });
    });
    var raw = JSON.stringify(network);
    if (/\$\{[A-Za-z_]/.test(raw)) fail("Unresolved substitution in network file.");
    return { entry: entry, agents: names, front: front };
  }

  function load(base) {
    return fetch(base + "agent-manifest.json").then(function (r) {
      if (!r.ok) fail("agent-manifest.json HTTP " + r.status);
      return r.json();
    }).then(function (manifest) {
      var entry = manifest.networks[0];
      var url = new URL(entry.hocon, new URL(base, location.href)).href;
      return fetch(url).then(function (r) {
        if (!r.ok) fail("Network file HTTP " + r.status);
        return r.json();
      }).then(function (network) {
        var v = validate(manifest, network);
        return { manifest: manifest, network: network, entry: v.entry, agents: v.agents, front: v.front };
      });
    });
  }

  function toolDefs(agent, ctx) {
    return (agent.tools || []).map(function (ref) {
      if (ref.indexOf("website_") === 0) {
        var actionName = ref.slice("website_".length);
        var action = window.EjesseActions[actionName];
        if (!action) fail("Site action not registered: " + ref);
        return { type: "function", function: { name: ref, description: action.description, parameters: action.parameters } };
      }
      var sub = ctx.agents[ref];
      return { type: "function", function: { name: ref, description: (sub.function && sub.function.description) || ref,
        parameters: (sub.function && sub.function.parameters) || { type: "object", properties: { request: { type: "string" } }, required: ["request"] } } };
    });
  }

  function expandInstructions(agent, ctx) {
    var text = agent.instructions || "";
    var defs = (ctx.network.commondefs && ctx.network.commondefs.replacement_strings) || {};
    Object.keys(defs).forEach(function (k) { text = text.split("{" + k + "}").join(defs[k]); });
    return text;
  }

  // hooks: { onEvent(type, detail), confirmIrreversible(name, args) -> Promise<boolean> }
  function runAgent(ctx, agent, request, settings, hooks, depth) {
    if (depth > 3) return Promise.resolve("HOLD: composition depth limit reached.");
    var messages = [
      { role: "system", content: expandInstructions(agent, ctx) },
      { role: "user", content: request }
    ];
    var tools = toolDefs(agent, ctx);
    var step = 0;
    function loop() {
      if (++step > MAX_STEPS) return Promise.resolve("HOLD: step limit (" + MAX_STEPS + ") reached.");
      var body = { model: settings.model, messages: messages, stream: false };
      if (tools.length) { body.tools = tools; body.tool_choice = "auto"; }
      hooks.onEvent("model", agent.name + " -> " + settings.baseUrl + " (" + settings.model + ")");
      return fetch(settings.baseUrl.replace(/\/$/, "") + "/chat/completions", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": "Bearer " + settings.apiKey },
        body: JSON.stringify(body)
      }).then(function (r) {
        if (!r.ok) return r.text().then(function (t) { fail("Router HTTP " + r.status + ": " + t.slice(0, 200)); });
        return r.json();
      }).then(function (data) {
        var msg = data.choices && data.choices[0] && data.choices[0].message;
        if (!msg) fail("Router returned no message.");
        messages.push(msg);
        var calls = msg.tool_calls || [];
        if (!calls.length) return msg.content || "";
        var chain = Promise.resolve();
        calls.forEach(function (call) {
          chain = chain.then(function () {
            var name = call.function.name;
            var args = {};
            try { args = JSON.parse(call.function.arguments || "{}"); } catch (e) { args = {}; }
            hooks.onEvent("tool", name + " " + JSON.stringify(args).slice(0, 160));
            var exec;
            if (name.indexOf("website_") === 0) {
              var actionName = name.slice("website_".length);
              var action = window.EjesseActions[actionName];
              exec = Promise.resolve(action.effect === "irreversible"
                ? hooks.confirmIrreversible(name, args)
                : true).then(function (ok) {
                  if (!ok) { hooks.onEvent("consent", name + " declined by visitor; nothing ran."); return { ok: false, cancelled: true, reason: "Visitor declined. Nothing happened." }; }
                  return action.handler(args);
                });
            } else {
              exec = runAgent(ctx, ctx.agents[name], String(args.request || request), settings, hooks, depth + 1)
                .then(function (text) { return { ok: true, agent: name, result: text }; });
            }
            return exec.then(function (result) {
              messages.push({ role: "tool", tool_call_id: call.id, content: JSON.stringify(result) });
            }).catch(function (err) {
              messages.push({ role: "tool", tool_call_id: call.id, content: JSON.stringify({ ok: false, error: String(err && err.message || err) }) });
            });
          });
        });
        return chain.then(loop);
      });
    }
    return loop();
  }

  window.AgenticRuntime = { load: load, validate: validate, runAgent: runAgent };
})();
