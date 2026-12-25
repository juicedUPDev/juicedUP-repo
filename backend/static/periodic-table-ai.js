/* AI Periodic Table Explorer & GenAI Architect (03.GENAI / BIB-710.PT72) controller */

(function () {
  "use strict";

  const API_URL = "/api/v1/mcp/periodic-table-ai";
  const STREAM_URL = "/api/v1/mcp/periodic-table-ai/synthesize/stream";
  const COMPOUNDS_URL = "/api/v1/mcp/periodic-table-ai/compounds";
  const COMPOUND_SYNTH_URL = "/api/v1/mcp/periodic-table-ai/compounds/synthesize";
  const state = {
    elementsBySymbol: {},
    staged: [],
    hh050Cleared: false,
    activeSymbol: null,
    lastStarterCode: "",
    activeCompound: null,
    activeSdkTab: "python",
  };

  const els = {
    themeBtn: document.getElementById("theme-toggle-btn"),
    hh050Toggle: document.getElementById("hh050-clearance-toggle"),
    hh050Pill: document.getElementById("hh050-pill-label"),
    hh050Stat: document.getElementById("stat-hh050-state"),
    bondsStat: document.getElementById("stat-bonds-count"),
    stagedCount: document.getElementById("stat-staged-count"),
    stagedChips: document.getElementById("staged-chips"),
    gateAlert: document.getElementById("gate-alert"),
    clearBtn: document.getElementById("clear-stack-btn"),
    synthesizeCompoundBtn: document.getElementById("synthesize-compound-btn"),
    synthesizeBtn: document.getElementById("synthesize-genai-btn"),
    dispatchBtn: document.getElementById("dispatch-fastmcp-btn"),
    intentInput: document.getElementById("stack-intent-input"),
    modelSelect: document.getElementById("genai-model-select"),
    diagnosticsPanel: document.getElementById("diagnostics-panel"),
    compoundWrap: document.getElementById("compound-card-wrap"),
    compoundTitle: document.getElementById("compound-name-heading"),
    compoundVerdict: document.getElementById("compound-verdict-badge"),
    compoundMetrics: document.getElementById("compound-metrics-grid"),
    compoundEmergent: document.getElementById("compound-emergent-list"),
    compoundSdkCode: document.getElementById("compound-sdk-code"),
    autoStabilizeBtn: document.getElementById("auto-stabilize-btn"),
    tabPythonSdk: document.getElementById("tab-python-sdk"),
    tabTsSdk: document.getElementById("tab-ts-sdk"),
    copyCompoundSdkBtn: document.getElementById("copy-compound-sdk-btn"),
    compoundShelfWrap: document.getElementById("compound-shelf-wrap"),
    compoundShelf: document.getElementById("compound-shelf"),
    genaiWrap: document.getElementById("genai-output-wrap"),
    genaiBadge: document.getElementById("genai-status-badge"),
    genaiNarrative: document.getElementById("genai-narrative-output"),
    genaiCodeWrap: document.getElementById("genai-code-wrap"),
    genaiStarterCode: document.getElementById("genai-starter-code"),
    copyCodeBtn: document.getElementById("copy-starter-code-btn"),
    dispatchWrap: document.getElementById("dispatch-result-wrap"),
    dispatchBadge: document.getElementById("dispatch-status-badge"),
    dispatchJson: document.getElementById("dispatch-result-json"),
    searchInput: document.getElementById("element-search"),
    blockFilter: document.getElementById("block-filter"),
    familyFilter: document.getElementById("family-filter"),
    inspectorTitle: document.getElementById("inspector-title"),
    inspectorSummary: document.getElementById("inspector-summary"),
    inspectorBadge: document.getElementById("inspector-gate-badge"),
    inspectorMeta: document.getElementById("inspector-meta"),
    openDossierBtn: document.getElementById("open-dossier-btn"),
    dossierDialog: document.getElementById("element-dossier-dialog"),
    dossierKicker: document.getElementById("dossier-kicker"),
    dossierTitle: document.getElementById("dossier-dialog-title"),
    dossierSummary: document.getElementById("dossier-summary"),
    dossierSections: document.getElementById("dossier-sections"),
    tiles: Array.from(document.querySelectorAll(".pt-tile")),
    presetBtns: Array.from(document.querySelectorAll(".preset-btn")),
  };

  function escapeHtml(str) {
    return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme;
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = next;
    try {
      localStorage.setItem("color-scheme", next);
      localStorage.setItem("ejesse_theme", next);
    } catch (_) {}
  }

  function showGateAlert(message) {
    if (!els.gateAlert) return;
    if (!message) {
      els.gateAlert.classList.add("hidden");
      els.gateAlert.textContent = "";
      return;
    }
    els.gateAlert.textContent = message;
    els.gateAlert.classList.remove("hidden");
  }

  function highlightBonds(symbol) {
    const item = state.elementsBySymbol[symbol];
    const bonded = new Set(item && item.bonds_with ? item.bonds_with : []);
    els.tiles.forEach((tile) => {
      tile.classList.toggle("bond-highlight", bonded.has(tile.dataset.symbol));
    });
  }

  function computeActiveBondCount() {
    const set = new Set(state.staged);
    const seen = new Set();
    state.staged.forEach((sym) => {
      const item = state.elementsBySymbol[sym];
      (item && item.bonds_with ? item.bonds_with : []).forEach((partner) => {
        if (set.has(partner)) {
          seen.add([sym, partner].sort().join("-"));
        }
      });
    });
    return seen.size;
  }

  function renderInspector(symbol) {
    state.activeSymbol = symbol;
    highlightBonds(symbol);
    const item = state.elementsBySymbol[symbol];
    if (!item || !els.inspectorTitle) return;
    els.inspectorTitle.textContent = `${item.symbol} — ${item.name} (#${item.atomic_number} · Mass ${item.atomic_mass})`;
    els.inspectorSummary.textContent = item.summary;
    els.inspectorBadge.textContent = `${item.governance_gate}${item.requires_hh050 ? " · HH050" : ""}`;
    if (els.openDossierBtn) els.openDossierBtn.classList.remove("hidden");

    const rows = [
      ["Complexity Row", item.row_label],
      ["Functional Family", item.family_label],
      ["Orbital Block", item.block],
      ["HustleHack Anchor", item.anchor_card],
      ["Chemical Bonds", (item.bonds_with || []).join(", ") || "—"],
      ["Antigravity Model", item.model],
    ];
    els.inspectorMeta.innerHTML = rows
      .map(([k, v]) => `<div><dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd></div>`)
      .join("");
    els.inspectorMeta.classList.remove("hidden");
  }

  async function openElementDossier(symbol) {
    if (!symbol || !els.dossierDialog) return;
    try {
      const res = await fetch(`${API_URL}/elements/${encodeURIComponent(symbol)}`);
      if (!res.ok) return;
      const data = await res.json();
      const el = data.element;
      els.dossierKicker.textContent = `${data.call_number} · ${el.block} · ${el.anchor_card}`;
      els.dossierTitle.textContent = `${el.symbol} — ${el.name}`;
      els.dossierSummary.textContent = el.summary;

      const bondsList = (data.bonded_elements || [])
        .map((b) => `<li><strong>${escapeHtml(b.symbol)}</strong> (${escapeHtml(b.name)}) · ${escapeHtml(b.block)}</li>`)
        .join("");
      const protoList = (el.reference_protocols || [])
        .map((p) => `<li>${escapeHtml(p)}</li>`)
        .join("");
      const antiList = (el.antipatterns || [])
        .map((a) => `<li>${escapeHtml(a)}</li>`)
        .join("");

      els.dossierSections.innerHTML = `
        <div class="dossier-box"><div class="panel-label">Synergistic Chemical Bonds</div><ul>${bondsList}</ul></div>
        <div class="dossier-box"><div class="panel-label">Reference Protocols &amp; SDK Bindings</div><ul>${protoList}</ul></div>
        <div class="dossier-box"><div class="panel-label">Unsafe Reactions &amp; Antipatterns</div><ul>${antiList}</ul></div>
      `;
      els.dossierDialog.showModal();
    } catch (_) {}
  }

  function renderStaged() {
    if (els.stagedCount) els.stagedCount.textContent = String(state.staged.length);
    if (els.bondsStat) els.bondsStat.textContent = String(computeActiveBondCount());

    els.tiles.forEach((tile) => {
      const sym = tile.dataset.symbol;
      const isStaged = state.staged.includes(sym);
      tile.classList.toggle("staged", isStaged);
      tile.setAttribute("aria-pressed", isStaged ? "true" : "false");
    });

    if (!els.stagedChips) return;
    if (!state.staged.length) {
      els.stagedChips.innerHTML =
        '<span class="empty-hint">Click any element in the 4×5 matrix or pick a Compound Preset above.</span>';
      if (els.diagnosticsPanel) {
        els.diagnosticsPanel.classList.add("hidden");
        els.diagnosticsPanel.innerHTML = "";
      }
      return;
    }

    els.stagedChips.innerHTML = "";
    state.staged.forEach((sym) => {
      const item = state.elementsBySymbol[sym];
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `staged-chip${item && item.requires_hh050 ? " f-block" : ""}`;
      chip.textContent = `${sym} ×`;
      chip.title = `Remove ${sym} from staged stack`;
      chip.addEventListener("click", () => {
        state.staged = state.staged.filter((s) => s !== sym);
        showGateAlert("");
        renderStaged();
      });
      els.stagedChips.appendChild(chip);
    });

    renderLocalDiagnostics();
  }

  function renderLocalDiagnostics() {
    if (!els.diagnosticsPanel) return;
    const set = new Set(state.staged);
    const notes = [];

    const stagedF = state.staged.filter(
      (sym) => state.elementsBySymbol[sym] && state.elementsBySymbol[sym].requires_hh050
    );
    if (stagedF.length && !state.hh050Cleared) {
      notes.push({
        level: "error",
        text: `HH050 Gate LOCKED: f-Block elements (${stagedF.join(", ")}) cannot be synthesized or dispatched until HH050 is cleared.`,
      });
    }
    if ((set.has("AG") || set.has("MA")) && !(set.has("GR") && set.has("RT"))) {
      notes.push({
        level: "warning",
        text: "Unguarded Agent Gap: Agents (AG) / Multi-agent Systems (MA) should pair with Guardrails (GR) and Red Teaming (RT).",
      });
    }
    if (set.has("RG") && !(set.has("IN") || set.has("GR"))) {
      notes.push({
        level: "warning",
        text: "RAG Validation Deficit: Pair RAG (RG) with Interpretability (IN) or Guardrails (GR) before Tier 4 promotion.",
      });
    }

    if (!notes.length) {
      els.diagnosticsPanel.classList.add("hidden");
      els.diagnosticsPanel.innerHTML = "";
      return;
    }

    els.diagnosticsPanel.innerHTML = notes
      .map((n) => `<div class="diag-item${n.level === "error" ? " error" : ""}">${escapeHtml(n.text)}</div>`)
      .join("");
    els.diagnosticsPanel.classList.remove("hidden");
  }

  function updateHh050Ui() {
    const cleared = Boolean(state.hh050Cleared);
    if (els.hh050Toggle) {
      els.hh050Toggle.checked = cleared;
      const wrapper = els.hh050Toggle.closest(".hh050-toggle");
      if (wrapper) wrapper.classList.toggle("cleared", cleared);
    }
    if (els.hh050Pill) {
      els.hh050Pill.textContent = cleared ? "HH050 Gate: CLEARED" : "HH050 Gate: LOCKED";
    }
    if (els.hh050Stat) {
      els.hh050Stat.textContent = cleared ? "CLEARED" : "LOCKED";
      els.hh050Stat.classList.toggle("gate-cleared-text", cleared);
      els.hh050Stat.classList.toggle("gate-locked-text", !cleared);
    }
    renderLocalDiagnostics();
  }

  function toggleElement(symbol) {
    renderInspector(symbol);
    const tile = els.tiles.find((t) => t.dataset.symbol === symbol);
    const requiresHh050 = tile && tile.dataset.requiresHh050 === "true";

    if (state.staged.includes(symbol)) {
      state.staged = state.staged.filter((s) => s !== symbol);
      showGateAlert("");
      renderStaged();
      return;
    }

    if (requiresHh050 && !state.hh050Cleared) {
      showGateAlert(
        `HH050 Gate LOCKED — cannot stage f-Block element ${symbol} until HH050 clearance is enabled.`
      );
      return;
    }

    showGateAlert("");
    state.staged.push(symbol);
    renderStaged();
  }

  function applyPreset(btn) {
    const symbols = (btn.dataset.presetElements || "").split(",").filter(Boolean);
    const requiresHh050 = btn.dataset.presetHh050 === "true";
    if (requiresHh050 && !state.hh050Cleared) {
      showGateAlert(
        `Preset "${btn.querySelector(".preset-name").textContent}" contains f-Block elements. Clear HH050 Gate first to load it.`
      );
      return;
    }
    showGateAlert("");
    state.staged = symbols;
    if (els.intentInput && btn.dataset.presetUsecase) {
      els.intentInput.value = btn.dataset.presetUsecase;
    }
    if (els.modelSelect && btn.dataset.presetModel) {
      els.modelSelect.value = btn.dataset.presetModel;
    }
    if (symbols.length) renderInspector(symbols[0]);
    renderStaged();
  }

  function applyFilters() {
    const q = (els.searchInput ? els.searchInput.value : "").trim().toLowerCase();
    const block = els.blockFilter ? els.blockFilter.value : "";
    const family = els.familyFilter ? els.familyFilter.value : "";

    els.tiles.forEach((tile) => {
      const haystack = `${tile.dataset.symbol} ${tile.dataset.name} ${tile.dataset.card} ${tile.dataset.model}`.toLowerCase();
      const matchQuery = !q || haystack.includes(q);
      const matchBlock = !block || tile.dataset.block === block;
      const matchFamily = !family || tile.dataset.family === family;
      tile.classList.toggle("filtered-out", !(matchQuery && matchBlock && matchFamily));
    });
  }

  async function synthesizeWithGenAi() {
    if (!state.staged.length) {
      showGateAlert("Stage at least one AI Periodic Table element before synthesizing.");
      return;
    }

    showGateAlert("");
    if (els.synthesizeBtn) els.synthesizeBtn.disabled = true;
    if (els.genaiWrap) els.genaiWrap.classList.remove("hidden");
    if (els.genaiCodeWrap) els.genaiCodeWrap.classList.add("hidden");
    if (els.copyCodeBtn) els.copyCodeBtn.classList.add("hidden");
    if (els.genaiNarrative) els.genaiNarrative.textContent = "Synthesizing with google-genai...\n";
    if (els.genaiBadge) {
      els.genaiBadge.textContent = "STREAMING";
      els.genaiBadge.classList.remove("ok", "error");
    }

    try {
      const res = await fetch(STREAM_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elements: state.staged,
          hh050_cleared: state.hh050Cleared,
          use_case: (els.intentInput && els.intentInput.value.trim()) || "Enterprise AI architecture",
          model: (els.modelSelect && els.modelSelect.value) || "gemini-4-carbon",
        }),
      });

      if (!res.ok) {
        const errData = await res.json();
        els.genaiBadge.textContent = errData.status || `HTTP_${res.status}`;
        els.genaiBadge.classList.add("error");
        els.genaiNarrative.textContent = JSON.stringify(errData, null, 2);
        if (errData.message) showGateAlert(errData.message);
        return;
      }

      els.genaiNarrative.textContent = "";
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";

        for (const raw of events) {
          if (!raw.startsWith("data: ")) continue;
          const evt = JSON.parse(raw.slice(6));
          if (evt.type === "meta") {
            els.genaiBadge.textContent = `${String(evt.mode || "").toUpperCase()} · ${evt.model}`;
          } else if (evt.type === "chunk") {
            els.genaiNarrative.textContent += evt.text;
          } else if (evt.type === "done") {
            els.genaiBadge.classList.add("ok");
            if (evt.blueprint && evt.blueprint.genai_starter_code) {
              state.lastStarterCode = evt.blueprint.genai_starter_code;
              els.genaiStarterCode.textContent = state.lastStarterCode;
              els.genaiCodeWrap.classList.remove("hidden");
              els.copyCodeBtn.classList.remove("hidden");
            }
          }
        }
      }
    } catch (err) {
      els.genaiBadge.textContent = "ERROR";
      els.genaiBadge.classList.add("error");
      showGateAlert(`GenAI synthesis error: ${err.message || err}`);
    } finally {
      if (els.synthesizeBtn) els.synthesizeBtn.disabled = false;
    }
  }

  async function dispatchFastMcp() {
    if (!state.staged.length) {
      showGateAlert("Stage at least one AI Periodic Table element before dispatching to FastMCP.");
      return;
    }

    showGateAlert("");
    if (els.dispatchBtn) els.dispatchBtn.disabled = true;
    try {
      const res = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elements: state.staged,
          hh050_cleared: state.hh050Cleared,
          intent: (els.intentInput && els.intentInput.value.trim()) || "compile-skill-stack-plan",
          target_ecosystem: "ejesse.com",
        }),
      });
      const data = await res.json();
      if (els.dispatchWrap && els.dispatchBadge && els.dispatchJson) {
        els.dispatchWrap.classList.remove("hidden");
        els.dispatchBadge.textContent = data.status || `HTTP_${res.status}`;
        els.dispatchBadge.classList.toggle("ok", res.ok);
        els.dispatchBadge.classList.toggle("error", !res.ok);
        els.dispatchJson.textContent = JSON.stringify(data, null, 2);
      }
      if (!res.ok && data.message) {
        showGateAlert(data.message);
      }
    } catch (err) {
      showGateAlert(`FastMCP dispatch error: ${err.message || err}`);
    } finally {
      if (els.dispatchBtn) els.dispatchBtn.disabled = false;
    }
  }

  function renderCompoundSdkCode() {
    if (!state.activeCompound || !els.compoundSdkCode) return;
    const snippets = state.activeCompound.sdk_snippets || {};
    const isTs = state.activeSdkTab === "ts";
    els.compoundSdkCode.textContent = isTs
      ? snippets.typescript_vercel_ai_sdk || ""
      : snippets.python_google_genai || "";
    if (els.tabPythonSdk) els.tabPythonSdk.classList.toggle("btn-primary", !isTs);
    if (els.tabTsSdk) els.tabTsSdk.classList.toggle("btn-primary", isTs);
  }

  function renderCompoundCard(compound) {
    state.activeCompound = compound;
    if (!els.compoundWrap) return;
    els.compoundWrap.classList.remove("hidden");
    els.compoundTitle.textContent = `${compound.name} (${compound.molecular_formula})`;

    const verdict = compound.ga01_verdict || "APPROVED";
    els.compoundVerdict.textContent = `${verdict} · ${String(compound.synthesis_mode || "").toUpperCase()}`;
    els.compoundVerdict.classList.toggle("ok", verdict === "APPROVED");
    els.compoundVerdict.classList.toggle("error", verdict === "GA-01 BLOCK");

    const tm = compound.trinity_mosaic || { C: 0, A: 0, P: 0, total: 0, max_bound: 24 };
    const metrics = [
      ["Molecular Mass", `${compound.molecular_mass} u`],
      ["Synergy Stability", `${compound.synergy_bps} bps`],
      ["Trinity Mosaic", `C:${tm.C} A:${tm.A} P:${tm.P} (${tm.total}/${tm.max_bound})`],
      ["Active Bonds", `${(compound.active_bonds || []).length} bonds`],
    ];
    els.compoundMetrics.innerHTML = metrics
      .map(
        ([k, v]) =>
          `<div class="compound-metric"><div class="compound-metric-label">${escapeHtml(k)}</div><div class="compound-metric-value">${escapeHtml(v)}</div></div>`
      )
      .join("");

    const emergent = compound.emergent_properties || [];
    els.compoundEmergent.innerHTML = emergent
      .map((prop) => `<span class="emergent-pill">${escapeHtml(prop)}</span>`)
      .join("");

    const recs = compound.recommended_additions || [];
    if (els.autoStabilizeBtn) {
      if (recs.length && verdict !== "APPROVED") {
        els.autoStabilizeBtn.textContent = `Auto-Stabilize (+${recs.join(", ")})`;
        els.autoStabilizeBtn.classList.remove("hidden");
      } else {
        els.autoStabilizeBtn.classList.add("hidden");
      }
    }

    renderCompoundSdkCode();
  }

  async function loadCompoundShelf() {
    if (!els.compoundShelfWrap || !els.compoundShelf) return;
    try {
      const res = await fetch(COMPOUNDS_URL);
      if (!res.ok) return;
      const data = await res.json();
      const list = data.compounds || [];
      if (!list.length) {
        els.compoundShelfWrap.classList.add("hidden");
        return;
      }
      els.compoundShelfWrap.classList.remove("hidden");
      els.compoundShelf.innerHTML = "";
      list.slice(0, 8).forEach((cmp) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "preset-btn";
        btn.innerHTML = `<span class="preset-name">${escapeHtml(cmp.name)}</span><span class="preset-formula mono">${escapeHtml(cmp.molecular_formula)} · ${cmp.synergy_bps} bps</span>`;
        btn.addEventListener("click", () => {
          const needsHh050 = (cmp.elements || []).some(
            (s) => state.elementsBySymbol[s] && state.elementsBySymbol[s].requires_hh050
          );
          if (needsHh050 && !state.hh050Cleared) {
            state.hh050Cleared = true;
            updateHh050Ui();
          }
          state.staged = [...(cmp.elements || [])];
          if (els.intentInput && cmp.goal) els.intentInput.value = cmp.goal;
          if (state.staged.length) renderInspector(state.staged[0]);
          renderStaged();
          renderCompoundCard(cmp);
        });
        els.compoundShelf.appendChild(btn);
      });
    } catch (_) {}
  }

  async function synthesizeNewCompound(overrideElements) {
    const goal =
      (els.intentInput && els.intentInput.value.trim()) ||
      "Enterprise citation-locked RAG and autonomous agent workflow";
    const elementsToSend = Array.isArray(overrideElements)
      ? overrideElements
      : state.staged.length
        ? state.staged
        : null;

    showGateAlert("");
    if (els.synthesizeCompoundBtn) els.synthesizeCompoundBtn.disabled = true;
    try {
      const res = await fetch(COMPOUND_SYNTH_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          goal,
          elements: elementsToSend,
          hh050_cleared: state.hh050Cleared,
          model: (els.modelSelect && els.modelSelect.value) || "gemini-4-carbon",
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        showGateAlert(data.message || `Synthesis failed (HTTP ${res.status})`);
        return;
      }
      const compound = data.compound;
      if (compound) {
        state.staged = [...(compound.elements || [])];
        if (state.staged.length) renderInspector(state.staged[0]);
        renderStaged();
        renderCompoundCard(compound);
        loadCompoundShelf();
      }
    } catch (err) {
      showGateAlert(`Compound synthesis error: ${err.message || err}`);
    } finally {
      if (els.synthesizeCompoundBtn) els.synthesizeCompoundBtn.disabled = false;
    }
  }

  function autoStabilizeCompound() {
    if (!state.activeCompound) return;
    const recs = state.activeCompound.recommended_additions || [];
    if (!recs.length) return;
    const merged = Array.from(new Set([...state.staged, ...recs]));
    const needsHh050 = merged.some(
      (s) => state.elementsBySymbol[s] && state.elementsBySymbol[s].requires_hh050
    );
    if (needsHh050 && !state.hh050Cleared) {
      state.hh050Cleared = true;
      updateHh050Ui();
    }
    synthesizeNewCompound(merged);
  }

  function installDialogLightDismissFallback() {
    if ("closedBy" in HTMLDialogElement.prototype) return;
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
      let pressedOutside = false;
      dialog.addEventListener("pointerdown", (e) => {
        pressedOutside = outside(e, dialog);
      });
      dialog.addEventListener("pointerup", (e) => {
        if (pressedOutside && outside(e, dialog)) dialog.close();
      });
    }
  }

  async function init() {
    installDialogLightDismissFallback();

    if (els.themeBtn) els.themeBtn.addEventListener("click", toggleTheme);

    if (els.hh050Toggle) {
      els.hh050Toggle.addEventListener("change", () => {
        state.hh050Cleared = els.hh050Toggle.checked;
        showGateAlert("");
        updateHh050Ui();
      });
    }

    if (els.clearBtn) {
      els.clearBtn.addEventListener("click", () => {
        state.staged = [];
        state.activeCompound = null;
        showGateAlert("");
        if (els.compoundWrap) els.compoundWrap.classList.add("hidden");
        if (els.dispatchWrap) els.dispatchWrap.classList.add("hidden");
        if (els.genaiWrap) els.genaiWrap.classList.add("hidden");
        renderStaged();
      });
    }

    if (els.synthesizeCompoundBtn) {
      els.synthesizeCompoundBtn.addEventListener("click", () => synthesizeNewCompound());
    }
    if (els.autoStabilizeBtn) {
      els.autoStabilizeBtn.addEventListener("click", autoStabilizeCompound);
    }
    if (els.tabPythonSdk) {
      els.tabPythonSdk.addEventListener("click", () => {
        state.activeSdkTab = "python";
        renderCompoundSdkCode();
      });
    }
    if (els.tabTsSdk) {
      els.tabTsSdk.addEventListener("click", () => {
        state.activeSdkTab = "ts";
        renderCompoundSdkCode();
      });
    }
    if (els.copyCompoundSdkBtn) {
      els.copyCompoundSdkBtn.addEventListener("click", async () => {
        if (!els.compoundSdkCode || !els.compoundSdkCode.textContent) return;
        try {
          await navigator.clipboard.writeText(els.compoundSdkCode.textContent);
          els.copyCompoundSdkBtn.textContent = "Copied!";
          setTimeout(() => {
            els.copyCompoundSdkBtn.textContent = "Copy Code";
          }, 1500);
        } catch (_) {}
      });
    }

    if (els.synthesizeBtn) els.synthesizeBtn.addEventListener("click", synthesizeWithGenAi);
    if (els.dispatchBtn) els.dispatchBtn.addEventListener("click", dispatchFastMcp);

    if (els.openDossierBtn) {
      els.openDossierBtn.addEventListener("click", () => openElementDossier(state.activeSymbol));
    }

    if (els.copyCodeBtn) {
      els.copyCodeBtn.addEventListener("click", async () => {
        if (!state.lastStarterCode) return;
        try {
          await navigator.clipboard.writeText(state.lastStarterCode);
          els.copyCodeBtn.textContent = "Copied!";
          setTimeout(() => {
            els.copyCodeBtn.textContent = "Copy Python SDK Code";
          }, 1500);
        } catch (_) {}
      });
    }

    if (els.searchInput) els.searchInput.addEventListener("input", applyFilters);
    if (els.blockFilter) els.blockFilter.addEventListener("change", applyFilters);
    if (els.familyFilter) els.familyFilter.addEventListener("change", applyFilters);

    els.tiles.forEach((tile) => {
      tile.addEventListener("click", () => toggleElement(tile.dataset.symbol));
    });

    els.presetBtns.forEach((btn) => {
      btn.addEventListener("click", () => applyPreset(btn));
    });

    try {
      const res = await fetch(API_URL);
      if (res.ok) {
        const catalog = await res.json();
        (catalog.elements || []).forEach((el) => {
          state.elementsBySymbol[el.symbol] = el;
        });
      }
    } catch (_) {}

    updateHh050Ui();
    renderStaged();
    loadCompoundShelf();
  }

  init();
})();


