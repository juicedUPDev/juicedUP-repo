/* ejesse.com — Interactive Master Prompt Library Explorer & Live Renderer */

(() => {
  const state = {
    query: "",
    category: "",
    ecosystem: "",
    offset: 0,
    limit: 36,
    total: 0,
    prompts: [],
    activePrompt: null,
    renderedText: "",
    showingRaw: false,
  };

  const els = {
    search: document.getElementById("prompt-search-input"),
    ecosystem: document.getElementById("ecosystem-filter"),
    categoryStrip: document.getElementById("category-strip"),
    resultsSummary: document.getElementById("results-summary"),
    grid: document.getElementById("prompt-grid"),
    loadMoreBtn: document.getElementById("load-more-btn"),
    statPrompts: document.getElementById("stat-prompts"),
    statVars: document.getElementById("stat-vars"),
    statEvals: document.getElementById("stat-evals"),
    statQuality: document.getElementById("stat-quality"),
    statDigest: document.getElementById("stat-digest"),
    themeToggle: document.getElementById("theme-toggle-btn"),
    modalBackdrop: document.getElementById("prompt-modal-backdrop"),
    modalClose: document.getElementById("modal-close-btn"),
    modalTitle: document.getElementById("modal-title"),
    modalMeta: document.getElementById("modal-meta"),
    modalDesc: document.getElementById("modal-desc"),
    varForm: document.getElementById("var-form-fields"),
    fillExamplesBtn: document.getElementById("fill-examples-btn"),
    renderBtn: document.getElementById("render-prompt-btn"),
    toggleRawBtn: document.getElementById("toggle-raw-btn"),
    copyBtn: document.getElementById("copy-prompt-btn"),
    templateOutput: document.getElementById("template-output"),
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function initTheme() {
    const saved = localStorage.getItem("ejesse_theme");
    if (saved === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
    }
    els.themeToggle?.addEventListener("click", () => {
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      if (isDark) {
        document.documentElement.removeAttribute("data-theme");
        localStorage.setItem("ejesse_theme", "light");
      } else {
        document.documentElement.setAttribute("data-theme", "dark");
        localStorage.setItem("ejesse_theme", "dark");
      }
    });
  }

  async function loadStats() {
    try {
      const res = await fetch("/api/prompts/stats");
      if (!res.ok) return;
      const data = await res.json();
      els.statPrompts.textContent = data.total_prompts.toLocaleString();
      els.statVars.textContent = data.total_variables.toLocaleString();
      els.statEvals.textContent = data.total_evals.toLocaleString();
      els.statQuality.textContent = `${Number(data.avg_quality_score).toFixed(1)}/100`;
      const sha = data.bundle_sha256 ? data.bundle_sha256.slice(0, 12) : "verified";
      els.statDigest.textContent = `SHA-256 ${sha} · ${data.catalog_status}`;

      renderCategoryChips(data.categories, data.total_prompts);
    } catch (err) {
      console.error("Failed to load stats:", err);
    }
  }

  function renderCategoryChips(categories, total) {
    const entries = [["", total], ...Object.entries(categories)];
    els.categoryStrip.innerHTML = entries
      .map(([name, count]) => {
        const label = name || "All Categories";
        const active = state.category === name ? "active" : "";
        return `<button type="button" class="chip ${active}" data-category="${escapeHtml(name)}">${escapeHtml(label)} <span class="chip-count">${count}</span></button>`;
      })
      .join("");

    els.categoryStrip.querySelectorAll(".chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.category = btn.getAttribute("data-category") || "";
        state.offset = 0;
        els.categoryStrip.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
        btn.classList.add("active");
        fetchPrompts(false);
      });
    });
  }

  async function fetchPrompts(append = false) {
    const params = new URLSearchParams({
      limit: String(state.limit),
      offset: String(state.offset),
    });
    if (state.query) params.set("q", state.query);
    if (state.category) params.set("category", state.category);
    if (state.ecosystem) params.set("ecosystem", state.ecosystem);

    try {
      const res = await fetch(`/api/prompts/?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.total = data.total;
      state.prompts = append ? [...state.prompts, ...data.prompts] : data.prompts;
      renderGrid();
      els.loadMoreBtn.style.display = data.has_more ? "inline-flex" : "none";
      els.resultsSummary.textContent = `Showing ${state.prompts.length} of ${state.total} canonical prompts`;
    } catch (err) {
      els.resultsSummary.textContent = "Unable to load prompt catalog.";
      console.error(err);
    }
  }

  function renderGrid() {
    if (!state.prompts.length) {
      els.grid.innerHTML = `<div style="grid-column:1/-1;padding:36px;text-align:center;color:var(--ink-muted);border:1px dashed var(--border);border-radius:10px;">No prompts matched your current filters. Try clearing the search query or switching category.</div>`;
      return;
    }

    els.grid.innerHTML = state.prompts
      .map((p) => {
        const ecos = (p.ecosystems || [])
          .slice(0, 3)
          .map((e) => `<span class="eco-tag">${escapeHtml(e)}</span>`)
          .join("");
        return `
          <button type="button" class="prompt-card" data-prompt-id="${escapeHtml(p.id)}">
            <div>
              <div class="card-top">
                <span class="cat-badge">${escapeHtml(p.category)}</span>
                <span class="quality-pill">Q ${escapeHtml(p.quality_score)}/100 · v${escapeHtml(p.version)}</span>
              </div>
              <h3 class="card-title">${escapeHtml(p.title)}</h3>
              <div class="card-id">${escapeHtml(p.id)}</div>
              <p class="card-desc">${escapeHtml(p.description)}</p>
            </div>
            <div class="card-footer">
              <div class="eco-list">${ecos}</div>
              <span>${p.variable_count} vars</span>
            </div>
          </button>
        `;
      })
      .join("");

    els.grid.querySelectorAll(".prompt-card").forEach((card) => {
      card.addEventListener("click", () => {
        const id = card.getAttribute("data-prompt-id");
        if (id) openPromptModal(id);
      });
    });
  }

  async function openPromptModal(promptId) {
    try {
      const res = await fetch(`/api/prompts/${encodeURIComponent(promptId)}`);
      if (!res.ok) return;
      const prompt = await res.json();
      state.activePrompt = prompt;
      state.showingRaw = false;
      state.renderedText = prompt.template || "";

      els.modalTitle.textContent = prompt.title;
      els.modalMeta.textContent = `${prompt.id} · ${prompt.category} · v${prompt.version} · Quality ${prompt.quality_score}/100`;
      els.modalDesc.textContent = prompt.description || "";

      const vars = prompt.variables || [];
      if (!vars.length) {
        els.varForm.innerHTML = `<p class="var-help">This prompt has no dynamic variables.</p>`;
      } else {
        els.varForm.innerHTML = vars
          .map(
            (v) => `
          <div class="var-field">
            <label for="var-${escapeHtml(v.name)}">
              <span>{{${escapeHtml(v.name)}}}</span>
              <span class="var-req">${v.required ? "required" : "optional"}</span>
            </label>
            <p class="var-help">${escapeHtml(v.description || "")}</p>
            <input
              id="var-${escapeHtml(v.name)}"
              class="var-input"
              data-var-name="${escapeHtml(v.name)}"
              value="${escapeHtml(v.default ?? "")}"
              placeholder="${escapeHtml(v.example || "")}"
            />
          </div>
        `
          )
          .join("");
      }

      els.templateOutput.textContent = prompt.template || "";
      els.toggleRawBtn.textContent = "Show Raw";
      els.modalBackdrop.classList.add("open");
      els.modalBackdrop.setAttribute("aria-hidden", "false");
    } catch (err) {
      console.error("Failed to open prompt:", err);
    }
  }

  function closeModal() {
    els.modalBackdrop.classList.remove("open");
    els.modalBackdrop.setAttribute("aria-hidden", "true");
  }

  function collectVariables() {
    const values = {};
    els.varForm.querySelectorAll(".var-input").forEach((input) => {
      const name = input.getAttribute("data-var-name");
      if (name && input.value.trim() !== "") {
        values[name] = input.value;
      }
    });
    return values;
  }

  async function renderActivePrompt(useExamples = false) {
    if (!state.activePrompt) return;
    const variables = collectVariables();
    try {
      const res = await fetch(
        `/api/prompts/${encodeURIComponent(state.activePrompt.id)}/render`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            variables,
            use_examples_as_fallback: useExamples,
          }),
        }
      );
      if (!res.ok) return;
      const data = await res.json();
      state.renderedText = data.rendered;
      state.showingRaw = false;
      els.templateOutput.textContent = data.rendered;
      els.toggleRawBtn.textContent = "Show Raw";
    } catch (err) {
      console.error("Render error:", err);
    }
  }

  function fillExampleValues() {
    if (!state.activePrompt) return;
    const specs = state.activePrompt.variables || [];
    specs.forEach((v) => {
      const input = els.varForm.querySelector(`[data-var-name="${CSS.escape(v.name)}"]`);
      if (input) {
        input.value = v.example || v.default || "";
      }
    });
    renderActivePrompt(true);
  }

  function bindEvents() {
    let searchTimer = null;
    els.search?.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.query = els.search.value.trim();
        state.offset = 0;
        fetchPrompts(false);
      }, 180);
    });

    els.ecosystem?.addEventListener("change", () => {
      state.ecosystem = els.ecosystem.value;
      state.offset = 0;
      fetchPrompts(false);
    });

    els.loadMoreBtn?.addEventListener("click", () => {
      state.offset += state.limit;
      fetchPrompts(true);
    });

    els.modalClose?.addEventListener("click", closeModal);
    els.modalBackdrop?.addEventListener("click", (e) => {
      if (e.target === els.modalBackdrop) closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeModal();
    });

    els.fillExamplesBtn?.addEventListener("click", fillExampleValues);
    els.renderBtn?.addEventListener("click", () => renderActivePrompt(false));
    els.toggleRawBtn?.addEventListener("click", () => {
      if (!state.activePrompt) return;
      state.showingRaw = !state.showingRaw;
      els.templateOutput.textContent = state.showingRaw
        ? state.activePrompt.template
        : state.renderedText;
      els.toggleRawBtn.textContent = state.showingRaw ? "Show Rendered" : "Show Raw";
    });

    els.copyBtn?.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(els.templateOutput.textContent || "");
        const orig = els.copyBtn.textContent;
        els.copyBtn.textContent = "Copied";
        setTimeout(() => {
          els.copyBtn.textContent = orig;
        }, 1400);
      } catch (err) {
        console.error("Clipboard copy failed:", err);
      }
    });
  }

  initTheme();
  bindEvents();
  loadStats();
  fetchPrompts(false);
})();
