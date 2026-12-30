(() => {
  const MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ];
  const MONTH_SHORT = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
  ];
  const FREQ_LABELS = {
    monthly: "Monthly",
    quarterly: "Quarterly",
    semi_annual: "Semi-Annual",
    annual: "Annual",
  };
  const DELIVERY_LABELS = {
    paper_mail: "Paper mail",
    email: "Email",
  };

  const state = {
    bills: [],
    sources: [],
    currentMonth: new Date().getMonth() + 1,
    search: "",
    frequency: "all", // 'all' | 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
    sourceId: "all", // 'all' | number
    toastTimer: null,
  };

  const el = {
    currentMonthLabel: document.getElementById("currentMonthLabel"),
    themeToggle: document.getElementById("themeToggle"),
    themeIconSun: document.getElementById("themeIconSun"),
    themeIconMoon: document.getElementById("themeIconMoon"),
    openSourcesBtn: document.getElementById("openSourcesBtn"),
    openAddBillBtn: document.getElementById("openAddBillBtn"),
    searchInput: document.getElementById("searchInput"),
    searchClear: document.getElementById("searchClear"),
    scheduleFilters: document.getElementById("scheduleFilters"),
    sourceFilters: document.getElementById("sourceFilters"),
    billCountLabel: document.getElementById("billCountLabel"),
    resetFiltersBtn: document.getElementById("resetFiltersBtn"),
    billList: document.getElementById("billList"),
    emptyState: document.getElementById("emptyState"),
    emptyTitle: document.getElementById("emptyTitle"),
    emptyMessage: document.getElementById("emptyMessage"),
    emptyAddBtn: document.getElementById("emptyAddBtn"),
    billModalBackdrop: document.getElementById("billModalBackdrop"),
    billModalTitle: document.getElementById("billModalTitle"),
    billForm: document.getElementById("billForm"),
    billId: document.getElementById("billId"),
    billFormError: document.getElementById("billFormError"),
    billName: document.getElementById("billName"),
    billDueDay: document.getElementById("billDueDay"),
    billFrequency: document.getElementById("billFrequency"),
    startMonthField: document.getElementById("startMonthField"),
    startMonthLabel: document.getElementById("startMonthLabel"),
    billStartMonth: document.getElementById("billStartMonth"),
    startMonthHint: document.getElementById("startMonthHint"),
    billSource: document.getElementById("billSource"),
    billTriggeredByBill: document.getElementById("billTriggeredByBill"),
    billDelivery: document.getElementById("billDelivery"),
    billNotes: document.getElementById("billNotes"),
    deleteBillBtn: document.getElementById("deleteBillBtn"),
    sourcesModalBackdrop: document.getElementById("sourcesModalBackdrop"),
    sourceFormError: document.getElementById("sourceFormError"),
    sourceManageList: document.getElementById("sourceManageList"),
    addSourceForm: document.getElementById("addSourceForm"),
    newSourceColor: document.getElementById("newSourceColor"),
    newSourceName: document.getElementById("newSourceName"),
    toast: document.getElementById("toast"),
  };

  function ordinal(day) {
    const n = Number(day);
    const mod100 = n % 100;
    if (mod100 >= 11 && mod100 <= 13) return `${n}th`;
    switch (n % 10) {
      case 1: return `${n}st`;
      case 2: return `${n}nd`;
      case 3: return `${n}rd`;
      default: return `${n}th`;
    }
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function hexToRgba(hex, alpha) {
    const clean = (hex || "#64748b").replace("#", "");
    if (clean.length !== 6) return `rgba(100, 116, 139, ${alpha})`;
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function showToast(message) {
    el.toast.textContent = message;
    el.toast.hidden = false;
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      el.toast.hidden = true;
    }, 2400);
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  /* Theme */
  function getEffectiveTheme() {
    const stored = localStorage.getItem("bill-tracker-theme");
    if (stored === "light" || stored === "dark") return stored;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyTheme(theme) {
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    const isDark = getEffectiveTheme() === "dark";
    el.themeIconSun.hidden = isDark;
    el.themeIconMoon.hidden = !isDark;
  }

  function initTheme() {
    applyTheme(localStorage.getItem("bill-tracker-theme"));
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
      if (!localStorage.getItem("bill-tracker-theme")) applyTheme(null);
    });
    el.themeToggle.addEventListener("click", () => {
      const next = getEffectiveTheme() === "dark" ? "light" : "dark";
      localStorage.setItem("bill-tracker-theme", next);
      applyTheme(next);
    });
  }

  /* Schedule formatting */
  function formatSchedule(bill) {
    if (bill.frequency === "monthly") return "Monthly";
    const months = (bill.due_months || []).map((m) => MONTH_SHORT[m - 1]).join(", ");
    if (bill.frequency === "annual") {
      return `Annual · ${MONTH_NAMES[(bill.start_month || 1) - 1]}`;
    }
    return `${FREQ_LABELS[bill.frequency]} · ${months}`;
  }

  function computeDueMonths(frequency, startMonth) {
    if (frequency === "monthly") return [];
    const months = [];
    for (let m = 1; m <= 12; m++) {
      const diff = (m - startMonth + 12) % 12;
      if (
        (frequency === "quarterly" && diff % 3 === 0) ||
        (frequency === "semi_annual" && diff % 6 === 0) ||
        (frequency === "annual" && diff === 0)
      ) {
        months.push(MONTH_SHORT[m - 1]);
      }
    }
    return months;
  }

  function updateStartMonthUI() {
    const freq = el.billFrequency.value;
    if (freq === "monthly") {
      el.startMonthField.hidden = true;
      return;
    }
    el.startMonthField.hidden = false;
    el.startMonthLabel.textContent = freq === "annual" ? "Month due" : "First month in cycle";
    const m = Number(el.billStartMonth.value || 1);
    const cycle = computeDueMonths(freq, m).join(", ");
    el.startMonthHint.textContent = freq === "annual" ? `Due every ${MONTH_NAMES[m - 1]}.` : `Due in: ${cycle}.`;
  }

  function populateStartMonthOptions() {
    el.billStartMonth.innerHTML = MONTH_NAMES.map(
      (name, idx) => `<option value="${idx + 1}">${name}</option>`
    ).join("");
  }

  /* Rendering */
  function renderFilters() {
    const scheduleChips = [
      { key: "all", label: "All", active: state.frequency === "all", onClick: () => { state.frequency = "all"; } },
      { key: "monthly", label: "Monthly", active: state.frequency === "monthly", onClick: () => { state.frequency = state.frequency === "monthly" ? "all" : "monthly"; } },
      { key: "quarterly", label: "Quarterly", active: state.frequency === "quarterly", onClick: () => { state.frequency = state.frequency === "quarterly" ? "all" : "quarterly"; } },
      { key: "semi_annual", label: "Semi-Annual", active: state.frequency === "semi_annual", onClick: () => { state.frequency = state.frequency === "semi_annual" ? "all" : "semi_annual"; } },
      { key: "annual", label: "Annual", active: state.frequency === "annual", onClick: () => { state.frequency = state.frequency === "annual" ? "all" : "annual"; } },
    ];

    el.scheduleFilters.innerHTML = scheduleChips
      .map(
        (c) => `<button type="button" class="chip ${c.active ? "active" : ""}" data-sched="${c.key}">${escapeHtml(c.label)}</button>`
      )
      .join("");

    el.scheduleFilters.querySelectorAll("[data-sched]").forEach((btn) => {
      const chip = scheduleChips.find((c) => c.key === btn.dataset.sched);
      btn.addEventListener("click", () => {
        chip.onClick();
        render();
      });
    });

    if (state.sources.length === 0) {
      el.sourceFilters.innerHTML = "";
      return;
    }

    el.sourceFilters.innerHTML = state.sources
      .map((s) => {
        const active = String(state.sourceId) === String(s.id);
        return `
          <button type="button" class="chip ${active ? "active" : ""}" data-source="${s.id}">
            <span class="chip-dot" style="background:${escapeHtml(s.color)}"></span>
            ${escapeHtml(s.name)}
          </button>`;
      })
      .join("");

    el.sourceFilters.querySelectorAll("[data-source]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.source;
        state.sourceId = String(state.sourceId) === id ? "all" : Number(id);
        render();
      });
    });
  }

  function hasActiveFilters() {
    return (
      state.search.trim() !== "" ||
      state.frequency !== "all" ||
      state.sourceId !== "all"
    );
  }

  function getFilteredBills() {
    const q = state.search.trim().toLowerCase();
    return state.bills.filter((bill) => {
      if (state.frequency !== "all" && bill.frequency !== state.frequency) return false;
      if (state.sourceId !== "all" && bill.source_id !== state.sourceId) return false;
      if (q) {
        const triggeredText = bill.triggered_by_bill ? "triggered by bill arriving" : "";
        const deliveryText = DELIVERY_LABELS[bill.bill_delivery] || "";
        const hay = `${bill.name} ${bill.source_name || ""} ${bill.notes || ""} ${FREQ_LABELS[bill.frequency]} ${triggeredText} ${deliveryText}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function formatTriggerBadge(bill) {
    const parts = [];
    if (bill.triggered_by_bill) parts.push("Triggered by bill arriving");
    if (DELIVERY_LABELS[bill.bill_delivery]) parts.push(DELIVERY_LABELS[bill.bill_delivery]);
    return parts.join(" · ");
  }

  function renderBills() {
    const filtered = getFilteredBills();
    const total = state.bills.length;
    const activeFilters = hasActiveFilters();

    el.resetFiltersBtn.hidden = !activeFilters;

    if (total === 0) {
      el.billCountLabel.textContent = "0 bills";
      el.billList.innerHTML = "";
      el.emptyTitle.textContent = "No bills added yet";
      el.emptyMessage.textContent = "Add your recurring bills to keep a simple schedule of when each one is paid and how.";
      el.emptyAddBtn.hidden = false;
      el.emptyState.hidden = false;
      return;
    }

    el.billCountLabel.textContent =
      filtered.length === total
        ? `${total} ${total === 1 ? "bill" : "bills"}`
        : `Showing ${filtered.length} of ${total} ${total === 1 ? "bill" : "bills"}`;

    if (filtered.length === 0) {
      el.billList.innerHTML = "";
      el.emptyTitle.textContent = "No matching bills";
      el.emptyMessage.textContent = "Try adjusting your search or clearing the active filters.";
      el.emptyAddBtn.hidden = true;
      el.emptyState.hidden = false;
      return;
    }

    el.emptyState.hidden = true;
    el.billList.innerHTML = filtered
      .map((bill) => {
        const color = bill.source_color || "#64748b";
        const sourceLabel = bill.source_name || "No source";
        const badgeStyle = `color:${escapeHtml(color)};background:${hexToRgba(color, 0.11)};border-color:${hexToRgba(color, 0.24)};`;
        const triggerLabel = formatTriggerBadge(bill);
        return `
          <button type="button" class="bill-card" data-bill-id="${bill.id}">
            <div class="day-badge">
              <span class="day-num">${escapeHtml(ordinal(bill.due_day))}</span>
              <span class="day-sub">Day</span>
            </div>
            <div class="bill-main">
              <div class="bill-title-row">
                <span class="bill-name">${escapeHtml(bill.name)}</span>
                ${triggerLabel ? `<span class="this-month-pill">${escapeHtml(triggerLabel)}</span>` : ""}
              </div>
              <div class="bill-schedule">${escapeHtml(formatSchedule(bill))}</div>
              ${bill.notes ? `<div class="bill-notes">${escapeHtml(bill.notes)}</div>` : ""}
            </div>
            <div class="bill-right">
              <span class="source-pill" style="${badgeStyle}">
                <span class="source-dot" style="background:${escapeHtml(color)}"></span>
                ${escapeHtml(sourceLabel)}
              </span>
              <svg class="edit-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <polyline points="9 18 15 12 9 6"></polyline>
              </svg>
            </div>
          </button>`;
      })
      .join("");

    el.billList.querySelectorAll("[data-bill-id]").forEach((card) => {
      card.addEventListener("click", () => {
        const bill = state.bills.find((b) => b.id === Number(card.dataset.billId));
        if (bill) openBillModal(bill);
      });
    });
  }

  function render() {
    renderFilters();
    renderBills();
  }

  /* Bill Modal */
  function populateSourceSelect(selectedId) {
    const opts = [`<option value="">No source selected</option>`];
    for (const s of state.sources) {
      const sel = String(s.id) === String(selectedId) ? "selected" : "";
      opts.push(`<option value="${s.id}" ${sel}>${escapeHtml(s.name)}</option>`);
    }
    el.billSource.innerHTML = opts.join("");
  }

  function openBillModal(bill = null) {
    el.billFormError.hidden = true;
    if (bill) {
      el.billModalTitle.textContent = "Edit Bill";
      el.billId.value = String(bill.id);
      el.billName.value = bill.name;
      el.billDueDay.value = String(bill.due_day);
      el.billFrequency.value = bill.frequency;
      el.billStartMonth.value = String(bill.start_month || 1);
      populateSourceSelect(bill.source_id);
      el.billTriggeredByBill.checked = Boolean(bill.triggered_by_bill);
      el.billDelivery.value = bill.bill_delivery || "";
      el.billNotes.value = bill.notes || "";
      el.deleteBillBtn.hidden = false;
    } else {
      el.billModalTitle.textContent = "Add Bill";
      el.billId.value = "";
      el.billName.value = "";
      el.billDueDay.value = "";
      el.billFrequency.value = "monthly";
      el.billStartMonth.value = String(state.currentMonth);
      populateSourceSelect(state.sources[0]?.id ?? "");
      el.billTriggeredByBill.checked = false;
      el.billDelivery.value = "";
      el.billNotes.value = "";
      el.deleteBillBtn.hidden = true;
    }
    updateStartMonthUI();
    el.billModalBackdrop.hidden = false;
    setTimeout(() => el.billName.focus(), 40);
  }

  function closeModal(id) {
    const backdrop = document.getElementById(id);
    if (backdrop) backdrop.hidden = true;
  }

  /* Sources Modal */
  function renderSourceManager() {
    if (state.sources.length === 0) {
      el.sourceManageList.innerHTML = `<p class="field-hint">No payment sources yet. Add one below.</p>`;
      return;
    }

    el.sourceManageList.innerHTML = state.sources
      .map(
        (s) => `
        <div class="source-row" data-source-id="${s.id}">
          <input type="color" value="${escapeHtml(s.color)}" class="src-color-input" aria-label="Color for ${escapeHtml(s.name)}">
          <input type="text" value="${escapeHtml(s.name)}" class="src-name-input" maxlength="80" aria-label="Name for ${escapeHtml(s.name)}">
          <span class="source-count">${s.bill_count} ${s.bill_count === 1 ? "bill" : "bills"}</span>
          <button type="button" class="btn btn-ghost btn-icon src-delete-btn" title="Delete source" aria-label="Delete ${escapeHtml(s.name)}">&times;</button>
        </div>`
      )
      .join("");

    el.sourceManageList.querySelectorAll(".source-row").forEach((row) => {
      const id = Number(row.dataset.sourceId);
      const colorInput = row.querySelector(".src-color-input");
      const nameInput = row.querySelector(".src-name-input");
      const deleteBtn = row.querySelector(".src-delete-btn");

      const saveUpdate = async () => {
        el.sourceFormError.hidden = true;
        try {
          await api(`/api/sources/${id}`, {
            method: "PUT",
            body: JSON.stringify({
              name: nameInput.value.trim(),
              color: colorInput.value,
            }),
          });
          await loadData();
          renderSourceManager();
          showToast("Source updated");
        } catch (err) {
          el.sourceFormError.textContent = err.message;
          el.sourceFormError.hidden = false;
          renderSourceManager();
        }
      };

      colorInput.addEventListener("change", saveUpdate);
      nameInput.addEventListener("change", saveUpdate);
      nameInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          nameInput.blur();
        }
      });

      deleteBtn.addEventListener("click", async () => {
        const src = state.sources.find((s) => s.id === id);
        const warning =
          src && src.bill_count > 0
            ? `Delete "${src.name}"? ${src.bill_count} bill(s) using it will have no source selected.`
            : `Delete "${src?.name || "this source"}"?`;
        if (!window.confirm(warning)) return;
        el.sourceFormError.hidden = true;
        try {
          await api(`/api/sources/${id}`, { method: "DELETE" });
          if (state.sourceId === id) state.sourceId = "all";
          await loadData();
          renderSourceManager();
          showToast("Source deleted");
        } catch (err) {
          el.sourceFormError.textContent = err.message;
          el.sourceFormError.hidden = false;
        }
      });
    });
  }

  function openSourcesModal() {
    el.sourceFormError.hidden = true;
    renderSourceManager();
    el.sourcesModalBackdrop.hidden = false;
  }

  /* Data loading */
  async function loadData() {
    const [sources, bills] = await Promise.all([api("/api/sources"), api("/api/bills")]);
    state.sources = sources;
    state.bills = bills;
    render();
  }

  async function init() {
    initTheme();
    populateStartMonthOptions();

    el.currentMonthLabel.textContent = "Recurring payment schedule";

    await loadData();

    el.openAddBillBtn.addEventListener("click", () => openBillModal());
    el.emptyAddBtn.addEventListener("click", () => openBillModal());
    el.openSourcesBtn.addEventListener("click", openSourcesModal);

    el.billFrequency.addEventListener("change", updateStartMonthUI);
    el.billStartMonth.addEventListener("change", updateStartMonthUI);

    el.searchInput.addEventListener("input", () => {
      state.search = el.searchInput.value;
      el.searchClear.hidden = state.search === "";
      renderBills();
    });

    el.searchClear.addEventListener("click", () => {
      el.searchInput.value = "";
      state.search = "";
      el.searchClear.hidden = true;
      renderBills();
      el.searchInput.focus();
    });

    el.resetFiltersBtn.addEventListener("click", () => {
      state.search = "";
      state.frequency = "all";
      state.sourceId = "all";
      el.searchInput.value = "";
      el.searchClear.hidden = true;
      render();
    });

    el.billForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      el.billFormError.hidden = true;
      const id = el.billId.value;
      const payload = {
        name: el.billName.value.trim(),
        due_day: Number(el.billDueDay.value),
        frequency: el.billFrequency.value,
        start_month: Number(el.billStartMonth.value || 1),
        source_id: el.billSource.value ? Number(el.billSource.value) : null,
        triggered_by_bill: el.billTriggeredByBill.checked,
        bill_delivery: el.billDelivery.value,
        notes: el.billNotes.value.trim(),
      };
      try {
        if (id) {
          await api(`/api/bills/${id}`, { method: "PUT", body: JSON.stringify(payload) });
          showToast("Bill updated");
        } else {
          await api("/api/bills", { method: "POST", body: JSON.stringify(payload) });
          showToast("Bill added");
        }
        closeModal("billModalBackdrop");
        await loadData();
      } catch (err) {
        el.billFormError.textContent = err.message;
        el.billFormError.hidden = false;
      }
    });

    el.deleteBillBtn.addEventListener("click", async () => {
      const id = el.billId.value;
      if (!id) return;
      if (!window.confirm(`Delete "${el.billName.value.trim() || "this bill"}"?`)) return;
      try {
        await api(`/api/bills/${id}`, { method: "DELETE" });
        closeModal("billModalBackdrop");
        await loadData();
        showToast("Bill deleted");
      } catch (err) {
        el.billFormError.textContent = err.message;
        el.billFormError.hidden = false;
      }
    });

    el.addSourceForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      el.sourceFormError.hidden = true;
      try {
        await api("/api/sources", {
          method: "POST",
          body: JSON.stringify({
            name: el.newSourceName.value.trim(),
            color: el.newSourceColor.value,
          }),
        });
        el.newSourceName.value = "";
        await loadData();
        renderSourceManager();
        showToast("Source added");
      } catch (err) {
        el.sourceFormError.textContent = err.message;
        el.sourceFormError.hidden = false;
      }
    });

    document.querySelectorAll("[data-close]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.close));
    });

    [el.billModalBackdrop, el.sourcesModalBackdrop].forEach((backdrop) => {
      backdrop.addEventListener("click", (e) => {
        if (e.target === backdrop) backdrop.hidden = true;
      });
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        el.billModalBackdrop.hidden = true;
        el.sourcesModalBackdrop.hidden = true;
      }
    });
  }

  init().catch((err) => {
    el.billCountLabel.textContent = err.message;
  });
})();