/* ==========================================================================
   ejesse Console Deck Controller: 6 Reactors, 3D CubeUI, Dual-Lens 72/17,
   Reality Modeling, One-Button Tri-Layer Sync & Dual-Layer Rollback
   ========================================================================== */
(function () {
  "use strict";

  const CONSOLE_API = "/api/v1/console";
  const cState = {
    reactor: "C",
    allotrope: "DIAMOND_LOCKED",
    staged72: [1, 6, 7, 19, 42, 62],
    cubeAngleY: 32,
    spinning: true,
    lastSyncBundle: null,
    lastRealitySnippets: {},
    realityTab: "python_google_genai",
  };

  const cEls = {
    reactorCards: Array.from(document.querySelectorAll(".reactor-card")),
    reactorLabel: document.getElementById("active-reactor-label"),
    allotropeBtns: Array.from(document.querySelectorAll(".allotrope-btn")),
    allotropeLabel: document.getElementById("active-allotrope-label"),
    cube: document.getElementById("cubeui-cube"),
    rotLeft: document.getElementById("cube-rot-left"),
    rotRight: document.getElementById("cube-rot-right"),
    autoToggle: document.getElementById("cube-auto-toggle"),
    lens72Btn: document.getElementById("lens-72-btn"),
    lens17Btn: document.getElementById("lens-17-btn"),
    panel72: document.getElementById("panel-lens-72"),
    panel17: document.getElementById("panel-lens-17"),
    el72Tiles: Array.from(document.querySelectorAll(".el72-tile")),
    el72Search: document.getElementById("el72-search"),
    el72Tier: document.getElementById("el72-tier-filter"),
    el72Family: document.getElementById("el72-family-filter"),
    staged72Count: document.getElementById("stat-staged72-count"),
    clear72Btn: document.getElementById("clear-72-btn"),
    simBtn: document.getElementById("simulate-reality-btn"),
    realityWrap: document.getElementById("reality-result-wrap"),
    realityFormula: document.getElementById("reality-formula-heading"),
    realityVerdict: document.getElementById("reality-verdict-badge"),
    realityMetrics: document.getElementById("reality-metrics-grid"),
    boundPrompts: document.getElementById("bound-prompts-list"),
    boundCards: document.getElementById("bound-cards-list"),
    rtabPy: document.getElementById("rtab-py"),
    rtabTs: document.getElementById("rtab-ts"),
    rtabGcp: document.getElementById("rtab-gcp"),
    realityCode: document.getElementById("reality-sdk-code"),
    copyRealityBtn: document.getElementById("copy-reality-code-btn"),
    hh050Check: document.getElementById("hh050-clearance-toggle"),
    gateAlert: document.getElementById("gate-alert"),
    captureBtn: document.getElementById("capture-airgap-btn"),
    syncBtn: document.getElementById("trilayer-sync-btn"),
    syncPanel: document.getElementById("trilayer-sync-panel"),
    syncDigest: document.getElementById("sync-receipt-digest"),
    syncBadge: document.getElementById("sync-status-badge"),
    intGrid: document.getElementById("integration-grid"),
    dlJson: document.getElementById("dl-trilayer-json-btn"),
    dlMd: document.getElementById("dl-notebooklm-md-btn"),
    dlPy: document.getElementById("dl-gcp-vertex-py-btn"),
    openRollbackBtn: document.getElementById("open-rollback-btn"),
    stripRollbackBtn: document.getElementById("strip-rollback-btn"),
    stripSnapCount: document.getElementById("strip-snap-count"),
    rollbackDialog: document.getElementById("rollback-dialog"),
    snapList: document.getElementById("rollback-snapshots-list"),
    relList: document.getElementById("rollback-releases-list"),
    rbTarget: document.getElementById("rollback-target-select"),
    rbDryRunBtn: document.getElementById("rollback-dryrun-btn"),
    rbOutput: document.getElementById("rollback-output"),
  };

  function esc(val) {
    return String(val || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function alertGate(msg) {
    if (!cEls.gateAlert) return;
    if (!msg) {
      cEls.gateAlert.classList.add("hidden");
      cEls.gateAlert.textContent = "";
      return;
    }
    cEls.gateAlert.textContent = msg;
    cEls.gateAlert.classList.remove("hidden");
  }

  function downloadFile(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function setCubeTransform() {
    if (!cEls.cube) return;
    cEls.cube.classList.toggle("spinning", cState.spinning);
    if (!cState.spinning) {
      cEls.cube.style.transform = `rotateX(-20deg) rotateY(${cState.cubeAngleY}deg)`;
    } else {
      cEls.cube.style.transform = "";
    }
    if (cEls.autoToggle) {
      cEls.autoToggle.textContent = cState.spinning ? "Pause Spin" : "Resume Spin";
    }
  }

  function setReactor(sym, name, modelId) {
    cState.reactor = sym;
    cEls.reactorCards.forEach((card) => {
      const isAct = card.dataset.reactorSymbol === sym;
      card.classList.toggle("active", isAct);
      card.setAttribute("aria-pressed", isAct ? "true" : "false");
    });
    if (cEls.reactorLabel) cEls.reactorLabel.textContent = `${sym} (${name || modelId})`;
    const modelSel = document.getElementById("genai-model-select");
    if (modelSel && modelId) modelSel.value = modelId;
  }

  function setAllotrope(id) {
    cState.allotrope = id;
    cEls.allotropeBtns.forEach((b) => b.classList.toggle("active", b.dataset.allotrope === id));
    if (cEls.allotropeLabel) cEls.allotropeLabel.textContent = id;
  }

  function render72Selection() {
    if (cEls.staged72Count) cEls.staged72Count.textContent = String(cState.staged72.length);
    const selected = new Set(cState.staged72);
    cEls.el72Tiles.forEach((tile) => {
      const num = Number(tile.dataset.num);
      const isOn = selected.has(num);
      tile.classList.toggle("staged", isOn);
      tile.setAttribute("aria-pressed", isOn ? "true" : "false");
    });
  }

  function filter72() {
    const q = (cEls.el72Search ? cEls.el72Search.value : "").trim().toLowerCase();
    const tier = cEls.el72Tier ? cEls.el72Tier.value : "";
    const fam = cEls.el72Family ? cEls.el72Family.value : "";
    cEls.el72Tiles.forEach((tile) => {
      const hay = `${tile.dataset.num} ${tile.dataset.sym} ${tile.dataset.name} ${tile.dataset.call}`;
      const ok =
        (!q || hay.includes(q)) &&
        (!tier || tile.dataset.tier === tier) &&
        (!fam || tile.dataset.family === fam);
      tile.classList.toggle("hidden", !ok);
    });
  }

  function switchLens(lens) {
    const is72 = lens === "72";
    if (cEls.lens72Btn) {
      cEls.lens72Btn.classList.toggle("active", is72);
      cEls.lens72Btn.setAttribute("aria-selected", is72 ? "true" : "false");
    }
    if (cEls.lens17Btn) {
      cEls.lens17Btn.classList.toggle("active", !is72);
      cEls.lens17Btn.setAttribute("aria-selected", !is72 ? "true" : "false");
    }
    if (cEls.panel72) cEls.panel72.classList.toggle("hidden", !is72);
    if (cEls.panel17) cEls.panel17.classList.toggle("hidden", is72);
  }

  function renderRealityCode() {
    if (!cEls.realityCode) return;
    cEls.realityCode.textContent = cState.lastRealitySnippets[cState.realityTab] || "";
    if (cEls.rtabPy) cEls.rtabPy.classList.toggle("btn-primary", cState.realityTab === "python_google_genai");
    if (cEls.rtabTs) cEls.rtabTs.classList.toggle("btn-primary", cState.realityTab === "typescript_vercel_ai_sdk");
    if (cEls.rtabGcp) cEls.rtabGcp.classList.toggle("btn-primary", cState.realityTab === "gcp_vertex_agent_platform");
  }

  let simGeneration = 0;
  function snapshotOwnerHeaders() {
    let token = localStorage.getItem("ejesse-snapshot-owner") || "";
    if (!token) {
      token = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());
      localStorage.setItem("ejesse-snapshot-owner", token);
    }
    return { "X-Snapshot-Owner": token };
  }

  async function simulateReality() {
    const generation = ++simGeneration;
    if (!cState.staged72.length) {
      alertGate("Select at least one element from the 72-Element Matrix before simulating.");
      return;
    }
    alertGate("");
    const goalEl = document.getElementById("stack-intent-input");
    const goal = (goalEl && goalEl.value.trim()) || "Orchestrate HH / jU / ejesse.com reality model";
    const hh050Cleared = Boolean(cEls.hh050Check && cEls.hh050Check.checked);
    if (cEls.simBtn) cEls.simBtn.disabled = true;
    try {
      const res = await fetch(`${CONSOLE_API}/reality-model`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          element_numbers: cState.staged72,
          reactor_symbol: cState.reactor,
          allotrope: cState.allotrope,
          hh050_cleared: hh050Cleared,
          goal,
        }),
      });
      const data = await res.json();
      if (generation !== simGeneration) return; // cleared/superseded
      if (!res.ok) {
        alertGate(data.message || data.detail || `Simulation blocked (HTTP ${res.status})`);
        return;
      }
      const m = data.model;
      cEls.realityWrap.classList.remove("hidden");
      cEls.realityFormula.textContent = m.element_formula;
      cEls.realityVerdict.textContent = m.verdict;
      cEls.realityVerdict.classList.toggle("ok", m.verdict === "APPROVED");
      cEls.realityVerdict.classList.toggle("error", m.verdict === "GA-01 BLOCK");

      const tm = m.trinity_mosaic;
      cEls.realityMetrics.innerHTML = [
        ["Active Reactor", `${m.reactor.symbol} · ${m.reactor.model_id}`],
        ["Latency Est.", `${m.estimated_latency_ms} ms`],
        ["Headroom", `${m.compression_headroom_bps} bps`],
        ["Cohesion Edges", `${m.cohesion_edges} edges`],
        ["Trinity Mosaic", `C:${tm.C} A:${tm.A} P:${tm.P} (${tm.total}/${tm.max_bound})`],
      ]
        .map(
          ([k, v]) =>
            `<div class="compound-metric"><div class="compound-metric-label">${esc(k)}</div><div class="compound-metric-value">${esc(v)}</div></div>`
        )
        .join("");

      cEls.boundPrompts.innerHTML = (m.bound_prompts || [])
        .map((p) => `<div class="bound-item"><strong>${esc(p.id)}</strong> — ${esc(p.title)}</div>`)
        .join("") || '<div class="bound-item">No direct prompt matches found.</div>';

      cEls.boundCards.innerHTML = (m.bound_cards || [])
        .map((c) => `<div class="bound-item"><strong>${esc(c.card_id)}</strong> — ${esc(c.name)} (${esc(c.rarity)})</div>`)
        .join("") || '<div class="bound-item">No direct card matches found.</div>';

      cState.lastRealitySnippets = m.sdk_snippets || {};
      renderRealityCode();
    } catch (err) {
      alertGate(`Reality simulation failed: ${err.message || err}`);
    } finally {
      if (cEls.simBtn) cEls.simBtn.disabled = false;
    }
  }

  async function captureSnapshot() {
    alertGate("");
    if (cEls.captureBtn) cEls.captureBtn.disabled = true;
    try {
      const res = await fetch(`${CONSOLE_API}/snapshots`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...snapshotOwnerHeaders() },
        body: JSON.stringify({
          label: `Console Snapshot (${cState.reactor} · ${cState.allotrope})`,
          active_reactor: cState.reactor,
          allotrope: cState.allotrope,
          staged_elements: cState.staged72,
        }),
      });
      const data = await res.json();
      if (res.ok && data.snapshot) {
        if (data.owner_token) localStorage.setItem("ejesse-snapshot-owner", data.owner_token);
        if (cEls.stripSnapCount) cEls.stripSnapCount.textContent = String(data.total);
        alertGate(`Air-Gap Snapshot captured: ${data.snapshot.id} (SHA-256 ${data.snapshot.sha256.slice(0, 12)})`);
      } else {
        alertGate(`Snapshot capture failed (HTTP ${res.status}): ${data.detail || "error"}`);
      }
    } catch (err) {
      alertGate(`Snapshot capture error: ${err.message || err}`);
    } finally {
      if (cEls.captureBtn) cEls.captureBtn.disabled = false;
    }
  }

  async function runTriLayerSync() {
    alertGate("");
    if (cEls.syncBtn) cEls.syncBtn.disabled = true;
    try {
      const res = await fetch(`${CONSOLE_API}/sync`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: "extract_dry_run",
          active_reactor: cState.reactor,
          allotrope: cState.allotrope,
          staged_elements: cState.staged72,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        alertGate(data.detail || `Sync failed (HTTP ${res.status})`);
        return;
      }
      cState.lastSyncBundle = data.bundle;
      if (cEls.syncPanel) cEls.syncPanel.classList.remove("hidden");
      if (cEls.syncDigest) {
        cEls.syncDigest.textContent = ` · SHA-256: ${String(data.bundle.trilayer_bundle_sha256 || "").slice(0, 16)}`;
      }
      if (cEls.syncBadge) cEls.syncBadge.textContent = data.status;
      if (cEls.intGrid) {
        cEls.intGrid.innerHTML = (data.integrations || [])
          .map(
            (i) =>
              `<div class="int-card"><div><strong>${esc(i.name)}</strong></div><div class="int-card-status">${esc(i.status)} · ${esc(i.mode)}</div></div>`
          )
          .join("");
      }
    } catch (err) {
      alertGate(`Tri-Layer sync error: ${err.message || err}`);
    } finally {
      if (cEls.syncBtn) cEls.syncBtn.disabled = false;
    }
  }

  async function openRollbackDialog() {
    if (!cEls.rollbackDialog) return;
    if (cEls.rbOutput) cEls.rbOutput.classList.add("hidden");
    try {
      const res = await fetch(`${CONSOLE_API}/rollback/targets`, { headers: snapshotOwnerHeaders() });
      if (res.ok) {
        const data = await res.json();
        const snaps = data.airgap_snapshots || [];
        if (cEls.stripSnapCount) cEls.stripSnapCount.textContent = String(snaps.length);
        cEls.snapList.innerHTML = snaps
          .map(
            (s) =>
              `<div class="rollback-item"><div><strong>${esc(s.id)}</strong><div class="small-muted">${esc(s.label)} · ${esc(s.active_reactor)}/${esc(s.allotrope)}</div></div><button type="button" class="btn btn-sm" data-restore-snap="${esc(s.id)}">Replay selection</button></div>`
          )
          .join("");
        cEls.snapList.querySelectorAll("[data-restore-snap]").forEach((btn) => {
          btn.addEventListener("click", () => restoreSnapshot(btn.dataset.restoreSnap));
        });

        const rels = (data.release_ledger && data.release_ledger.releases) || [];
        cEls.relList.innerHTML = [...rels]
          .reverse()
          .slice(0, 5)
          .map(
            (r) =>
              `<div class="rollback-item"><div><strong>v${esc(r.version)}</strong> · <code>${esc(r.git_tag || "")}</code><div class="small-muted">${esc(r.status || "recorded")} · ${esc(String(r.git_sha || "").slice(0, 7))}</div></div><span class="mono small-muted">${esc(r.platform || "")}</span></div>`
          )
          .join("") || '<div class="small-muted">No recorded releases found.</div>';
      }
    } catch (_) {}
    cEls.rollbackDialog.showModal();
  }

  async function restoreSnapshot(snapshotId) {
   try {
    const res = await fetch(`${CONSOLE_API}/rollback`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...snapshotOwnerHeaders() },
      body: JSON.stringify({ layer: "airgap_snapshot", snapshot_id: snapshotId }),
    });
    const data = await res.json();
    if (res.ok && data.restored_snapshot) {
      const s = data.restored_snapshot;
      const sym = s.active_reactor || "C";
      const matchCard = cEls.reactorCards.find((card) => card.dataset.reactorSymbol === sym);
      const rName = matchCard ? matchCard.dataset.reactorName : sym;
      const rModel = matchCard ? matchCard.dataset.reactorModel : "";
      setReactor(sym, rName, rModel);
      setAllotrope(s.allotrope || "DIAMOND_LOCKED");
      cState.staged72 = [...(s.staged_elements || [])];
      render72Selection();
      if (cEls.rbOutput) {
        cEls.rbOutput.classList.remove("hidden");
        cEls.rbOutput.textContent = JSON.stringify(data, null, 2);
      }
    } else {
      alertGate(`Snapshot restore failed (HTTP ${res.status}): ${data.detail || "error"}`);
    }
   } catch (err) {
    alertGate(`Snapshot restore error: ${err.message || err}`);
   }
  }

  async function previewReleaseRollback() {
    const target = cEls.rbTarget ? cEls.rbTarget.value : "git";
    try {
      const res = await fetch(`${CONSOLE_API}/rollback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ layer: "release", target, target_ref: "last-known-good", execute: false }),
      });
      const data = await res.json();
      if (cEls.rbOutput) {
        cEls.rbOutput.classList.remove("hidden");
        cEls.rbOutput.textContent = res.ok
          ? JSON.stringify(data, null, 2)
          : `Preview failed (HTTP ${res.status}): ${data.detail || "error"}`;
      }
    } catch (err) {
      alertGate(`Rollback preview error: ${err.message || err}`);
    }
  }

  function initConsole() {
    cEls.reactorCards.forEach((card) => {
      card.addEventListener("click", () => {
        setReactor(card.dataset.reactorSymbol, card.dataset.reactorName, card.dataset.reactorModel);
      });
    });
    cEls.allotropeBtns.forEach((btn) => {
      btn.addEventListener("click", () => setAllotrope(btn.dataset.allotrope));
    });
    if (cEls.rotLeft) {
      cEls.rotLeft.addEventListener("click", () => {
        cState.spinning = false;
        cState.cubeAngleY -= 45;
        setCubeTransform();
      });
    }
    if (cEls.rotRight) {
      cEls.rotRight.addEventListener("click", () => {
        cState.spinning = false;
        cState.cubeAngleY += 45;
        setCubeTransform();
      });
    }
    if (cEls.autoToggle) {
      cEls.autoToggle.addEventListener("click", () => {
        cState.spinning = !cState.spinning;
        setCubeTransform();
      });
    }
    if (cEls.lens72Btn) cEls.lens72Btn.addEventListener("click", () => switchLens("72"));
    if (cEls.lens17Btn) cEls.lens17Btn.addEventListener("click", () => switchLens("17"));

    cEls.el72Tiles.forEach((tile) => {
      tile.addEventListener("click", () => {
        const num = Number(tile.dataset.num);
        const gated = tile.dataset.hh050 === "true";
        const hhCleared = Boolean(cEls.hh050Check && cEls.hh050Check.checked);
        if (cState.staged72.includes(num)) {
          cState.staged72 = cState.staged72.filter((n) => n !== num);
          alertGate("");
        } else if (gated && !hhCleared) {
          alertGate(`HH050 / Triple-Lock LOCKED — clear HH050 before staging element #${num} (${tile.dataset.sym.toUpperCase()}).`);
          return;
        } else {
          alertGate("");
          cState.staged72.push(num);
        }
        render72Selection();
      });
    });

    if (cEls.el72Search) cEls.el72Search.addEventListener("input", filter72);
    if (cEls.el72Tier) cEls.el72Tier.addEventListener("change", filter72);
    if (cEls.el72Family) cEls.el72Family.addEventListener("change", filter72);
    if (cEls.clear72Btn) {
      cEls.clear72Btn.addEventListener("click", () => {
        simGeneration++;
        cState.staged72 = [];
        alertGate("");
        if (cEls.realityWrap) cEls.realityWrap.classList.add("hidden");
        render72Selection();
      });
    }
    if (cEls.simBtn) cEls.simBtn.addEventListener("click", simulateReality);
    if (cEls.rtabPy) cEls.rtabPy.addEventListener("click", () => { cState.realityTab = "python_google_genai"; renderRealityCode(); });
    if (cEls.rtabTs) cEls.rtabTs.addEventListener("click", () => { cState.realityTab = "typescript_vercel_ai_sdk"; renderRealityCode(); });
    if (cEls.rtabGcp) cEls.rtabGcp.addEventListener("click", () => { cState.realityTab = "gcp_vertex_agent_platform"; renderRealityCode(); });
    if (cEls.copyRealityBtn) {
      cEls.copyRealityBtn.addEventListener("click", async () => {
        if (!cEls.realityCode || !cEls.realityCode.textContent) return;
        try {
          await navigator.clipboard.writeText(cEls.realityCode.textContent);
          cEls.copyRealityBtn.textContent = "Copied!";
          setTimeout(() => { cEls.copyRealityBtn.textContent = "Copy Snippet"; }, 1400);
        } catch (_) {}
      });
    }

    if (cEls.captureBtn) cEls.captureBtn.addEventListener("click", captureSnapshot);
    if (cEls.syncBtn) cEls.syncBtn.addEventListener("click", runTriLayerSync);
    if (cEls.dlJson) {
      cEls.dlJson.addEventListener("click", () => {
        if (!cState.lastSyncBundle) return;
        downloadFile(
          "ejesse_trilayer_sync_bundle.json",
          JSON.stringify(cState.lastSyncBundle.trilayer_manifest_json, null, 2),
          "application/json"
        );
      });
    }
    if (cEls.dlMd) {
      cEls.dlMd.addEventListener("click", () => {
        if (!cState.lastSyncBundle) return;
        downloadFile("ejesse_notebooklm_sources.md", cState.lastSyncBundle.notebooklm_markdown, "text/markdown");
      });
    }
    if (cEls.dlPy) {
      cEls.dlPy.addEventListener("click", () => {
        if (!cState.lastSyncBundle) return;
        downloadFile("ejesse_vertex_agent_platform_export.py", cState.lastSyncBundle.gcp_vertex_prompts_py, "text/x-python");
      });
    }
    if (cEls.openRollbackBtn) cEls.openRollbackBtn.addEventListener("click", openRollbackDialog);
    if (cEls.stripRollbackBtn) cEls.stripRollbackBtn.addEventListener("click", openRollbackDialog);
    if (cEls.rbDryRunBtn) cEls.rbDryRunBtn.addEventListener("click", previewReleaseRollback);

    setCubeTransform();
    render72Selection();
  }

  initConsole();
})();
