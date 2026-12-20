/* PocketLedger AI · Local vanilla JS for drawer viewer, live math audit, and category rows */
(function () {
  "use strict";

  function parseSen(raw) {
    if (raw === undefined || raw === null) return 0;
    const cleaned = String(raw).replace(/^(?:MYR|RM)\s*/i, "").replace(/,/g, "").trim();
    if (!cleaned || cleaned === "-") return 0;
    const n = Number(cleaned);
    if (!Number.isFinite(n)) return 0;
    return Math.round(n * 100);
  }

  function formatRM(sen) {
    const neg = sen < 0;
    const abs = Math.abs(sen);
    const whole = Math.floor(abs / 100).toLocaleString("en-MY");
    const frac = String(abs % 100).padStart(2, "0");
    return (neg ? "-RM" : "RM") + whole + "." + frac;
  }

  /* Add-expense sheet (mobile + button) */
  const addSheet = document.getElementById("add-sheet");
  if (addSheet) {
    const openers = document.querySelectorAll("[data-open-add-sheet]");
    const closers = addSheet.querySelectorAll("[data-close-add-sheet]");
    let lastOpener = null;

    openers.forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        lastOpener = btn;
        addSheet.classList.add("is-open");
        const firstLink = addSheet.querySelector("a, button");
        if (firstLink) firstLink.focus();
      });
    });

    function closeSheet() {
      addSheet.classList.remove("is-open");
      if (lastOpener) lastOpener.focus();
    }

    closers.forEach((btn) => btn.addEventListener("click", closeSheet));
    addSheet.addEventListener("click", (e) => {
      if (e.target === addSheet) closeSheet();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && addSheet.classList.contains("is-open")) {
        closeSheet();
      }
    });
  }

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

    viewerPane.querySelectorAll("[data-close-viewer]").forEach((btn) => {
      btn.addEventListener("click", closeViewer);
    });
    viewerPane.addEventListener("click", (e) => {
      if (e.target === viewerPane) closeViewer();
    });

    viewerPane.querySelectorAll("[data-variant]").forEach((btn) => {
      btn.addEventListener("click", () => {
        currentVariant = btn.getAttribute("data-variant") || "original";
        updateImage();
      });
    });

    const prevBtn = viewerPane.querySelector("[data-page-prev]");
    const nextBtn = viewerPane.querySelector("[data-page-next]");
    if (prevBtn) {
      prevBtn.addEventListener("click", () => {
        if (currentPage > 1) {
          currentPage -= 1;
          updateImage();
        }
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener("click", () => {
        if (currentPage < maxPages) {
          currentPage += 1;
          updateImage();
        }
      });
    }

    const zoomIn = viewerPane.querySelector("[data-zoom-in]");
    const zoomOut = viewerPane.querySelector("[data-zoom-out]");
    const zoomReset = viewerPane.querySelector("[data-zoom-reset]");
    if (zoomIn) zoomIn.addEventListener("click", () => { currentZoom = Math.min(250, currentZoom + 25); updateImage(); });
    if (zoomOut) zoomOut.addEventListener("click", () => { currentZoom = Math.max(75, currentZoom - 25); updateImage(); });
    if (zoomReset) zoomReset.addEventListener("click", () => { currentZoom = 100; updateImage(); });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && viewerPane.classList.contains("is-open")) {
        closeViewer();
      }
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
      if (String(inp.value).trim() !== "") {
        itemCount += 1;
        itemsSum += parseSen(inp.value);
      }
    });
    const discount = parseSen((document.getElementById("discount_rm") || {}).value);
    const tax = parseSen((document.getElementById("tax_rm") || {}).value);
    const service = parseSen((document.getElementById("service_rm") || {}).value);
    const rounding = parseSen((document.getElementById("rounding_rm") || {}).value);
    const taxInclusive = !!(document.getElementById("tax_inclusive") || {}).checked;
    const expected = itemsSum + discount + service + (taxInclusive ? 0 : tax) + rounding;

    if (!itemCount) {
      liveSummary.textContent = "No item lines entered yet. Add items or confirm total-only entry.";
      return;
    }
    const printedRaw = totalInput ? String(totalInput.value).trim() : "";
    if (!printedRaw) {
      liveSummary.textContent = "Items + adjustments total: " + formatRM(expected) + ". Enter the printed total above to compare.";
      return;
    }
    const printed = parseSen(printedRaw);
    const diff = printed - expected;
    if (diff === 0) {
      liveSummary.textContent = "Arithmetic matches: " + formatRM(expected) + " equals receipt total.";
    } else {
      liveSummary.textContent =
        "Items + adjustments: " + formatRM(expected) +
        " · Receipt total: " + formatRM(printed) +
        " · Difference: " + formatRM(diff);
    }
  }

  if (itemsContainer) {
    itemsContainer.addEventListener("input", recalcReceipt);
    itemsContainer.addEventListener("click", (e) => {
      const rmBtn = e.target.closest("[data-remove-item]");
      if (rmBtn) {
        const row = rmBtn.closest(".item-row");
        if (row) row.remove();
        recalcReceipt();
      }
    });
  }

  if (addItemBtn && itemsContainer) {
    addItemBtn.addEventListener("click", () => {
      const row = document.createElement("div");
      row.className = "item-row";
      row.innerHTML =
        '<div class="field item-desc-wrap" style="margin:0"><label>Description</label><input type="text" name="item_description[]" placeholder="Item name"></div>' +
        '<div class="field" style="margin:0"><label>Qty</label><input type="text" name="item_quantity[]" value="1"></div>' +
        '<div class="field" style="margin:0"><label>Line RM</label><input type="text" name="item_line_total_rm[]" inputmode="decimal" placeholder="0.00"></div>' +
        '<input type="hidden" name="item_unit_price_rm[]" value="">' +
        '<button type="button" class="btn btn-secondary btn-sm" data-remove-item aria-label="Remove item">Remove</button>';
      itemsContainer.appendChild(row);
      const firstInput = row.querySelector("input");
      if (firstInput) firstInput.focus();
      recalcReceipt();
    });
  }

  ["total_rm", "discount_rm", "tax_rm", "service_rm", "rounding_rm", "tax_inclusive"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", recalcReceipt);
    if (el) el.addEventListener("change", recalcReceipt);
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
      const inp = tr.querySelector('input[name="category_name[]"]');
      if (inp) inp.focus();
    });
  }

  /* Focus first invalid field on page load */
  const firstErr = document.querySelector(".has-error input, .has-error select, .has-error textarea");
  if (firstErr) {
    firstErr.focus();
  }

  /* Semester switcher auto-navigation */
  document.querySelectorAll("[data-semester-select]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const form = sel.closest("form");
      if (form) form.submit();
    });
  });

  /* Confirm destructive forms */
  document.querySelectorAll("[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      const msg = form.getAttribute("data-confirm");
      if (msg && !window.confirm(msg)) {
        e.preventDefault();
      }
    });
  });

  /* Toggle funding received date field on add-funding form */
  const fStatus = document.getElementById("funding_status");
  const fRecWrap = document.getElementById("funding_received_date_wrap");
  if (fStatus && fRecWrap) {
    function syncFundingDate() {
      fRecWrap.style.display = fStatus.value === "received" ? "block" : "none";
    }
    fStatus.addEventListener("change", syncFundingDate);
    syncFundingDate();
  }

  /* Show busy label on scan submit */
  const scanForm = document.getElementById("scan-form");
  if (scanForm) {
    scanForm.addEventListener("submit", () => {
      const btn = scanForm.querySelector('button[type="submit"]');
      if (btn) {
        btn.disabled = true;
        btn.textContent = "Scanning receipt locally…";
      }
    });
  }
})();
