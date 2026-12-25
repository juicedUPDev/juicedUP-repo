(() => {
  const THEME_STORAGE_KEY = "color-scheme";
  const LEGACY_THEME_KEY = "ejesse_theme";
  const darkMediaQuery = window.matchMedia("(prefers-color-scheme: dark)");

  const state = {
    query: "",
    category: "",
    ecosystem: "",
    offset: 0,
    limit: 36,
    total: 0,
    prompts: [],
     activePrompt: null,
    escalatedPromptId: "",
    showingRaw: false,
    renderedText: "",
  };

  const els = {
    themeToggle: document.getElementById("theme-toggle-btn"),
    colorSchemeMeta: document.querySelector('meta[name="color-scheme"]'),
    statPrompts: document.getElementById("stat-prompts"),
    statVars: document.getElementById("stat-vars"),
    statEvals: document.getElementById("stat-evals"),
    statQuality: document.getElementById("stat-quality"),
    statDigest: document.getElementById("stat-digest"),
    search: document.getElementById("prompt-search-input"),
    ecosystem: document.getElementById("ecosystem-filter"),
    categoryStrip: document.getElementById("category-strip"),
    resultsSummary: document.getElementById("results-summary"),
    grid: document.getElementById("prompt-grid"),
    loadMoreBtn: document.getElementById("load-more-btn"),
    modal: document.getElementById("prompt-modal"),
    modalClose: document.getElementById("modal-close-btn"),
    copyLinkBtn: document.getElementById("copy-link-btn"),
    modalTitle: document.getElementById("modal-title"),
    modalMeta: document.getElementById("modal-meta"),
    modalDesc: document.getElementById("modal-desc"),
    varForm: document.getElementById("var-form-fields"),
    fillExamplesBtn: document.getElementById("fill-examples-btn"),
    renderBtn: document.getElementById("render-prompt-btn"),
    escalateConsultBtn: document.getElementById("escalate-consult-btn"),
    toggleRawBtn: document.getElementById("toggle-raw-btn"),
    downloadMdBtn: document.getElementById("download-md-btn"),
    copyBtn: document.getElementById("copy-prompt-btn"),
    outputMetrics: document.getElementById("output-metrics"),
    templateOutput: document.getElementById("template-output"),
    toast: document.getElementById("status-toast"),
    copyCurlBtn: document.getElementById("copy-curl-btn"),
    quickstartCurlCode: document.getElementById("quickstart-curl-code"),
    consultForm: document.getElementById("consult-form"),
    consultTopic: document.getElementById("consult-topic"),
    consultEmail: document.getElementById("consult-email"),
    consultOrg: document.getElementById("consult-org"),
    consultQuery: document.getElementById("consult-query"),
    consultSubmitBtn: document.getElementById("consult-submit-btn"),
    consultAnnouncer: document.getElementById("consult-form-announcer"),
    consultResult: document.getElementById("consult-result"),
  };

  const supportsUserPseudo =
    typeof CSS !== "undefined" &&
    typeof CSS.supports === "function" &&
    CSS.supports("selector(:user-invalid)");

  let toastTimer = null;

  function showToast(message) {
    if (!els.toast) return;
    els.toast.textContent = message;
    els.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      els.toast.hidden = true;
    }, 2200);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function getCustomValidationMessage(input) {
    if (input.validity.valueMissing) {
      return "Please describe your project scope or bottleneck.";
    }
    if (input.validity.typeMismatch && input.type === "email") {
      return "Please enter a valid work email address (e.g., you@company.com).";
    }
    if (input.validity.tooShort) {
      return `Please enter at least ${input.minLength} characters.`;
    }
    return input.validationMessage || "Please check this field.";
  }

  function syncFieldError(input) {
    if (!input) return true;
    const errorId = input.dataset?.error;
    const hintId = input.dataset?.hint;
    const errorEl = errorId ? document.getElementById(errorId) : null;
    const isValid = input.validity.valid;

    if (!isValid) {
      if (errorEl) errorEl.textContent = getCustomValidationMessage(input);
      input.setAttribute("aria-invalid", "true");
      const ids = [hintId, errorId].filter(Boolean).join(" ");
      if (ids) input.setAttribute("aria-describedby", ids);
      if (!supportsUserPseudo) {
        input.classList.add("user-invalid-fallback");
        input.classList.remove("user-valid-fallback");
      }
      return false;
    }

    if (errorEl) errorEl.textContent = "";
    input.removeAttribute("aria-invalid");
    if (hintId) input.setAttribute("aria-describedby", hintId);
    else input.removeAttribute("aria-describedby");
    if (!supportsUserPseudo && input.value.trim() !== "") {
      input.classList.remove("user-invalid-fallback");
      input.classList.add("user-valid-fallback");
    }
    return true;
  }

  function initPostInteractionValidation() {
    [els.consultEmail, els.consultQuery].forEach((input) => {
      if (!input) return;
      input.addEventListener("blur", () => {
        if (input.required || input.value.trim() !== "") {
          syncFieldError(input);
        }
      });
      input.addEventListener("input", () => {
        if (input.hasAttribute("aria-invalid")) {
          syncFieldError(input);
        }
      });
    });
  }

  function escalateActivePromptToConsult() {
    const prompt = state.activePrompt;
    if (!prompt) return;
    state.escalatedPromptId = prompt.id;
    closeModal();

    if (els.consultTopic) {
      const cat = (prompt.category || "").toLowerCase();
      if (cat.includes("security") || cat.includes("govern")) {
        els.consultTopic.value = "Security & Governance";
      } else if (cat.includes("coding") || cat.includes("arch")) {
        els.consultTopic.value = "System Architecture";
      } else {
        els.consultTopic.value = "Prompt Engineering";
      }
    }
    if (els.consultQuery) {
      els.consultQuery.value =
        `Deploy governed workflow [${prompt.id}] "${prompt.title}" into our production stack ` +
        `with automated evaluation gates and Gemini 4 / Antigravity SDK integration.`;
      syncFieldError(els.consultQuery);
    }

    const consultSection = document.getElementById("consult");
    consultSection?.scrollIntoView({ behavior: "smooth", block: "start" });
    setTimeout(() => {
      (els.consultEmail || els.consultQuery)?.focus();
    }, 160);
    showToast(`Pre-filled consultation brief from ${prompt.id}.`);
  }

  function readStoredScheme() {
    try {
      const value =
        localStorage.getItem(THEME_STORAGE_KEY) ||
        localStorage.getItem(LEGACY_THEME_KEY);
      if (value === "light" || value === "dark") return value;
    } catch (_) {
      // Storage blocked; continue without persistence
    }
    return null;
  }

  function writeStoredScheme(scheme) {
    try {
      localStorage.removeItem(LEGACY_THEME_KEY);
      if (scheme === "light" || scheme === "dark") {
        localStorage.setItem(THEME_STORAGE_KEY, scheme);
      } else {
        localStorage.removeItem(THEME_STORAGE_KEY);
      }
    } catch (_) {
      // Storage blocked; theme still applies via meta element
    }
  }

  function getSystemScheme() {
    return darkMediaQuery.matches ? "dark" : "light";
  }

  function getRenderedScheme() {
    const metaVal = els.colorSchemeMeta?.getAttribute("content");
    if (metaVal === "light" || metaVal === "dark") return metaVal;
    return getSystemScheme();
  }

  function syncThemeUI() {
    if (!els.themeToggle) return;
    const rendered = getRenderedScheme();
    const next = rendered === "dark" ? "light" : "dark";
    els.themeToggle.textContent = next === "dark" ? "Dark Mode" : "Light Mode";
    els.themeToggle.setAttribute("aria-label", `Switch to ${next} theme`);
  }

  function applyColorScheme(stored) {
    if (els.colorSchemeMeta) {
      els.colorSchemeMeta.setAttribute(
        "content",
        stored === "light" || stored === "dark" ? stored : "light dark"
      );
    }
    syncThemeUI();
  }

  function initTheme() {
    applyColorScheme(readStoredScheme());

    els.themeToggle?.addEventListener("click", () => {
      const target = getRenderedScheme() === "dark" ? "light" : "dark";
      const nextStored = target === getSystemScheme() ? null : target;
      writeStoredScheme(nextStored);
      applyColorScheme(nextStored);
    });

    darkMediaQuery.addEventListener("change", () => {
      syncThemeUI();
    });

    window.addEventListener("storage", (e) => {
      if (e.key === THEME_STORAGE_KEY || e.key === null) {
        applyColorScheme(readStoredScheme());
      }
    });
  }

  function syncUrlState(promptId = undefined) {
    const params = new URLSearchParams(window.location.search);
    if (state.query) params.set("q", state.query);
    else params.delete("q");

    if (state.category) params.set("category", state.category);
    else params.delete("category");

    if (state.ecosystem) params.set("ecosystem", state.ecosystem);
    else params.delete("ecosystem");

    if (promptId !== undefined) {
      if (promptId) params.set("prompt", promptId);
      else params.delete("prompt");
    }

    const qs = params.toString();
    const nextUrl = `${window.location.pathname}${qs ? `?${qs}` : ""}${window.location.hash}`;
    window.history.replaceState(null, "", nextUrl);
  }

  function hydrateFromUrl() {
    const params = new URLSearchParams(window.location.search);
    state.query = params.get("q")?.trim() || "";
    state.category = params.get("category") || "";
    state.ecosystem = params.get("ecosystem") || "";
    if (els.search) els.search.value = state.query;
    if (els.ecosystem) els.ecosystem.value = state.ecosystem;
    return params.get("prompt") || "";
  }

  function updateOutputMetrics(text) {
    if (!els.outputMetrics) return;
    const chars = (text || "").length;
    const approxTokens = Math.max(1, Math.round(chars / 4));
    els.outputMetrics.textContent = `${chars.toLocaleString()} chars · ~${approxTokens.toLocaleString()} tokens`;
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
        const isActive = state.category === name;
        return `<button type="button" class="chip ${isActive ? "active" : ""}" aria-pressed="${isActive}" data-category="${escapeHtml(name)}">${escapeHtml(label)} <span class="chip-count">${count}</span></button>`;
      })
      .join("");

    els.categoryStrip.querySelectorAll(".chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.category = btn.getAttribute("data-category") || "";
        state.offset = 0;
        els.categoryStrip.querySelectorAll(".chip").forEach((c) => {
          c.classList.remove("active");
          c.setAttribute("aria-pressed", "false");
        });
        btn.classList.add("active");
        btn.setAttribute("aria-pressed", "true");
        syncUrlState();
        fetchPrompts(false);
      });
    });
  }

  function buildCardMarkup(p) {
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
      const incoming = data.prompts || [];
      state.prompts = append ? [...state.prompts, ...incoming] : incoming;

      if (append) {
        appendGridCards(incoming);
      } else {
        renderGrid();
      }

      if (els.loadMoreBtn) {
        els.loadMoreBtn.hidden = !data.has_more;
      }
      els.resultsSummary.textContent = `Showing ${state.prompts.length} of ${state.total} canonical prompts`;
    } catch (err) {
      els.resultsSummary.textContent = "Unable to load prompt catalog.";
      console.error(err);
    }
  }

  function renderGrid() {
    if (!state.prompts.length) {
      els.grid.innerHTML = `<div class="empty-state">No prompts matched your current filters. Try clearing the search query or switching category.</div>`;
      return;
    }
    els.grid.innerHTML = state.prompts.map(buildCardMarkup).join("");
  }

  function appendGridCards(items) {
    if (!items.length) return;
    els.grid.insertAdjacentHTML("beforeend", items.map(buildCardMarkup).join(""));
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
          .map((v, idx) => {
            const safeName = escapeHtml(v.name);
            const fieldId = `var-${safeName}-${idx}`;
            const helpId = `var-help-${safeName}-${idx}`;
            const hasHelp = Boolean(v.description);
            return `
              <div class="var-field">
                <label for="${fieldId}">
                  <span>{{${safeName}}}</span>
                  <span class="var-req">${v.required ? "required" : "optional"}</span>
                </label>
                ${hasHelp ? `<p id="${helpId}" class="var-help">${escapeHtml(v.description)}</p>` : ""}
                <textarea
                  id="${fieldId}"
                  class="var-input"
                  rows="2"
                  data-var-name="${safeName}"
                  ${hasHelp ? `aria-describedby="${helpId}"` : ""}
                  placeholder="${escapeHtml(v.example || "")}"
                >${escapeHtml(v.default ?? "")}</textarea>
              </div>
            `;
          })
          .join("");
      }

      els.templateOutput.textContent = state.renderedText;
      updateOutputMetrics(state.renderedText);
      els.toggleRawBtn.textContent = "Show Raw";
      syncUrlState(prompt.id);

      if (els.modal && !els.modal.open) {
        els.modal.showModal();
      }
      const firstInput = els.varForm.querySelector(".var-input");
      if (firstInput) firstInput.focus();
      else els.modalClose?.focus();
    } catch (err) {
      console.error("Failed to open prompt:", err);
      showToast("Failed to load prompt details.");
    }
  }

  function closeModal() {
    if (els.modal?.open) {
      els.modal.close();
    }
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
    if (!state.activePrompt) return null;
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
      if (!res.ok) return null;
      const data = await res.json();
      state.renderedText = data.rendered;
      state.showingRaw = false;
      els.templateOutput.textContent = data.rendered;
      updateOutputMetrics(data.rendered);
      els.toggleRawBtn.textContent = "Show Raw";
      return data.rendered;
    } catch (err) {
      console.error("Render error:", err);
      return null;
    }
  }

  function fillExampleValues() {
    if (!state.activePrompt) return;
    const specs = state.activePrompt.variables || [];
    specs.forEach((v) => {
      const input = els.varForm.querySelector(
        `[data-var-name="${CSS.escape(v.name)}"]`
      );
      if (input) {
        input.value = v.example || v.default || "";
      }
    });
    renderActivePrompt(true);
  }

  async function copyCurrentOutput() {
    try {
      await navigator.clipboard.writeText(els.templateOutput.textContent || "");
      const orig = els.copyBtn.textContent;
      els.copyBtn.textContent = "Copied";
      showToast("Copied prompt to clipboard.");
      setTimeout(() => {
        els.copyBtn.textContent = orig;
      }, 1400);
    } catch (err) {
      console.error("Clipboard copy failed:", err);
      showToast("Clipboard copy unavailable.");
    }
  }

  function downloadCurrentMarkdown() {
    if (!state.activePrompt) return;
    const text = els.templateOutput.textContent || "";
    const filename = `${state.activePrompt.id.replace(/[^a-z0-9._-]+/gi, "_")}.md`;
    const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    showToast(`Downloaded ${filename}`);
  }

  function setupDialogLightDismissFallback() {
    if (!els.modal || "closedBy" in HTMLDialogElement.prototype) return;
    const isOutside = (e) => {
      const r = els.modal.getBoundingClientRect();
      return (
        e.clientX < r.left ||
        e.clientX > r.right ||
        e.clientY < r.top ||
        e.clientY > r.bottom
      );
    };
    let pressedOutside = false;
    els.modal.addEventListener("pointerdown", (e) => {
      pressedOutside = isOutside(e);
    });
    els.modal.addEventListener("pointerup", (e) => {
      if (pressedOutside && isOutside(e)) {
        els.modal.close();
      }
    });
  }

  function bindEvents() {
    let searchTimer = null;
    els.search?.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.query = els.search.value.trim();
        state.offset = 0;
        syncUrlState();
        fetchPrompts(false);
      }, 180);
    });

    els.ecosystem?.addEventListener("change", () => {
      state.ecosystem = els.ecosystem.value;
      state.offset = 0;
      syncUrlState();
      fetchPrompts(false);
    });

    els.grid?.addEventListener("click", (e) => {
      const card = e.target.closest(".prompt-card");
      if (!card) return;
      const id = card.getAttribute("data-prompt-id");
      if (id) openPromptModal(id);
    });

    els.loadMoreBtn?.addEventListener("click", () => {
      state.offset += state.limit;
      fetchPrompts(true);
    });

    els.modalClose?.addEventListener("click", closeModal);
    els.modal?.addEventListener("close", () => {
      els.modal.returnValue = "";
      syncUrlState("");
    });
    setupDialogLightDismissFallback();

    els.copyLinkBtn?.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(window.location.href);
        showToast("Copied shareable prompt link.");
      } catch (err) {
        console.error("Failed to copy link:", err);
      }
    });

    els.fillExamplesBtn?.addEventListener("click", fillExampleValues);
    els.renderBtn?.addEventListener("click", () => renderActivePrompt(false));
    els.escalateConsultBtn?.addEventListener("click", escalateActivePromptToConsult);
    els.downloadMdBtn?.addEventListener("click", downloadCurrentMarkdown);

    els.toggleRawBtn?.addEventListener("click", () => {
      if (!state.activePrompt) return;
      state.showingRaw = !state.showingRaw;
      const nextText = state.showingRaw
        ? state.activePrompt.template
        : state.renderedText;
      els.templateOutput.textContent = nextText;
      updateOutputMetrics(nextText);
      els.toggleRawBtn.textContent = state.showingRaw
        ? "Show Rendered"
        : "Show Raw";
    });

    els.copyBtn?.addEventListener("click", copyCurrentOutput);

    els.modal?.addEventListener("keydown", async (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
        e.preventDefault();
        await renderActivePrompt(false);
        await copyCurrentOutput();
      }
    });

    els.copyCurlBtn?.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(
          els.quickstartCurlCode?.textContent || ""
        );
        showToast("Copied quickstart curl commands.");
      } catch (err) {
        console.error("Copy curl failed:", err);
        showToast("Clipboard copy unavailable.");
      }
    });

    els.consultForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const emailValid = els.consultEmail ? syncFieldError(els.consultEmail) : true;
      const queryValid = els.consultQuery ? syncFieldError(els.consultQuery) : true;
      const invalidFields = [els.consultEmail, els.consultQuery].filter(
        (el) => el && !el.validity.valid
      );

      if (!emailValid || !queryValid || invalidFields.length > 0) {
        if (els.consultAnnouncer) {
          els.consultAnnouncer.textContent = "";
          requestAnimationFrame(() => {
            els.consultAnnouncer.textContent = `Form submission failed. ${invalidFields.length} field${invalidFields.length === 1 ? "" : "s"} need attention.`;
          });
        }
        invalidFields[0]?.focus();
        return;
      }

      const topic = els.consultTopic?.value || "Prompt Engineering";
      const query = (els.consultQuery?.value || "").trim();
      const contactEmail = (els.consultEmail?.value || "").trim() || null;
      const organization = (els.consultOrg?.value || "").trim() || null;

      if (els.consultSubmitBtn) {
        els.consultSubmitBtn.disabled = true;
        els.consultSubmitBtn.textContent = "Routing intake...";
      }

      try {
        const res = await fetch("/api/v1/consultations", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            topic,
            query,
            contact_email: contactEmail,
            organization,
            source_prompt_id: state.escalatedPromptId || null,
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || `HTTP ${res.status}`);
        }
        if (els.consultResult) {
          els.consultResult.hidden = false;
          els.consultResult.classList.remove("is-error");
          const recCards = Array.isArray(data.recommended_cards) ? data.recommended_cards : [];
          const loadout = data.recommended_loadout || null;
          const tierBadge = data.lead_tier
            ? `<span class="lead-tier-badge">${escapeHtml(data.lead_tier)} · Score ${escapeHtml(data.priority_score)} pts</span>`
            : "";
          const ctaLine = data.next_step_cta
            ? `<div class="consult-next-cta">${escapeHtml(data.next_step_cta)}</div>`
            : "";
          const cardsHtml = recCards.length
            ? `
              <div class="consult-cards">
                <div class="consult-cards-head">
                  <strong>Recommended HustleHack Card Stack</strong>
                  ${
                    loadout
                      ? `<span class="consult-synergy-pill">${Number(loadout.compound_multiplier).toFixed(2)}x · ${escapeHtml(loadout.tier || "")}</span>`
                      : ""
                  }
                </div>
                <div class="consult-cards-list">
                  ${recCards
                    .map(
                      (c) => `
                        <div class="consult-card-item">
                          <span class="consult-card-id">${escapeHtml(c.card_id)}</span>
                          <span class="consult-card-name">${escapeHtml(c.card_name)}</span>
                          <span class="consult-card-win">${escapeHtml(c.quick_win)}</span>
                        </div>
                      `
                    )
                    .join("")}
                </div>
                ${
                  loadout?.cards_url
                    ? `<a href="${escapeHtml(loadout.cards_url)}" class="btn btn-sm consult-loadout-link">Open Loadout in HustleHack 138-Card DB →</a>`
                    : ""
                }
              </div>
            `
            : "";
          els.consultResult.innerHTML = `
            <div class="consult-result-meta">
              <span>ID ${escapeHtml(data.id)} · ${escapeHtml(data.topic)} · mode: ${escapeHtml(data.mode || "reference")}</span>
              ${tierBadge}
            </div>
            <div>${escapeHtml(data.recommendation)}</div>
            ${ctaLine}
            ${cardsHtml}
          `;
        }
        showToast(`Consultation ${data.id} recorded.`);
      } catch (err) {
        if (els.consultResult) {
          els.consultResult.hidden = false;
          els.consultResult.classList.add("is-error");
          els.consultResult.textContent =
            "Unable to submit consultation right now. Please retry shortly.";
        }
        console.error("Consultation submit failed:", err);
      } finally {
        if (els.consultSubmitBtn) {
          els.consultSubmitBtn.disabled = false;
          els.consultSubmitBtn.textContent = "Run Intake & Get Recommendation";
        }
      }
    });

    document.addEventListener("keydown", (e) => {
      if (
        e.key === "/" &&
        !els.modal?.open &&
        !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)
      ) {
        e.preventDefault();
        els.search?.focus();
      }
    });
  }

  initTheme();
  initPostInteractionValidation();
  const initialPromptId = hydrateFromUrl();
  bindEvents();
  loadStats();
  fetchPrompts(false);
  if (initialPromptId) {
    openPromptModal(initialPromptId);
  }
})();

