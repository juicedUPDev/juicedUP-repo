/* HustleHack 138-Card Database & Stack Engine client controller */
(() => {
  const state = {
    cards: [],
    filtered: [],
    loadoutIds: [],
    activeBlock: "",
    activeCard: null,
  };

  const els = {
    grid: document.getElementById("cards-grid"),
    resultsCount: document.getElementById("results-count"),
    searchInput: document.getElementById("card-search-input"),
    rarityFilter: document.getElementById("rarity-filter"),
    seriesFilter: document.getElementById("series-filter"),
    periodFilter: document.getElementById("period-filter"),
    blockPills: document.querySelectorAll(".block-pills .pill"),
    resetFiltersBtn: document.getElementById("reset-filters-btn"),
    syncNowBtn: document.getElementById("sync-now-btn"),
    syncStatusText: document.getElementById("sync-status-text"),
    exportJsonBtn: document.getElementById("export-json-btn"),
    themeToggleBtn: document.getElementById("theme-toggle-btn"),
    statTotalCards: document.getElementById("stat-total-cards"),
    statBlocksCount: document.getElementById("stat-blocks-count"),
    statSeriesCount: document.getElementById("stat-series-count"),
    statRarePlus: document.getElementById("stat-rare-plus"),
    statDigest: document.getElementById("stat-digest"),
    sheetSourceLink: document.getElementById("sheet-source-link"),
    presetButtons: document.getElementById("preset-buttons"),
    loadoutCount: document.getElementById("loadout-count"),
    loadoutSlots: document.getElementById("loadout-slots"),
    synergyMultiplier: document.getElementById("synergy-multiplier"),
    synergyTier: document.getElementById("synergy-tier"),
    synergyBreakdown: document.getElementById("synergy-breakdown"),
    clearLoadoutBtn: document.getElementById("clear-loadout-btn"),
    dialog: document.getElementById("card-detail-dialog"),
    dialogMeta: document.getElementById("dialog-card-meta"),
    dialogTitle: document.getElementById("dialog-card-title"),
    dialogBody: document.getElementById("dialog-card-body"),
    dialogStackBtn: document.getElementById("dialog-stack-btn"),
    dialogCloseBtn: document.getElementById("dialog-close-btn"),
    dialogDismissBtn: document.getElementById("dialog-dismiss-btn"),
  };

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  /* Theme toggle with system preference awareness */
  function initTheme() {
    const saved = localStorage.getItem("hh_theme");
    if (saved === "dark" || saved === "light") {
      document.documentElement.setAttribute("data-theme", saved);
    }
    els.themeToggleBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      const isDark = current ? current === "dark" : prefersDark;
      const next = isDark ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("hh_theme", next);
    });
  }

  /* Native <dialog> light-dismiss fallback for browsers without closedBy */
  function initDialogFallback() {
    const dialog = els.dialog;
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dialog.addEventListener("click", (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const inside =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!inside) dialog.close();
      });
    }
    els.dialogCloseBtn.addEventListener("click", () => dialog.close());
    els.dialogDismissBtn.addEventListener("click", () => dialog.close());
    els.dialogStackBtn.addEventListener("click", () => {
      if (state.activeCard) {
        toggleLoadoutCard(state.activeCard.card_id);
        updateDialogStackButton();
      }
    });
  }

  function updateDialogStackButton() {
    if (!state.activeCard) return;
    const stacked = state.loadoutIds.includes(state.activeCard.card_id);
    els.dialogStackBtn.textContent = stacked ? "Remove from Loadout" : "+ Add to Loadout";
  }

  async function loadStats() {
    const res = await fetch("/api/cards/stats");
    const stats = await res.json();
    els.statTotalCards.textContent = stats.total_cards || 0;
    const blocks = stats.aggregations?.blocks || {};
    const series = stats.aggregations?.series || {};
    const rarities = stats.aggregations?.rarities || {};
    els.statBlocksCount.textContent = Object.keys(blocks).length;
    els.statSeriesCount.textContent = Object.keys(series).length;
    const rarePlus =
      (rarities["RARE"] || 0) +
      (rarities["SECRET JUICE EDITION"] || 0) +
      (rarities["LEGENDARY"] || 0) +
      (rarities["CAPSTONE"] || 0);
    els.statRarePlus.textContent = rarePlus;
    els.statDigest.textContent = `SHA-256: ${(stats.bundle_sha256 || "").slice(0, 14)}…`;
    if (stats.spreadsheet_url) {
      els.sheetSourceLink.href = stats.spreadsheet_url;
      els.sheetSourceLink.hidden = false;
    } else if (els.sheetSourceLink) {
      els.sheetSourceLink.hidden = true;
    }
    els.syncStatusText.textContent = `Synced ${stats.total_cards} cards from Google Sheets · Last sync: ${stats.synced_at || "just now"}`;
  }

  async function loadPresets() {
    const res = await fetch("/api/cards/presets");
    const data = await res.json();
    els.presetButtons.innerHTML = "";
    (data.presets || []).forEach((preset) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn-sm";
      btn.textContent = `${preset.name} (${preset.compound_multiplier.toFixed(2)}x)`;
      btn.title = preset.description;
      btn.addEventListener("click", () => {
        state.loadoutIds = preset.card_ids.slice(0, 5);
        recalculateLoadout();
        renderCards();
      });
      els.presetButtons.appendChild(btn);
    });
  }

  async function fetchCards() {
    const params = new URLSearchParams();
    const q = els.searchInput.value.trim();
    const rarity = els.rarityFilter.value;
    const series = els.seriesFilter.value;
    const period = els.periodFilter.value;

    if (q) params.set("q", q);
    if (state.activeBlock) params.set("block", state.activeBlock);
    if (rarity) params.set("rarity", rarity);
    if (series) params.set("series", series);
    if (period) params.set("period", period);
    params.set("limit", "150");

    const res = await fetch(`/api/cards?${params.toString()}`);
    const data = await res.json();
    state.filtered = data.cards || [];
    if (!q && !state.activeBlock && !rarity && !series && !period) {
      state.cards = state.filtered;
    }
    renderCards();
  }

  function renderCards() {
    els.resultsCount.textContent = `Showing ${state.filtered.length} card${state.filtered.length === 1 ? "" : "s"}`;
    if (!state.filtered.length) {
      els.grid.innerHTML = `<div class="detail-block">No cards match the current filters. Try clearing your search or block selection.</div>`;
      return;
    }

    els.grid.innerHTML = state.filtered
      .map((card) => {
        const inLoadout = state.loadoutIds.includes(card.card_id);
        return `
          <article class="hh-card ${inLoadout ? "in-loadout" : ""}" data-block="${escapeHtml(card.block)}" data-card-id="${escapeHtml(card.card_id)}">
            <div>
              <div class="card-top">
                <span class="card-id-badge">${escapeHtml(card.card_id)} · ${escapeHtml(card.elemental_symbol)}</span>
                <span class="rarity-tag">${escapeHtml(card.rarity_tier)} · ${Number(card.rarity_multiplier).toFixed(2)}x</span>
              </div>
              <h3 class="card-title">${escapeHtml(card.card_name)}</h3>
              <p class="card-mission">${escapeHtml(card.mission)}</p>
              <div class="card-quickwin">
                <strong>24-Hour Quick Win</strong>
                ${escapeHtml(card.quick_win)}
              </div>
            </div>
            <div class="card-footer">
              <span class="card-coords">S${escapeHtml(card.series)} · P${escapeHtml(card.period)}·G${escapeHtml(card.group)}</span>
              <div class="card-actions">
                <button type="button" class="btn btn-sm" data-action="inspect" data-id="${escapeHtml(card.card_id)}">Inspect</button>
                <button type="button" class="btn btn-sm ${inLoadout ? "btn-primary" : ""}" data-action="stack" data-id="${escapeHtml(card.card_id)}">
                  ${inLoadout ? "Stacked ✓" : "+ Stack"}
                </button>
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  async function openCardDetail(cardId) {
    const res = await fetch(`/api/cards/${encodeURIComponent(cardId)}`);
    if (!res.ok) return;
    const card = await res.json();
    state.activeCard = card;

    els.dialogMeta.textContent = `${card.card_id} · ${card.unified_index} · ${card.block_label} · ${card.rarity_display}`;
    els.dialogTitle.textContent = card.card_name;

    const pairingsHtml = (card.recommended_pairings || [])
      .map(
        (p) =>
          `<button type="button" class="btn btn-sm" data-pairing-id="${escapeHtml(p.card_id)}">${escapeHtml(p.card_id)} · ${escapeHtml(p.card_name)}</button>`
      )
      .join("");

    els.dialogBody.innerHTML = `
      <div class="detail-block">
        <h3>Operational Mission</h3>
        <p>${escapeHtml(card.mission)}</p>
      </div>
      <div class="detail-block">
        <h3>24-Hour Quick Win Protocol</h3>
        <p>${escapeHtml(card.quick_win)}</p>
      </div>
      <div class="detail-block">
        <h3>Success Metric</h3>
        <p>${escapeHtml(card.success_metric)}</p>
      </div>
      <div class="detail-block">
        <h3>Taxonomy Metadata</h3>
        <p class="mono">Series: ${escapeHtml(card.series_label)} | Period ${escapeHtml(card.period)} · Group ${escapeHtml(card.group)} | Category: ${escapeHtml(card.category)}${card.linked_skill ? ` | Skill: ${escapeHtml(card.linked_skill)}` : ""}</p>
      </div>
      <div class="detail-block">
        <h3>Recommended Synergy Pairings</h3>
        <div class="pairings-list">${pairingsHtml}</div>
      </div>
    `;

    els.dialogBody.querySelectorAll("[data-pairing-id]").forEach((btn) => {
      btn.addEventListener("click", () => openCardDetail(btn.dataset.pairingId));
    });

    updateDialogStackButton();
    if (!els.dialog.open) {
      els.dialog.showModal();
    }
  }

  function toggleLoadoutCard(cardId) {
    const idx = state.loadoutIds.indexOf(cardId);
    if (idx >= 0) {
      state.loadoutIds.splice(idx, 1);
    } else {
      if (state.loadoutIds.length >= 5) {
        els.syncStatusText.textContent = "Loadout is full (max 5 cards). Remove one to add another.";
        return;
      }
      state.loadoutIds.push(cardId);
    }
    recalculateLoadout();
    renderCards();
  }

  async function recalculateLoadout() {
    els.loadoutCount.textContent = `${state.loadoutIds.length} / 5`;

    if (!state.loadoutIds.length) {
      els.loadoutSlots.innerHTML = `<div class="slot-empty">No cards stacked yet — click "+ Stack" on any card or pick a preset above.</div>`;
      els.synergyMultiplier.textContent = "1.00x";
      els.synergyTier.textContent = "Standard Tier";
      els.synergyBreakdown.textContent = "Base 1.00x · Diversity +0.00";
      return;
    }

    const res = await fetch("/api/cards/loadout/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ card_ids: state.loadoutIds }),
    });
    const data = await res.json();

    els.loadoutSlots.innerHTML = (data.cards || [])
      .map(
        (c) => `
          <span class="slot-chip">
            <span class="mono">${escapeHtml(c.card_id)}</span>
            <span>${escapeHtml(c.card_name)}</span>
            <button type="button" aria-label="Remove ${escapeHtml(c.card_id)}" data-remove-id="${escapeHtml(c.card_id)}">×</button>
          </span>
        `
      )
      .join("");

    els.loadoutSlots.querySelectorAll("[data-remove-id]").forEach((btn) => {
      btn.addEventListener("click", () => toggleLoadoutCard(btn.dataset.removeId));
    });

    els.synergyMultiplier.textContent = `${Number(data.compound_multiplier).toFixed(2)}x`;
    els.synergyTier.textContent = data.tier || "Standard Tier";
    els.synergyBreakdown.textContent = `Base ${Number(data.base_multiplier).toFixed(2)}x · Diversity +${Number(data.block_diversity_bonus).toFixed(2)} · Apex +${Number(data.apex_bonus || 0).toFixed(2)}`;
  }

  async function triggerLiveSync() {
    els.syncNowBtn.disabled = true;
    els.syncNowBtn.textContent = "Syncing Sheet…";
    els.syncStatusText.textContent = "Pulling latest Periodic Table of Hustle from Google Sheets…";
    try {
      const res = await fetch("/api/cards/sync", { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Sync failed");
      }
      await Promise.all([loadStats(), fetchCards(), loadPresets()]);
      els.syncStatusText.textContent = `Live sync complete: ${data.card_count} cards verified (${data.changed ? "updated" : "up to date"}) at ${data.last_synced_at}`;
    } catch (err) {
      els.syncStatusText.textContent = `Sync error: ${err.message}`;
    } finally {
      els.syncNowBtn.disabled = false;
      els.syncNowBtn.textContent = "Sync from Google Sheets";
    }
  }

  function exportFilteredJson() {
    const blob = new Blob([JSON.stringify(state.filtered, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `hustlehack_cards_${state.filtered.length}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function bindEvents() {
    let searchTimer = null;
    els.searchInput.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(fetchCards, 140);
    });
    els.rarityFilter.addEventListener("change", fetchCards);
    els.seriesFilter.addEventListener("change", fetchCards);
    els.periodFilter.addEventListener("change", fetchCards);

    els.blockPills.forEach((pill) => {
      pill.addEventListener("click", () => {
        els.blockPills.forEach((p) => p.classList.remove("active"));
        pill.classList.add("active");
        state.activeBlock = pill.dataset.block || "";
        fetchCards();
      });
    });

    els.resetFiltersBtn.addEventListener("click", () => {
      els.searchInput.value = "";
      els.rarityFilter.value = "";
      els.seriesFilter.value = "";
      els.periodFilter.value = "";
      state.activeBlock = "";
      els.blockPills.forEach((p) => p.classList.toggle("active", !p.dataset.block));
      fetchCards();
    });

    els.clearLoadoutBtn.addEventListener("click", () => {
      state.loadoutIds = [];
      recalculateLoadout();
      renderCards();
    });

    els.syncNowBtn.addEventListener("click", triggerLiveSync);
    els.exportJsonBtn.addEventListener("click", exportFilteredJson);

    els.grid.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-action]");
      if (!btn) return;
      const action = btn.dataset.action;
      const cardId = btn.dataset.id;
      if (action === "inspect") {
        openCardDetail(cardId);
      } else if (action === "stack") {
        toggleLoadoutCard(cardId);
      }
    });
  }

  async function init() {
    initTheme();
    initDialogFallback();
    bindEvents();
    const urlParams = new URLSearchParams(window.location.search);
    const qParam = urlParams.get("q")?.trim();
    if (qParam) {
      state.q = qParam;
      if (els.searchInput) els.searchInput.value = qParam;
    }
    const loadoutParam = urlParams.get("loadout");
    if (loadoutParam) {
      state.loadoutIds = loadoutParam
        .split(",")
        .map((id) => id.trim().toUpperCase())
        .filter((id) => /^HH\d+$/i.test(id))
        .slice(0, 5);
    }
    await Promise.all([loadStats(), loadPresets(), fetchCards()]);
    if (state.loadoutIds.length) {
      await recalculateLoadout();
      renderCards();
    }
  }

  init();
})();
