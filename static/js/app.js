/* PocketLedger AI · v3 Local Interactions (Donut, Bottom Sheets, Hide Amounts, Snap-Scroll) */
(function () {
  "use strict";

  const MASK_KEY = "pl_hide_amounts";

  function parseSen(raw) {
    if (raw === undefined || raw === null) return 0;
    const cleaned = String(raw).replace(/^(?:MYR|RM)\s*/i, "").replace(/,/g, "").trim();
    if (!cleaned || cleaned === "-") return 0;
    const n = Number(cleaned);
    return Number.isFinite(n) ? Math.round(n * 100) : 0;
  }

  function formatRM(sen) {
    const neg = sen < 0;
    const abs = Math.abs(sen);
    return (neg ? "-RM" : "RM") + Math.floor(abs / 100).toLocaleString("en-MY") + "." + String(abs % 100).padStart(2, "0");
  }

  /* Privacy Hide/Show Amounts Toggle */
  function applyMask(masked) {
    document.querySelectorAll(".money").forEach((el) => {
      if (!el.hasAttribute("data-real-money")) {
        el.setAttribute("data-real-money", el.textContent);
      }
      el.textContent = masked ? "RM••••" : el.getAttribute("data-real-money");
    });
    document.querySelectorAll("[data-toggle-mask]").forEach((btn) => {
      btn.setAttribute("aria-pressed", masked ? "true" : "false");
      const label = btn.querySelector("[data-mask-label]");
      if (label) label.textContent = masked ? "Show" : "Hide";
    });
  }

  const maskButtons = document.querySelectorAll("[data-toggle-mask]");
  if (maskButtons.length) {
    let isMasked = sessionStorage.getItem(MASK_KEY) === "1";
    if (isMasked) applyMask(true);
    maskButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        isMasked = !isMasked;
        sessionStorage.setItem(MASK_KEY, isMasked ? "1" : "0");
        applyMask(isMasked);
      });
    });
  }

  /* Universal Slide-Up Bottom Sheets */
  let activeSheet = null;
  let lastSheetOpener = null;

  function openSheet(sheet, opener) {
    if (!sheet) return;
    if (activeSheet && activeSheet !== sheet) closeSheet(activeSheet);
    activeSheet = sheet;
    lastSheetOpener = opener || null;
    sheet.classList.add("is-open");
    const focusable = sheet.querySelector("input:not([type=hidden]), select, button, a");
    if (focusable) setTimeout(() => focusable.focus(), 60);
  }

  function closeSheet(sheet) {
    if (!sheet) return;
    sheet.classList.remove("is-open");
    if (activeSheet === sheet) activeSheet = null;
    if (lastSheetOpener) {
      lastSheetOpener.focus();
      lastSheetOpener = null;
    }
  }

  document.querySelectorAll("[data-open-sheet]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      const targetId = btn.getAttribute("data-open-sheet");
      const sheet = document.getElementById(targetId);
      // Pre-fill receive-sheet from button data attributes
      if (targetId === "receive-sheet" && sheet) {
        const form = sheet.querySelector("#receive-sheet-form");
        const title = sheet.querySelector("#receive-sheet-title");
        const amtInput = sheet.querySelector("#receive_amount_rm");
        const reqInput = sheet.querySelector("#receive_request_id");
        const remHint = sheet.querySelector("#receive-remaining-hint");
        if (form) form.action = btn.getAttribute("data-action-url") || "";
        if (title) title.textContent = btn.getAttribute("data-source-name") || "Mark received";
        if (amtInput) amtInput.value = btn.getAttribute("data-amount-input") || "";
        if (reqInput) reqInput.value = btn.getAttribute("data-request-id") || "";
        if (remHint) remHint.textContent = "Pending: " + (btn.getAttribute("data-display-amount") || "");
      }
      openSheet(sheet, btn);
    });
  });

  document.querySelectorAll("[data-open-add-sheet]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      openSheet(document.getElementById("add-sheet"), btn);
    });
  });

  document.querySelectorAll("[data-close-sheet], [data-close-add-sheet]").forEach((btn) => {
    btn.addEventListener("click", () => closeSheet(btn.closest(".sheet-backdrop")));
  });

  document.querySelectorAll(".sheet-backdrop").forEach((sheet) => {
    sheet.addEventListener("click", (e) => {
      if (e.target === sheet) closeSheet(sheet);
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && activeSheet) {
      closeSheet(activeSheet);
    }
  });

  /* Auto-open sheet flagged with data-auto-open (e.g. validation error on submit) */
  document.querySelectorAll('.sheet-backdrop[data-auto-open="1"]').forEach((s) => openSheet(s, null));

  /* Interactive Spending Donut Chart */
  const donutSvg = document.getElementById("spending-donut-svg");
  if (donutSvg) {
    const centerLabel = document.getElementById("donut-center-label");
    const centerAmount = document.getElementById("donut-center-amount");
    const centerSub = document.getElementById("donut-center-sub");
    const defaultLabel = donutSvg.getAttribute("data-default-label") || "Spent";
    const defaultAmount = donutSvg.getAttribute("data-default-amount") || "RM0.00";
    const arcs = Array.from(donutSvg.querySelectorAll(".donut-arc"));
    const chips = Array.from(document.querySelectorAll("[data-donut-idx]"));
    let selectedIdx = null;

    function applyDonutSelection(idx) {
      const masked = sessionStorage.getItem(MASK_KEY) === "1";
      selectedIdx = idx;
      if (idx === null) {
        donutSvg.classList.remove("has-selection");
        arcs.forEach((a) => a.classList.remove("is-active"));
        chips.forEach((c) => c.classList.remove("is-active"));
        if (centerLabel) centerLabel.textContent = defaultLabel;
        if (centerAmount) {
          centerAmount.setAttribute("data-real-money", defaultAmount);
          centerAmount.textContent = masked ? "RM••••" : defaultAmount;
        }
        if (centerSub) centerSub.textContent = "";
        return;
      }
      const source = arcs.find((a) => a.getAttribute("data-idx") === String(idx));
      if (!source) return;
      donutSvg.classList.add("has-selection");
      arcs.forEach((a) => a.classList.toggle("is-active", a.getAttribute("data-idx") === String(idx)));
      chips.forEach((c) => c.classList.toggle("is-active", c.getAttribute("data-donut-idx") === String(idx)));
      const name = source.getAttribute("data-name") || "";
      const amount = source.getAttribute("data-amount") || "";
      const pct = source.getAttribute("data-pct") || "";
      if (centerLabel) centerLabel.textContent = name;
      if (centerAmount) {
        centerAmount.setAttribute("data-real-money", amount);
        centerAmount.textContent = masked ? "RM••••" : amount;
      }
      if (centerSub) centerSub.textContent = pct + " of spending";
    }

    arcs.forEach((arc) => {
      const idx = arc.getAttribute("data-idx");
      const href = arc.getAttribute("data-href");
      arc.addEventListener("mouseenter", () => applyDonutSelection(idx));
      arc.addEventListener("focus", () => applyDonutSelection(idx));
      arc.addEventListener("click", () => {
        if (selectedIdx === idx && href) {
          window.location.href = href;
        } else {
          applyDonutSelection(idx);
        }
      });
      arc.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          if (href) window.location.href = href;
        }
      });
    });

    chips.forEach((chip) => {
      const idx = chip.getAttribute("data-donut-idx");
      chip.addEventListener("mouseenter", () => applyDonutSelection(idx));
      chip.addEventListener("focus", () => applyDonutSelection(idx));
    });

    const donutWrap = donutSvg.closest(".donut-card-body");
    if (donutWrap) {
      donutWrap.addEventListener("mouseleave", () => applyDonutSelection(null));
    }
  }

  /* Auto-center active pill inside horizontal snap-scroll strips */
  const prefersReduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.querySelectorAll(".snap-strip").forEach((strip) => {
    const active = strip.querySelector(".snap-pill.is-active");
    if (active && typeof active.scrollIntoView === "function") {
      active.scrollIntoView({
        behavior: prefersReduced ? "auto" : "smooth",
        inline: "center",
        block: "nearest",
      });
    }
  });

  /* Receipt Viewer Drawer (preserves form edits, zoom, page & scroll position) */
  const viewerPane = document.getElementById("receipt-viewer-pane");
  if (viewerPane) {
    const viewerImg = document.getElementById("viewer-img");
    const pageLabel = document.getElementById("viewer-page-label");
    const baseUrl = viewerPane.getAttribute("data-preview-url");
    const maxPages = Number(viewerPane.getAttribute("data-page-count") || 1);
    let currentVariant = "original";
    let currentPage = 1;
    let currentZoom = 100;
    let lastTrigger = null;

    function updateImage() {
      if (!viewerImg || !baseUrl) return;
      viewerImg.src = baseUrl + "?variant=" + encodeURIComponent(currentVariant) + "&page=" + currentPage;
      viewerImg.style.width = currentZoom + "%";
      viewerImg.style.maxWidth = currentZoom > 100 ? "none" : "100%";
      if (pageLabel) pageLabel.textContent = "Page " + currentPage + "/" + maxPages;
      viewerPane.querySelectorAll("[data-variant]").forEach((b) => {
        const active = b.getAttribute("data-variant") === currentVariant;
        b.classList.toggle("btn-primary", active);
        b.classList.toggle("btn-secondary", !active);
      });
    }

    document.querySelectorAll("[data-open-viewer]").forEach((btn) => {
      btn.addEventListener("click", () => {
        lastTrigger = btn;
        viewerPane.classList.add("is-open");
        const closeBtn = viewerPane.querySelector("[data-close-viewer]");
        if (closeBtn) closeBtn.focus();
      });
    });

    function closeViewer() {
      viewerPane.classList.remove("is-open");
      if (lastTrigger) lastTrigger.focus();
    }

    viewerPane.querySelectorAll("[data-close-viewer]").forEach((btn) => btn.addEventListener("click", closeViewer));
    viewerPane.addEventListener("click", (e) => { if (e.target === viewerPane) closeViewer(); });
    viewerPane.querySelectorAll("[data-variant]").forEach((btn) => {
      btn.addEventListener("click", () => { currentVariant = btn.getAttribute("data-variant") || "original"; updateImage(); });
    });
    viewerPane.querySelector("[data-page-prev]")?.addEventListener("click", () => { if (currentPage > 1) { currentPage -= 1; updateImage(); } });
    viewerPane.querySelector("[data-page-next]")?.addEventListener("click", () => { if (currentPage < maxPages) { currentPage += 1; updateImage(); } });
    viewerPane.querySelector("[data-zoom-in]")?.addEventListener("click", () => { currentZoom = Math.min(250, currentZoom + 25); updateImage(); });
    viewerPane.querySelector("[data-zoom-out]")?.addEventListener("click", () => { currentZoom = Math.max(75, currentZoom - 25); updateImage(); });
    viewerPane.querySelector("[data-zoom-reset]")?.addEventListener("click", () => { currentZoom = 100; updateImage(); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && viewerPane.classList.contains("is-open")) closeViewer();
    });
  }

  /* Scan dropzone file feedback & honest stage shimmer */
  const scanForm = document.getElementById("scan-form");
  const fileInput = document.getElementById("receipt");
  const dropzone = document.getElementById("scan-dropzone");
  const selectedLabel = document.getElementById("scan-file-label");
  if (fileInput && selectedLabel) {
    fileInput.addEventListener("change", () => {
      selectedLabel.textContent = fileInput.files.length ? fileInput.files[0].name : "Tap to take photo or choose file";
    });
  }
  if (dropzone && fileInput) {
    ["dragenter", "dragover"].forEach((ev) => dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.add("is-dragover"); }));
    ["dragleave", "drop"].forEach((ev) => dropzone.addEventListener(ev, () => dropzone.classList.remove("is-dragover")));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      if (e.dataTransfer?.files?.length) {
        fileInput.files = e.dataTransfer.files;
        if (selectedLabel) selectedLabel.textContent = e.dataTransfer.files[0].name;
      }
    });
  }
  if (scanForm) {
    scanForm.addEventListener("submit", () => {
      const btn = scanForm.querySelector('button[type="submit"]');
      const stage = document.getElementById("scan-stage");
      if (btn) { btn.disabled = true; btn.textContent = "Reading receipt…"; }
      if (stage) stage.hidden = false;
    });
  }

  /* Live receipt item add/remove and arithmetic preview */
  const itemsContainer = document.getElementById("review-items-list");
  const addItemBtn = document.getElementById("add-item-btn");
  const liveSummary = document.getElementById("live-math-summary");

  function recalcReceipt() {
    if (!itemsContainer || !liveSummary) return;
    const totalInput = document.getElementById("total_rm");
    const lineInputs = itemsContainer.querySelectorAll('input[name="item_line_total_rm[]"]');
    let itemCount = 0;
    let itemsSum = 0;
    lineInputs.forEach((inp) => {
      if (String(inp.value).trim() !== "") { itemCount += 1; itemsSum += parseSen(inp.value); }
    });
    const discount = parseSen((document.getElementById("discount_rm") || {}).value);
    const tax = parseSen((document.getElementById("tax_rm") || {}).value);
    const service = parseSen((document.getElementById("service_rm") || {}).value);
    const rounding = parseSen((document.getElementById("rounding_rm") || {}).value);
    const taxInclusive = !!(document.getElementById("tax_inclusive") || {}).checked;
    const expected = itemsSum + discount + service + (taxInclusive ? 0 : tax) + rounding;

    if (!itemCount) { liveSummary.textContent = ""; return; }
    const printedRaw = totalInput ? String(totalInput.value).trim() : "";
    if (!printedRaw) { liveSummary.textContent = "Items total " + formatRM(expected); return; }
    const printed = parseSen(printedRaw);
    const diff = printed - expected;
    liveSummary.textContent = diff === 0
      ? "Matches total · " + formatRM(expected)
      : "Items " + formatRM(expected) + " · Difference " + formatRM(diff);
  }

  if (itemsContainer) {
    itemsContainer.addEventListener("input", recalcReceipt);
    itemsContainer.addEventListener("click", (e) => {
      const rmBtn = e.target.closest("[data-remove-item]");
      if (rmBtn) { rmBtn.closest(".item-row")?.remove(); recalcReceipt(); }
    });
  }
  if (addItemBtn && itemsContainer) {
    addItemBtn.addEventListener("click", () => {
      const row = document.createElement("div");
      row.className = "item-row";
      row.innerHTML =
        '<div class="field item-desc-wrap" style="margin:0"><label>Item</label><input type="text" name="item_description[]" placeholder="Item name"></div>' +
        '<div class="field" style="margin:0"><label>Qty</label><input type="text" name="item_quantity[]" value="1"></div>' +
        '<div class="field" style="margin:0"><label>RM</label><input type="text" name="item_line_total_rm[]" inputmode="decimal" placeholder="0.00"></div>' +
        '<input type="hidden" name="item_unit_price_rm[]" value="">' +
        '<button type="button" class="btn btn-secondary btn-sm" data-remove-item aria-label="Remove item">Remove</button>';
      itemsContainer.appendChild(row);
      row.querySelector("input")?.focus();
      recalcReceipt();
    });
  }
  ["total_rm", "discount_rm", "tax_rm", "service_rm", "rounding_rm", "tax_inclusive"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) { el.addEventListener("input", recalcReceipt); el.addEventListener("change", recalcReceipt); }
  });
  recalcReceipt();

  /* Add category row on semester page */
  const addCatBtn = document.getElementById("add-category-btn");
  const catList = document.getElementById("category-rows");
  if (addCatBtn && catList) {
    addCatBtn.addEventListener("click", () => {
      const tr = document.createElement("tr");
      tr.innerHTML =
        '<td><input type="hidden" name="category_id[]" value=""><input type="text" name="category_name[]" placeholder="Category name" style="width:100%;min-height:40px;padding:0.4rem 0.6rem;border:1px solid #9EB1BC;border-radius:10px;"></td>' +
        '<td class="amount-right"><div class="money-input-wrap"><span class="money-prefix">RM</span><input type="text" name="planned_rm[]" value="0.00" inputmode="decimal" style="min-height:40px;padding:0.4rem 0.6rem;border:1px solid #9EB1BC;border-radius:0 10px 10px 0;"></div></td>';
      catList.appendChild(tr);
      tr.querySelector('input[name="category_name[]"]')?.focus();
    });
  }

  /* Focus first invalid field */
  const firstErr = document.querySelector(".has-error input, .has-error select, .has-error textarea");
  if (firstErr) firstErr.focus();

  document.querySelectorAll("[data-semester-select]").forEach((sel) => {
    sel.addEventListener("change", () => sel.closest("form")?.submit());
  });
  document.querySelectorAll("[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      const msg = form.getAttribute("data-confirm");
      if (msg && !window.confirm(msg)) e.preventDefault();
    });
  });

  const fStatus = document.getElementById("funding_status");
  const fRecWrap = document.getElementById("funding_received_date_wrap");
  if (fStatus && fRecWrap) {
    const syncFundingDate = () => { fRecWrap.style.display = fStatus.value === "received" ? "block" : "none"; };
    fStatus.addEventListener("change", syncFundingDate);
    syncFundingDate();
  }
})();