/* Embedded #console-deck quick actions (homepage) */
(function () {
  "use strict";

  const syncBtn = document.getElementById("home-trilayer-sync-btn");
  const snapBtn = document.getElementById("home-airgap-snap-btn");
  const rollbackBtn = document.getElementById("home-rollback-btn");
  const outputEl = document.getElementById("home-console-output");
  const outputActions = document.getElementById("home-console-output-actions");
  const dlBtn = document.getElementById("home-download-bundle-btn");

  let lastBundle = null;

  function showConsoleStatus(msg, showDownload = false) {
    if (!outputEl) return;
    outputEl.hidden = false;
    outputEl.textContent = msg;
    if (outputActions) {
      outputActions.hidden = !showDownload;
    }
  }

  if (syncBtn) {
    syncBtn.addEventListener("click", async () => {
      syncBtn.disabled = true;
      try {
        const res = await fetch("/api/v1/console/sync", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode: "extract_dry_run" }),
        });
        const data = await res.json();
        if (!res.ok) {
          showConsoleStatus(`Sync blocked (HTTP ${res.status}): ${data.detail || "error"}`);
          return;
        }
        lastBundle = data.bundle || null;
        const sha = String(lastBundle?.trilayer_bundle_sha256 || "").slice(0, 16);
        const names = (data.integrations || []).map((i) => `${i.name} [${i.status}]`).join(" · ");
        showConsoleStatus(
          `${data.status} | SHA-256 ${sha}\nIntegrations (${(data.integrations || []).length}): ${names}`,
          Boolean(lastBundle)
        );
      } catch (err) {
        showConsoleStatus(`Tri-Layer Sync error: ${err.message || err}`);
      } finally {
        syncBtn.disabled = false;
      }
    });
  }

  if (dlBtn) {
    dlBtn.addEventListener("click", () => {
      if (!lastBundle?.trilayer_manifest_json) return;
      const blob = new Blob(
        [JSON.stringify(lastBundle.trilayer_manifest_json, null, 2)],
        { type: "application/json" }
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ejesse_trilayer_sync_bundle.json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }

  if (snapBtn) {
    snapBtn.addEventListener("click", async () => {
      snapBtn.disabled = true;
      try {
        const res = await fetch("/api/v1/console/snapshots", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Snapshot-Owner": localStorage.getItem("ejesse-snapshot-owner") || "",
          },
          body: JSON.stringify({ label: "Homepage Console Deck Capture" }),
        });
        const data = await res.json();
        if (!res.ok) {
          showConsoleStatus(`Snapshot capture failed (HTTP ${res.status})`);
          return;
        }
        const s = data.snapshot || {};
        if (data.owner_token) localStorage.setItem("ejesse-snapshot-owner", data.owner_token);
        showConsoleStatus(
          `${data.status}: ${s.id} (SHA-256 ${String(s.sha256 || "").slice(0, 12)}) · Total snapshots: ${data.total}`
        );
      } catch (err) {
        showConsoleStatus(`Snapshot error: ${err.message || err}`);
      } finally {
        snapBtn.disabled = false;
      }
    });
  }

  if (rollbackBtn) {
    rollbackBtn.addEventListener("click", async () => {
      rollbackBtn.disabled = true;
      try {
        const [snapRes, relRes] = await Promise.all([
          fetch("/api/v1/console/rollback/targets", {
            headers: {
              "X-Snapshot-Owner": localStorage.getItem("ejesse-snapshot-owner") || "",
            },
          }),
          fetch("/api/v1/console/rollback", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              layer: "release",
              target: "git",
              target_ref: "last-known-good",
              execute: false,
            }),
          }),
        ]);
        const snapData = await snapRes.json();
        const relData = await relRes.json();
        const latest = (snapData.airgap_snapshots || [])[0];
        showConsoleStatus(
          `Layer 1 preview only: latest visible snapshot ${latest?.id || "none"} ` +
            `(selection replay happens in the full console; nothing restored here)\n` +
            `Layer 2 (${relData.status}): ${relData.action || ""}`
        );
      } catch (err) {
        showConsoleStatus(`Rollback preview error: ${err.message || err}`);
      } finally {
        rollbackBtn.disabled = false;
      }
    });
  }
})();
