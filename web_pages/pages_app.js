/* PocketLedger AI · FYP1 Interactive Browser Edition (GitHub Pages)
 * Uses integer sen arithmetic, Web Crypto SHA-256 3-tier duplicate detection,
 * canvas image preprocessing & blur check, and localStorage persistence.
 */
(function () {
  "use strict";

  const STORAGE_KEY = "pocketledger_fyp1_v2";
  const DEMO_AS_OF = "2026-10-28";
  const MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const SOURCE_TYPES = ["PTPTN", "Scholarship", "Zakat", "Family Allowance", "Part-Time Wages", "Other"];
  const MAX_BYTES = 16 * 1024 * 1024;

  let state = loadState();
  let flashMsg = null;
  let activeViewerState = { variant: "original", zoom: 100 };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function makeDemoState() {
    return {
      version: 2,
      active_semester_id: 1,
      next_id: { semester: 2, category: 6, funding: 3, expense: 7, receipt: 1 },
      as_of_date: DEMO_AS_OF,
      semesters: [
        {
          semester_id: 1,
          semester_name: "Semester 1 2026/2027",
          start_date: "2026-10-05",
          end_date: "2027-01-10",
          rollover_sen: 10000,
          previous_semester_id: null,
          status: "open",
        },
      ],
      categories: [
        { category_id: 1, semester_id: 1, category_name: "Food", planned_sen: 70000 },
        { category_id: 2, semester_id: 1, category_name: "Transportation", planned_sen: 20000 },
        { category_id: 3, semester_id: 1, category_name: "Academic Materials", planned_sen: 20000 },
        { category_id: 4, semester_id: 1, category_name: "Mobile & Data", planned_sen: 10000 },
        { category_id: 5, semester_id: 1, category_name: "Personal & Other", planned_sen: 20000 },
      ],
      funding: [
        {
          funding_id: 1,
          semester_id: 1,
          parent_funding_id: null,
          source_type: "Scholarship",
          source_name: "University Scholarship",
          amount_sen: 120000,
          status: "received",
          expected_date: "2026-10-05",
          received_date: "2026-10-05",
          memo: "Semester 1 received stipend",
        },
        {
          funding_id: 2,
          semester_id: 1,
          parent_funding_id: null,
          source_type: "PTPTN",
          source_name: "PTPTN Disbursement",
          amount_sen: 200000,
          status: "pending",
          expected_date: "2026-11-10",
          received_date: null,
          memo: "Awaiting bank disbursement",
        },
      ],
      receipts: [],
      expenses: [
        { transaction_id: 1, revision: 1, semester_id: 1, category_id: 1, receipt_id: null, merchant_name: "Mahallah Cafe", transaction_date: "2026-10-07", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 8500, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-1", duplicate_resolution_reason: null, memo: "Week 1 meals" },
        { transaction_id: 2, revision: 1, semester_id: 1, category_id: 2, receipt_id: null, merchant_name: "RapidKL Transit", transaction_date: "2026-10-09", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 5000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-2", duplicate_resolution_reason: null, memo: "Monthly pass" },
        { transaction_id: 3, revision: 1, semester_id: 1, category_id: 1, receipt_id: null, merchant_name: "Restoran Maju", transaction_date: "2026-10-14", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 6500, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-3", duplicate_resolution_reason: null, memo: "Week 2 meals" },
        { transaction_id: 4, revision: 1, semester_id: 1, category_id: 3, receipt_id: null, merchant_name: "IIUM Bookshop", transaction_date: "2026-10-16", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 6000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-4", duplicate_resolution_reason: null, memo: "Lab workbook" },
        { transaction_id: 5, revision: 1, semester_id: 1, category_id: 1, receipt_id: null, merchant_name: "Campus Bistro", transaction_date: "2026-10-21", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 5000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-5", duplicate_resolution_reason: null, memo: "Week 3 meals" },
        { transaction_id: 6, revision: 1, semester_id: 1, category_id: 4, receipt_id: null, merchant_name: "Prepaid Data Plan", transaction_date: "2026-10-22", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 4000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-6", duplicate_resolution_reason: null, memo: "30-day data" },
      ],
    };
  }

  function makeEmptyState() {
    return {
      version: 2,
      active_semester_id: null,
      next_id: { semester: 1, category: 1, funding: 1, expense: 1, receipt: 1 },
      as_of_date: DEMO_AS_OF,
      semesters: [],
      categories: [],
      funding: [],
      receipts: [],
      expenses: [],
    };
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && parsed.version === 2) return parsed;
      }
    } catch (_err) {
      // Fallback to demo state if localStorage unavailable or corrupt.
    }
    const demo = makeDemoState();
    saveState(demo);
    return demo;
  }

  function saveState(next) {
    state = next;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch (_err) {
      setFlash("Browser storage is full. Older receipt previews may not persist across reloads.", "warning");
    }
  }

  /* Money & Date Helpers (integer sen) */
  function parseRmToSen(raw, { allowZero = false, allowNegative = false } = {}) {
    const cleaned = String(raw ?? "").replace(/^(?:MYR|RM)\s*/i, "").replace(/,/g, "").trim();
    if (!cleaned || !/^-?\d+(?:\.\d{1,2})?$/.test(cleaned)) {
      return { ok: false, error: "Enter a valid RM amount with up to two decimal places (e.g. 28.50)." };
    }
    const neg = cleaned.startsWith("-");
    const unsigned = neg ? cleaned.slice(1) : cleaned;
    const parts = unsigned.split(".");
    const whole = Number(parts[0]);
    const frac = (parts[1] || "").padEnd(2, "0");
    let sen = whole * 100 + Number(frac);
    if (neg) sen = -sen;
    if (!allowNegative && sen < 0) return { ok: false, error: "Amount cannot be negative." };
    if (!allowZero && sen === 0) return { ok: false, error: "Amount must be greater than RM0.00." };
    return { ok: true, sen };
  }

  function senToInput(sen) {
    if (sen === null || sen === undefined) return "";
    const neg = sen < 0 ? "-" : "";
    const abs = Math.abs(sen);
    return neg + Math.floor(abs / 100) + "." + String(abs % 100).padStart(2, "0");
  }

  function fmtRM(sen, signed = false) {
    if (sen === null || sen === undefined) return "—";
    const neg = sen < 0;
    const abs = Math.abs(sen);
    const body = Math.floor(abs / 100).toLocaleString("en-MY") + "." + String(abs % 100).padStart(2, "0");
    if (neg) return "-RM" + body;
    return (signed && sen > 0 ? "+RM" : "RM") + body;
  }

  function parseIsoDate(str) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(str || ""))) return null;
    const [y, m, d] = str.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    if (dt.getUTCFullYear() !== y || dt.getUTCMonth() + 1 !== m || dt.getUTCDate() !== d) return null;
    return dt;
  }

  function addDaysIso(iso, days) {
    const dt = parseIsoDate(iso);
    if (!dt) return iso;
    dt.setUTCDate(dt.getUTCDate() + days);
    return dt.toISOString().slice(0, 10);
  }

  function diffDays(isoA, isoB) {
    const a = parseIsoDate(isoA);
    const b = parseIsoDate(isoB);
    if (!a || !b) return -1;
    return Math.round((a.getTime() - b.getTime()) / 86400000);
  }

  function fmtDate(iso) {
    const dt = parseIsoDate(iso);
    if (!dt) return iso || "—";
    return dt.getUTCDate() + " " + MONTHS[dt.getUTCMonth() + 1] + " " + dt.getUTCFullYear();
  }

  function fmtShortRange(startIso, endIso) {
    const s = parseIsoDate(startIso);
    const e = parseIsoDate(endIso);
    if (!s || !e) return startIso + " – " + endIso;
    if (s.getUTCFullYear() === e.getUTCFullYear() && s.getUTCMonth() === e.getUTCMonth()) {
      return s.getUTCDate() + " – " + e.getUTCDate() + " " + MONTHS[e.getUTCMonth() + 1];
    }
    if (s.getUTCFullYear() === e.getUTCFullYear()) {
      return s.getUTCDate() + " " + MONTHS[s.getUTCMonth() + 1] + " – " + e.getUTCDate() + " " + MONTHS[e.getUTCMonth() + 1];
    }
    return fmtDate(startIso) + " – " + fmtDate(endIso);
  }

  function weekRanges(startIso) {
    const out = [];
    for (let w = 1; w <= 14; w++) {
      const ws = addDaysIso(startIso, (w - 1) * 7);
      const we = addDaysIso(ws, 6);
      out.push({ week: w, start_date: ws, end_date: we, label: fmtShortRange(ws, we) });
    }
    return out;
  }

  function weeklyPlan(plannedSen) {
    const q = Math.floor(plannedSen / 14);
    const r = plannedSen % 14;
    return Array.from({ length: 14 }, (_, i) => q + (i < r ? 1 : 0));
  }

  /* Web Crypto SHA-256 (exact parity with backend deduplication) */
  function normalizeText(val) {
    return String(val || "").normalize("NFKC").toLowerCase().trim().replace(/\s+/g, " ");
  }

  async function sha256Hex(input) {
    const bytes = input instanceof Uint8Array ? input : new TextEncoder().encode(String(input));
    if (window.crypto && window.crypto.subtle) {
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
    }
    // Lightweight fallback hash only if non-secure context lacks crypto.subtle.
    let h = 2166136261;
    for (let i = 0; i < bytes.length; i++) {
      h ^= bytes[i];
      h = Math.imul(h, 16777619);
    }
    return ("00000000" + (h >>> 0).toString(16)).slice(-8);
  }

  async function computeTransactionHash(merchant, dateIso, amountSen) {
    const payload = JSON.stringify(["v1", normalizeText(merchant), dateIso, Number(amountSen), "MYR"]);
    return sha256Hex(payload);
  }

  async function computeInvoiceKey(merchant, invoiceId) {
    const inv = normalizeText(invoiceId);
    if (!inv) return null;
    return sha256Hex(JSON.stringify(["inv-v1", normalizeText(merchant), inv]));
  }

  async function ensureSeedHashes() {
    let changed = false;
    for (const e of state.expenses) {
      if (!e.duplicate_hash) {
        e.duplicate_hash = await computeTransactionHash(e.merchant_name, e.transaction_date, e.total_sen);
        changed = true;
      }
    }
    if (changed) saveState(state);
  }

  function findDuplicateCandidates(dupHash, invKey, excludeTxId = null) {
    return state.expenses.filter((e) => {
      if (excludeTxId !== null && e.transaction_id === excludeTxId) return false;
      const hashMatch = e.duplicate_hash && e.duplicate_hash === dupHash;
      const invMatch = invKey && e.invoice_key && e.invoice_key === invKey;
      return hashMatch || invMatch;
    });
  }

  function activeSemester() {
    if (!state.semesters.length) return null;
    return state.semesters.find((s) => s.semester_id === state.active_semester_id) || state.semesters[0];
  }

  function categoriesFor(semesterId) {
    return state.categories.filter((c) => c.semester_id === semesterId);
  }

  function computeDashboard(sem) {
    const sid = sem.semester_id;
    const semFunding = state.funding.filter((f) => f.semester_id === sid);
    const semExpenses = state.expenses.filter((e) => e.semester_id === sid);
    const semCats = categoriesFor(sid);

    const receivedSen = semFunding
      .filter((f) => f.status === "received")
      .reduce((acc, f) => acc + f.amount_sen, 0);
    const pendingSen = semFunding
      .filter((f) => f.status === "pending")
      .reduce((acc, f) => acc + f.amount_sen, 0);
    const actualSen = semExpenses.reduce((acc, e) => acc + e.total_sen, 0);
    const availableSen = sem.rollover_sen + receivedSen - actualSen;
    const plannedTotalSen = semCats.reduce((acc, c) => acc + c.planned_sen, 0);
    const budgetRemainingSen = plannedTotalSen - actualSen;

    const combinedWeeklyPlan = new Array(14).fill(0);
    const categories = semCats.map((cat) => {
      const spent = semExpenses.filter((e) => e.category_id === cat.category_id).reduce((a, e) => a + e.total_sen, 0);
      const rem = cat.planned_sen - spent;
      const dist = weeklyPlan(cat.planned_sen);
      for (let i = 0; i < 14; i++) combinedWeeklyPlan[i] += dist[i];
      const pct = cat.planned_sen > 0 ? Math.min(100, Math.round((spent / cat.planned_sen) * 100)) : (spent > 0 ? 100 : 0);
      return { ...cat, spent_sen: spent, remaining_sen: rem, is_over_plan: rem < 0, pct };
    });

    const weekActual = new Array(14).fill(0);
    semExpenses.forEach((e) => {
      const d = diffDays(e.transaction_date, sem.start_date);
      if (d >= 0 && d <= 97) weekActual[Math.floor(d / 7)] += e.total_sen;
    });

    const maxBar = Math.max(100, ...combinedWeeklyPlan, ...weekActual);
    const weeks = weekRanges(sem.start_date).map((wr, i) => {
      const p = combinedWeeklyPlan[i];
      const a = weekActual[i];
      return {
        ...wr,
        planned_sen: p,
        actual_sen: a,
        remaining_sen: p - a,
        is_over_plan: a > p,
        planned_pct: Math.round((p / maxBar) * 1000) / 10,
        actual_pct: Math.round((a / maxBar) * 1000) / 10,
      };
    });

    const dRef = diffDays(state.as_of_date, sem.start_date);
    const currentWeek = dRef >= 0 && dRef <= 97 ? Math.floor(dRef / 7) + 1 : (dRef > 97 ? 14 : 1);
    const drafts = state.receipts.filter((r) => r.status === "draft");
    const recent = [...semExpenses].sort((a, b) =>
      b.transaction_date.localeCompare(a.transaction_date) || b.transaction_id - a.transaction_id
    ).slice(0, 8);

    return {
      semester: sem,
      current_week: currentWeek,
      current_week_info: weeks[currentWeek - 1],
      received_aid_sen: receivedSen,
      pending_aid_sen: pendingSen,
      actual_expenses_sen: actualSen,
      available_funds_sen: availableSen,
      planned_total_sen: plannedTotalSen,
      budget_remaining_sen: budgetRemainingSen,
      plan_exceeds_received: plannedTotalSen > (sem.rollover_sen + receivedSen),
      categories,
      weeks,
      drafts,
      recent,
    };
  }

  function setFlash(msg, kind = "info") {
    flashMsg = { msg, kind };
  }

  function renderFlash() {
    const el = document.getElementById("flash-area");
    if (!flashMsg) {
      el.innerHTML = "";
      return;
    }
    el.innerHTML = `<div class="alert alert-${escapeHtml(flashMsg.kind)}" role="status">${escapeHtml(flashMsg.msg)}</div>`;
    flashMsg = null;
  }

  function updateNavHighlight(navKey) {
    document.querySelectorAll("[data-nav]").forEach((el) => {
      const active = el.getAttribute("data-nav") === navKey;
      el.classList.toggle("is-active", active);
      if (active) el.setAttribute("aria-current", "page");
      else el.removeAttribute("aria-current");
    });
    const badge = document.getElementById("mobile-term-badge");
    const sem = activeSemester();
    if (badge) badge.textContent = sem ? sem.semester_name : "No semester";
  }

  /* Receipt Canvas Preprocessing & Sample Generator */
  function analyzeImageData(imageData) {
    const { width, height, data } = imageData;
    const gray = new Float32Array(width * height);
    for (let i = 0; i < width * height; i++) {
      const idx = i * 4;
      gray[i] = 0.299 * data[idx] + 0.587 * data[idx + 1] + 0.114 * data[idx + 2];
    }
    // Simple Laplacian variance estimate for blur check
    let sum = 0;
    let sumSq = 0;
    let count = 0;
    for (let y = 1; y < height - 1; y += 2) {
      for (let x = 1; x < width - 1; x += 2) {
        const i = y * width + x;
        const lap = -4 * gray[i] + gray[i - 1] + gray[i + 1] + gray[i - width] + gray[i + width];
        sum += lap;
        sumSq += lap * lap;
        count++;
      }
    }
    const mean = count ? sum / count : 0;
    const variance = count ? Math.max(0, sumSq / count - mean * mean) : 0;

    // Soft contrast grayscale preview
    const enhData = new Uint8ClampedArray(data.length);
    for (let i = 0; i < width * height; i++) {
      const v = Math.min(255, Math.max(0, Math.round((gray[i] - 128) * 1.25 + 128)));
      const idx = i * 4;
      enhData[idx] = v;
      enhData[idx + 1] = v;
      enhData[idx + 2] = v;
      enhData[idx + 3] = 255;
    }
    return { blurScore: Math.round(variance * 10) / 10, enhData };
  }

  async function processUploadedImage(file) {
    const buffer = await file.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    const fileHash = await sha256Hex(bytes);

    const existing = state.receipts.find((r) => r.file_hash === fileHash);
    if (existing) {
      if (existing.status === "confirmed") {
        const linked = state.expenses.find((e) => e.receipt_id === existing.receipt_id);
        setFlash("Exact file match — reopened the already saved expense instead of adding a duplicate.", "info");
        location.hash = linked ? "#expense/" + linked.transaction_id : "#expenses";
        return;
      }
      setFlash("Resumed your existing draft for this exact receipt file.", "info");
      location.hash = "#review/" + existing.receipt_id;
      return;
    }

    const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
    let origUrl = "";
    let enhUrl = "";
    let blurScore = 100;
    let draftFields = {
      merchant_name: "",
      transaction_date: activeSemester()?.start_date || DEMO_AS_OF,
      transaction_time: "",
      invoice_id: "",
      total_sen: null,
      items: [],
      raw_rows: [],
      warnings: { total_rm: "Enter the total printed on the receipt." },
    };

    if (isPdf) {
      const ascii = new TextDecoder("latin1").decode(bytes);
      const matches = (ascii.match(/\(([^()]{3,80})\)/g) || []).map((m) => m.slice(1, -1)).slice(0, 20);
      draftFields.raw_rows = matches.length ? matches : ["PDF uploaded. Full PyMuPDF + RapidOCR extraction runs in the local Python server / Codespaces."];
      const totalMatch = matches.join(" ").match(/(?:TOTAL|RM)\s*[:.]?\s*(\d+\.\d{2})/i);
      if (totalMatch) {
        draftFields.total_sen = parseRmToSen(totalMatch[1]).sen;
        delete draftFields.warnings.total_rm;
      }
      const c = document.createElement("canvas");
      c.width = 440; c.height = 240;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, c.width, c.height);
      ctx.strokeStyle = "#9EB1BC"; ctx.strokeRect(10, 10, c.width - 20, c.height - 20);
      ctx.fillStyle = "#172B38"; ctx.font = "bold 18px sans-serif";
      ctx.fillText("PDF Receipt Uploaded", 28, 52);
      ctx.font = "14px sans-serif"; ctx.fillStyle = "#485E6B";
      ctx.fillText(file.name.slice(0, 40), 28, 84);
      ctx.fillText("Enter details below or open in Codespaces", 28, 122);
      ctx.fillText("for full PyMuPDF + RapidOCR extraction.", 28, 146);
      origUrl = c.toDataURL("image/png");
      enhUrl = origUrl;
    } else {
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      const img = await new Promise((resolve, reject) => {
        const i = new Image();
        i.onload = () => resolve(i);
        i.onerror = () => reject(new Error("Could not decode image file."));
        i.src = dataUrl;
      });
      const scale = Math.min(1, 900 / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(img.width * scale));
      c.height = Math.max(1, Math.round(img.height * scale));
      const ctx = c.getContext("2d");
      ctx.drawImage(img, 0, 0, c.width, c.height);
      origUrl = c.toDataURL("image/jpeg", 0.8);

      const imgData = ctx.getImageData(0, 0, c.width, c.height);
      const analysis = analyzeImageData(imgData);
      blurScore = analysis.blurScore;
      ctx.putImageData(new ImageData(analysis.enhData, c.width, c.height), 0, 0);
      enhUrl = c.toDataURL("image/jpeg", 0.8);
      if (blurScore < 60) {
        draftFields.warnings.general = `Image appears blurred (sharpness ${blurScore}). Compare with the original or enter values manually.`;
      }
      draftFields.raw_rows = [
        "Browser preview ready (Laplacian sharpness estimate: " + blurScore + ").",
        "Note: Full offline RapidOCR text extraction runs in the local Flask server / GitHub Codespaces.",
      ];
    }

    createDraftRecord(file.name, fileHash, origUrl, enhUrl, blurScore, draftFields);
  }

  async function runSampleReceipt() {
    const c = document.createElement("canvas");
    c.width = 480; c.height = 420;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.strokeStyle = "#172B38";
    ctx.lineWidth = 2;
    ctx.strokeRect(14, 14, c.width - 28, c.height - 28);
    ctx.fillStyle = "#111827";
    const lines = [
      ["bold 22px monospace", "CAMPUS CAFE SDN BHD", 58],
      ["15px monospace", "INVOICE NO: INV-2026-88", 92],
      ["15px monospace", "DATE: 28/10/2026  12:15", 118],
      ["15px monospace", "-----------------------------", 148],
      ["16px monospace", "1x Nasi Lemak           12.50", 184],
      ["16px monospace", "1x Ayam Goreng          16.00", 216],
      ["15px monospace", "-----------------------------", 248],
      ["16px monospace", "SUBTOTAL                28.50", 282],
      ["bold 18px monospace", "TOTAL                 RM28.50", 322],
      ["13px monospace", "Thank you · Sample FYP1 Receipt", 370],
    ];
    lines.forEach(([font, text, y]) => {
      ctx.font = font;
      ctx.fillText(text, 34, y);
    });
    const origUrl = c.toDataURL("image/png");
    const imgData = ctx.getImageData(0, 0, c.width, c.height);
    const analysis = analyzeImageData(imgData);
    ctx.putImageData(new ImageData(analysis.enhData, c.width, c.height), 0, 0);
    const enhUrl = c.toDataURL("image/png");

    const fileHash = await sha256Hex("sample-campus-cafe-inv-2026-88-2850");
    const existing = state.receipts.find((r) => r.file_hash === fileHash);
    if (existing) {
      if (existing.status === "confirmed") {
        const linked = state.expenses.find((e) => e.receipt_id === existing.receipt_id);
        setFlash("Exact file match — this sample receipt is already saved! Opened existing expense.", "info");
        location.hash = linked ? "#expense/" + linked.transaction_id : "#expenses";
        return;
      }
      setFlash("Resumed existing draft for the sample receipt.", "info");
      location.hash = "#review/" + existing.receipt_id;
      return;
    }

    createDraftRecord("sample_campus_cafe_rm28_50.png", fileHash, origUrl, enhUrl, analysis.blurScore, {
      merchant_name: "Campus Café",
      transaction_date: "2026-10-28",
      transaction_time: "12:15",
      invoice_id: "INV-2026-88",
      category_id: state.categories.find((cat) => cat.semester_id === activeSemester()?.semester_id && cat.category_name === "Food")?.category_id || "",
      total_sen: 2850,
      items: [
        { description: "Nasi Lemak", quantity: "1", line_total_sen: 1250 },
        { description: "Ayam Goreng", quantity: "1", line_total_sen: 1600 },
      ],
      raw_rows: lines.map((l) => l[1]),
      warnings: {},
    });
  }

  function createDraftRecord(filename, fileHash, origUrl, enhUrl, blurScore, draftFields) {
    const id = state.next_id.receipt++;
    state.receipts.push({
      receipt_id: id,
      original_filename: filename,
      file_hash: fileHash,
      orig_url: origUrl,
      enh_url: enhUrl,
      blur_score: blurScore,
      status: "draft",
      draft_revision: 1,
      draft: draftFields,
    });
    saveState(state);
    location.hash = "#review/" + id;
  }

  /* Views */
  function renderHome(root) {
    updateNavHighlight("home");
    const sem = activeSemester();
    if (!sem) {
      root.innerHTML = `
        <div class="panel empty-state">
          <h1 class="page-title">Welcome to PocketLedger AI</h1>
          <p class="page-subtitle" style="max-width:48ch; margin:0.6rem auto 1.25rem;">
            Track received funding, pending aid, scanned receipts, and spending across a continuous 14-week semester.
          </p>
          <div class="btn-row" style="justify-content:center;">
            <a class="btn btn-primary" href="#semesters">Set up semester</a>
            <button type="button" class="btn btn-secondary" data-reset-demo>Load Week 4 IIUM sample data</button>
          </div>
        </div>`;
      return;
    }
    const dash = computeDashboard(sem);
    const totalPct = dash.planned_total_sen > 0 ? Math.min(100, Math.round((dash.actual_expenses_sen / dash.planned_total_sen) * 100)) : 0;
    const isShortfall = dash.available_funds_sen < 0;
    const isOverBudget = dash.budget_remaining_sen < 0;
    const semOpts = state.semesters.length > 1
      ? `<select id="dash-sem-switch" aria-label="Select semester">${state.semesters.map((s) =>
          `<option value="${s.semester_id}" ${s.semester_id === sem.semester_id ? "selected" : ""}>${escapeHtml(s.semester_name)}${s.status === "closed" ? " (Closed)" : ""}</option>`
        ).join("")}</select>`
      : "";

    root.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">${escapeHtml(sem.semester_name)}</h1>
          <p class="page-subtitle"><strong>Budget week ${dash.current_week} of 14</strong> · ${escapeHtml(dash.current_week_info.label)} · ${fmtDate(sem.start_date)} – ${fmtDate(sem.end_date)}</p>
        </div>
        ${semOpts}
      </div>
      ${sem.status === "closed" ? `<div class="alert alert-warning"><strong>Closed · Read-only.</strong> This semester has ended.</div>` : ""}
      <section class="panel">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; gap:0.75rem;">
          <div>
            <p class="stat-label">Available now (as of ${fmtDate(state.as_of_date)})</p>
            <p class="available-amount ${isShortfall ? "is-shortfall" : ""}">${fmtRM(dash.available_funds_sen)}</p>
            ${isShortfall ? `<span class="badge badge-error">${fmtRM(Math.abs(dash.available_funds_sen))} cash shortfall</span>` : ""}
          </div>
          <div style="text-align:right;">
            <p class="stat-label">Pending aid (excluded)</p>
            <p class="stat-value money">${fmtRM(dash.pending_aid_sen)}</p>
            <span class="badge badge-pending">Pending</span>
          </div>
        </div>
        <details style="margin-top:0.65rem;">
          <summary>How available funds is calculated</summary>
          <div class="table-wrap" style="margin-top:0.4rem;">
            <table><tbody>
              <tr><td>Opening rollover</td><td class="amount-right">${fmtRM(sem.rollover_sen)}</td></tr>
              <tr><td>Received aid</td><td class="amount-right">+${fmtRM(dash.received_aid_sen)}</td></tr>
              <tr><td>Confirmed spending</td><td class="amount-right">-${fmtRM(dash.actual_expenses_sen)}</td></tr>
              <tr><th>Available funds</th><th class="amount-right">${fmtRM(dash.available_funds_sen)}</th></tr>
            </tbody></table>
          </div>
        </details>
        <div class="btn-row" style="margin-top:1rem;">
          <a class="btn btn-primary" href="#scan">Scan receipt</a>
          <a class="btn btn-secondary" href="#manual">Add manually</a>
        </div>
      </section>
      ${dash.plan_exceeds_received ? `<div class="alert alert-warning"><strong>Plan exceeds received funds.</strong> Planned budget (${fmtRM(dash.planned_total_sen)}) exceeds rollover + received aid (${fmtRM(sem.rollover_sen + dash.received_aid_sen)}).</div>` : ""}
      ${dash.drafts.length ? `<div class="alert alert-info"><strong>${dash.drafts.length} draft receipt${dash.drafts.length > 1 ? "s" : ""} awaiting review.</strong> Drafts contribute RM0.00 until confirmed. <a href="#review/${dash.drafts[0].receipt_id}">Resume review</a></div>` : ""}
      <section class="panel">
        <div style="display:flex; justify-content:space-between; align-items:baseline; flex-wrap:wrap; gap:0.5rem;">
          <h2 class="section-title" style="margin:0;">Semester spending</h2>
          <a href="#budget">Open 14-week budget</a>
        </div>
        <p style="margin:0.4rem 0 0.15rem; font-size:1.05rem;">
          <strong class="money">${fmtRM(dash.actual_expenses_sen)}</strong> of <span class="money">${fmtRM(dash.planned_total_sen)}</span> planned
        </p>
        <p class="stat-label">
          <strong>Budget remaining:</strong>
          <span class="money ${isOverBudget ? "badge badge-error" : ""}">${fmtRM(dash.budget_remaining_sen)}</span>
          (${isOverBudget ? fmtRM(Math.abs(dash.budget_remaining_sen)) + " over plan" : fmtRM(dash.budget_remaining_sen) + " remaining"})
        </p>
        <div class="bar-track"><div class="bar-fill ${isOverBudget ? "is-over" : ""}" style="width:${totalPct}%;"></div></div>
      </section>
      <section class="panel">
        <div style="display:flex; justify-content:space-between; align-items:baseline; margin-bottom:0.4rem;">
          <h2 class="section-title" style="margin:0;">Recent expenses</h2>
          <a href="#expenses">View all</a>
        </div>
        ${dash.recent.length ? `<ul class="list-rows">${dash.recent.map((e) => {
          const cat = state.categories.find((c) => c.category_id === e.category_id);
          return `<li class="list-row"><a class="list-row-link" href="#expense/${e.transaction_id}">
            <div><div style="font-weight:600;">${escapeHtml(e.merchant_name)}</div>
            <div class="list-row-meta">${fmtDate(e.transaction_date)} · ${escapeHtml(cat ? cat.category_name : "—")} · ${e.entry_source === "scan" ? "Receipt" : "Manual"}</div></div>
            <div class="amount-right" style="font-weight:650;">${fmtRM(e.total_sen)}</div>
          </a></li>`;
        }).join("")}</ul>` : `<p class="stat-label">No confirmed expenses yet.</p>`}
      </section>
    `;
    const sw = document.getElementById("dash-sem-switch");
    if (sw) sw.addEventListener("change", () => { state.active_semester_id = Number(sw.value); saveState(state); render(); });
  }

  function renderScan(root) {
    updateNavHighlight("add");
    root.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Scan or upload receipt</h1>
          <p class="page-subtitle">Runs SHA-256 duplicate check and canvas preview locally in your browser. Try the sample receipt for a quick walkthrough.</p>
        </div>
      </div>
      <section class="panel">
        <div class="btn-row" style="margin-bottom:1rem;">
          <button type="button" class="btn btn-primary" id="btn-sample-receipt">Try sample receipt (Campus Café · RM28.50)</button>
          <a class="btn btn-secondary" href="#manual">No receipt? Enter manually</a>
        </div>
        <div class="field">
          <label for="scan-file-input">Or upload your own receipt (JPG, PNG, or PDF · max 16 MiB)</label>
          <input id="scan-file-input" type="file" accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf" capture="environment">
          <p class="field-hint">Exact file duplicates immediately reopen the existing expense or draft.</p>
        </div>
        <div id="scan-error"></div>
      </section>
      <section class="panel panel-muted">
        <h2 class="section-title">Need full RapidOCR + PyMuPDF?</h2>
        <p class="field-hint" style="margin:0;">
          Run the local Python server (<code>python app.py</code>) or open this repo in <a href="https://codespaces.new/Hikari9Riki/pocketledger-fyp1" target="_blank" rel="noopener">GitHub Codespaces</a> to run RapidOCR + ONNX Runtime on real receipt photos and multi-page PDFs.
        </p>
      </section>`;
    document.getElementById("btn-sample-receipt").addEventListener("click", () => runSampleReceipt());
    document.getElementById("scan-file-input").addEventListener("change", async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      if (file.size > MAX_BYTES) {
        document.getElementById("scan-error").innerHTML = `<div class="alert alert-error">File exceeds the 16 MiB limit.</div>`;
        return;
      }
      try {
        await processUploadedImage(file);
      } catch (err) {
        document.getElementById("scan-error").innerHTML = `<div class="alert alert-error">${escapeHtml(err.message || "Could not read file.")}</div>`;
      }
    });
  }

  function renderReview(root, receiptId, extraState = null) {
    updateNavHighlight("expenses");
    const rec = state.receipts.find((r) => r.receipt_id === receiptId);
    if (!rec) { setFlash("Receipt draft not found.", "error"); location.hash = "#expenses"; return; }
    if (rec.status === "confirmed") {
      const linked = state.expenses.find((e) => e.receipt_id === receiptId);
      location.hash = linked ? "#expense/" + linked.transaction_id : "#expenses";
      return;
    }
    const sem = activeSemester();
    if (!sem) { setFlash("Create a semester first.", "info"); location.hash = "#semesters"; return; }
    const cats = categoriesFor(sem.semester_id);
    const d = extraState?.values || {
      merchant_name: rec.draft.merchant_name || "",
      transaction_date: rec.draft.transaction_date || sem.start_date,
      transaction_time: rec.draft.transaction_time || "",
      invoice_id: rec.draft.invoice_id || "",
      category_id: String(rec.draft.category_id || (cats[0]?.category_id ?? "")),
      total_rm: rec.draft.total_sen !== null && rec.draft.total_sen !== undefined ? senToInput(rec.draft.total_sen) : "",
      items: rec.draft.items || [],
      memo: rec.draft.memo || "",
      allow_dup: false,
      dup_reason: "",
    };
    const warnings = rec.draft.warnings || {};
    const fieldErrors = extraState?.fieldErrors || {};
    const dups = extraState?.candidates || [];
    const formError = extraState?.formError || "";

    root.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Review receipt <span class="badge badge-draft">Draft</span></h1>
          <p class="page-subtitle">${escapeHtml(rec.original_filename)} · Drafts contribute RM0.00 until saved.</p>
        </div>
        <a class="btn btn-secondary btn-sm" href="#scan">Upload another</a>
      </div>
      ${formError ? `<div class="alert alert-error" role="alert">${escapeHtml(formError)}</div>` : ""}
      ${warnings.general ? `<div class="alert alert-warning">${escapeHtml(warnings.general)}</div>` : ""}
      ${dups.length ? `
        <div class="dup-card" role="alert">
          <h2 class="section-title" style="margin-bottom:0.35rem;">Possible repeat purchase detected</h2>
          ${dups.map((c) => `
            <div class="dup-compare">
              <div style="display:flex; justify-content:space-between;"><strong>${escapeHtml(c.merchant_name)}</strong><strong class="money">${fmtRM(c.total_sen)}</strong></div>
              <div class="list-row-meta">${fmtDate(c.transaction_date)}${c.transaction_time ? " · " + escapeHtml(c.transaction_time) : ""}${c.invoice_id ? " · Ref: " + escapeHtml(c.invoice_id) : ""}</div>
              <a class="btn btn-secondary btn-sm" style="margin-top:0.35rem;" href="#expense/${c.transaction_id}">View saved expense</a>
            </div>`).join("")}
        </div>` : ""}
      <div class="review-layout">
        <aside id="pages-viewer" class="receipt-viewer-pane">
          <div class="receipt-viewer-card">
            <div class="viewer-toolbar">
              <div class="btn-row" style="gap:0.35rem;">
                <button type="button" class="btn ${activeViewerState.variant === "original" ? "btn-primary" : "btn-secondary"} btn-sm" data-pv="original">Original</button>
                <button type="button" class="btn ${activeViewerState.variant === "enhanced" ? "btn-primary" : "btn-secondary"} btn-sm" data-pv="enhanced">Enhanced</button>
              </div>
              <div class="btn-row" style="gap:0.35rem;">
                <button type="button" class="btn btn-secondary btn-sm" id="pv-out">-</button>
                <button type="button" class="btn btn-secondary btn-sm" id="pv-reset">100%</button>
                <button type="button" class="btn btn-secondary btn-sm" id="pv-in">+</button>
                <button type="button" class="btn btn-secondary btn-sm viewer-close-btn" id="pv-close">Close</button>
              </div>
            </div>
            <div class="viewer-stage">
              <img id="pv-img" src="${activeViewerState.variant === "enhanced" ? rec.enh_url : rec.orig_url}" style="width:${activeViewerState.zoom}%; max-width:${activeViewerState.zoom > 100 ? "none" : "100%"};" alt="Receipt preview">
            </div>
            <p class="field-hint" style="margin-top:0.45rem;">Sharpness: ${rec.blur_score}</p>
          </div>
        </aside>
        <section class="panel">
          <form id="rv-form">
            <div class="field ${fieldErrors.merchant_name ? "has-error" : ""}">
              <label for="rv-merchant">Merchant name</label>
              <input id="rv-merchant" type="text" required value="${escapeHtml(d.merchant_name)}">
              ${fieldErrors.merchant_name ? `<p class="field-error">${escapeHtml(fieldErrors.merchant_name)}</p>` : ""}
            </div>
            <div class="grid-2">
              <div class="field ${fieldErrors.transaction_date ? "has-error" : ""}">
                <label for="rv-date">Purchase date</label>
                <input id="rv-date" type="date" required value="${escapeHtml(d.transaction_date)}">
                ${fieldErrors.transaction_date ? `<p class="field-error">${escapeHtml(fieldErrors.transaction_date)}</p>` : ""}
              </div>
              <div class="field ${fieldErrors.category_id ? "has-error" : ""}">
                <label for="rv-cat">Category</label>
                <select id="rv-cat" required>
                  ${cats.map((c) => `<option value="${c.category_id}" ${String(d.category_id) === String(c.category_id) ? "selected" : ""}>${escapeHtml(c.category_name)}</option>`).join("")}
                </select>
              </div>
            </div>
            <div class="field ${fieldErrors.total_rm ? "has-error" : (warnings.total_rm ? "has-warning" : "")}">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.3rem;">
                <label for="rv-total" style="margin:0;">Printed total</label>
                <button type="button" class="btn btn-secondary btn-sm mobile-only" id="pv-open">View original</button>
              </div>
              <div class="money-input-wrap">
                <span class="money-prefix">RM</span>
                <input id="rv-total" type="text" inputmode="decimal" required placeholder="Enter printed total" value="${escapeHtml(d.total_rm)}">
              </div>
              ${fieldErrors.total_rm ? `<p class="field-error">${escapeHtml(fieldErrors.total_rm)}</p>` : (warnings.total_rm ? `<p class="field-warning">${escapeHtml(warnings.total_rm)}</p>` : "")}
            </div>
            <div class="grid-2">
              <div class="field ${fieldErrors.invoice_id ? "has-error" : ""}">
                <label for="rv-inv">Invoice / reference (optional)</label>
                <input id="rv-inv" type="text" value="${escapeHtml(d.invoice_id)}">
                ${fieldErrors.invoice_id ? `<p class="field-error">${escapeHtml(fieldErrors.invoice_id)}</p>` : ""}
              </div>
              <div class="field ${fieldErrors.transaction_time ? "has-error" : ""}">
                <label for="rv-time">Purchase time (HH:MM)</label>
                <input id="rv-time" type="text" placeholder="12:15" value="${escapeHtml(d.transaction_time)}">
                ${fieldErrors.transaction_time ? `<p class="field-error">${escapeHtml(fieldErrors.transaction_time)}</p>` : ""}
              </div>
            </div>
            ${dups.length ? `
              <div class="panel panel-muted" style="border-color:var(--pending-fg);">
                <div class="checkbox-row">
                  <input id="rv-allow-dup" type="checkbox" ${d.allow_dup ? "checked" : ""}>
                  <label for="rv-allow-dup" style="margin:0;">Save as separate purchase (verified distinct time or reference)</label>
                </div>
                <div class="field ${fieldErrors.dup_reason ? "has-error" : ""}" style="margin-bottom:0;">
                  <label for="rv-dup-reason">Reason</label>
                  <input id="rv-dup-reason" type="text" placeholder="e.g. Separate dinner" value="${escapeHtml(d.dup_reason || "")}">
                  ${fieldErrors.dup_reason ? `<p class="field-error">${escapeHtml(fieldErrors.dup_reason)}</p>` : ""}
                </div>
              </div>` : ""}
            <details style="margin:0.7rem 0;" ${d.items.length ? "open" : ""}>
              <summary>Line items</summary>
              <p id="rv-math" class="field-hint"></p>
              <div id="rv-items">
                ${d.items.map((it) => `
                  <div class="item-row">
                    <div class="field item-desc-wrap" style="margin:0;"><label>Description</label><input type="text" class="rv-it-desc" value="${escapeHtml(it.description)}"></div>
                    <div class="field" style="margin:0;"><label>Qty</label><input type="text" class="rv-it-qty" value="${escapeHtml(it.quantity || "1")}"></div>
                    <div class="field" style="margin:0;"><label>Line RM</label><input type="text" class="rv-it-line" inputmode="decimal" value="${senToInput(it.line_total_sen)}"></div>
                    <button type="button" class="btn btn-secondary btn-sm" data-rm-it>Remove</button>
                  </div>`).join("")}
              </div>
              <button type="button" class="btn btn-secondary btn-sm" id="rv-add-it">+ Add item row</button>
            </details>
            <div class="field"><label for="rv-memo">Note (optional)</label><input id="rv-memo" type="text" value="${escapeHtml(d.memo || "")}"></div>
            <div class="btn-row">
              <button type="submit" class="btn btn-primary" ${sem.status === "closed" ? "disabled" : ""}>Save expense</button>
              <button type="button" class="btn btn-secondary" id="rv-save-draft">Finish later</button>
              <button type="button" class="btn btn-danger btn-sm" id="rv-discard">Discard draft</button>
            </div>
          </form>
          ${rec.draft.raw_rows?.length ? `<details style="margin-top:0.85rem;"><summary>Raw extracted text</summary><pre style="white-space:pre-wrap; font-size:0.82rem; background:var(--bg-page); padding:0.7rem; border-radius:10px;">${escapeHtml(rec.draft.raw_rows.join("\n"))}</pre></details>` : ""}
        </section>
      </div>`;

    const pane = document.getElementById("pages-viewer");
    const pvImg = document.getElementById("pv-img");
    const syncViewer = () => {
      pvImg.src = activeViewerState.variant === "enhanced" ? rec.enh_url : rec.orig_url;
      pvImg.style.width = activeViewerState.zoom + "%";
      pvImg.style.maxWidth = activeViewerState.zoom > 100 ? "none" : "100%";
      pane.querySelectorAll("[data-pv]").forEach((b) => {
        const active = b.getAttribute("data-pv") === activeViewerState.variant;
        b.classList.toggle("btn-primary", active);
        b.classList.toggle("btn-secondary", !active);
      });
    };
    pane.querySelectorAll("[data-pv]").forEach((b) => b.addEventListener("click", () => { activeViewerState.variant = b.getAttribute("data-pv"); syncViewer(); }));
    document.getElementById("pv-in").addEventListener("click", () => { activeViewerState.zoom = Math.min(250, activeViewerState.zoom + 25); syncViewer(); });
    document.getElementById("pv-out").addEventListener("click", () => { activeViewerState.zoom = Math.max(75, activeViewerState.zoom - 25); syncViewer(); });
    document.getElementById("pv-reset").addEventListener("click", () => { activeViewerState.zoom = 100; syncViewer(); });
    document.getElementById("pv-open")?.addEventListener("click", () => pane.classList.add("is-open"));
    document.getElementById("pv-close")?.addEventListener("click", () => pane.classList.remove("is-open"));

    const readItems = () => Array.from(document.querySelectorAll("#rv-items .item-row")).map((row) => {
      const desc = row.querySelector(".rv-it-desc").value.trim();
      const qty = row.querySelector(".rv-it-qty").value.trim() || "1";
      const lineStr = row.querySelector(".rv-it-line").value.trim();
      const p = parseRmToSen(lineStr, { allowZero: true, allowNegative: true });
      return { description: desc, quantity: qty, line_total_sen: p.ok ? p.sen : null };
    }).filter((it) => it.description || it.line_total_sen !== null);

    const updateMath = () => {
      const items = readItems().filter((i) => i.line_total_sen !== null);
      const sum = items.reduce((a, b) => a + b.line_total_sen, 0);
      const tot = parseRmToSen(document.getElementById("rv-total").value, { allowZero: true });
      const el = document.getElementById("rv-math");
      if (!items.length) el.textContent = "No itemized rows entered.";
      else if (!tot.ok) el.textContent = "Items sum: " + fmtRM(sum);
      else el.textContent = sum === tot.sen ? "Arithmetic matches: " + fmtRM(sum) : `Items sum ${fmtRM(sum)} differs from total ${fmtRM(tot.sen)} by ${fmtRM(tot.sen - sum)}.`;
    };
    updateMath();
    document.getElementById("rv-total").addEventListener("input", updateMath);
    document.getElementById("rv-items").addEventListener("input", updateMath);
    document.getElementById("rv-items").addEventListener("click", (e) => {
      if (e.target.closest("[data-rm-it]")) { e.target.closest(".item-row").remove(); updateMath(); }
    });
    document.getElementById("rv-add-it").addEventListener("click", () => {
      const div = document.createElement("div");
      div.className = "item-row";
      div.innerHTML = `<div class="field item-desc-wrap" style="margin:0;"><label>Description</label><input type="text" class="rv-it-desc"></div>
        <div class="field" style="margin:0;"><label>Qty</label><input type="text" class="rv-it-qty" value="1"></div>
        <div class="field" style="margin:0;"><label>Line RM</label><input type="text" class="rv-it-line" inputmode="decimal"></div>
        <button type="button" class="btn btn-secondary btn-sm" data-rm-it>Remove</button>`;
      document.getElementById("rv-items").appendChild(div);
    });

    const gather = () => ({
      merchant_name: document.getElementById("rv-merchant").value.trim(),
      transaction_date: document.getElementById("rv-date").value.trim(),
      transaction_time: document.getElementById("rv-time").value.trim(),
      invoice_id: document.getElementById("rv-inv").value.trim(),
      category_id: document.getElementById("rv-cat").value,
      total_rm: document.getElementById("rv-total").value.trim(),
      items: readItems(),
      memo: document.getElementById("rv-memo").value.trim(),
      allow_dup: Boolean(document.getElementById("rv-allow-dup")?.checked),
      dup_reason: document.getElementById("rv-dup-reason")?.value.trim() || "",
    });

    document.getElementById("rv-save-draft").addEventListener("click", () => {
      const v = gather();
      const t = parseRmToSen(v.total_rm, { allowZero: true });
      rec.draft = { ...rec.draft, ...v, total_sen: t.ok ? t.sen : null, category_id: Number(v.category_id) || null };
      rec.draft_revision++;
      saveState(state);
      setFlash("Draft saved. Spending has not changed.", "info");
      renderReview(root, receiptId);
    });

    document.getElementById("rv-discard").addEventListener("click", () => {
      if (!confirm("Discard this draft receipt?")) return;
      state.receipts = state.receipts.filter((r) => r.receipt_id !== receiptId);
      saveState(state);
      setFlash("Draft discarded.", "info");
      location.hash = "#expenses";
    });

    document.getElementById("rv-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = gather();
      const res = await commitExpense({ sem, receiptId, values: v });
      if (!res.ok) { renderReview(root, receiptId, { values: v, ...res }); return; }
      setFlash("Saved expense: " + v.merchant_name + ".", "success");
      location.hash = "#expense/" + res.transaction_id;
    });
  }

  async function commitExpense({ sem, receiptId = null, excludeTxId = null, values }) {
    const fieldErrors = {};
    if (sem.status !== "open") return { ok: false, formError: "Closed semesters are read-only.", fieldErrors };
    if (!values.merchant_name) fieldErrors.merchant_name = "Enter a merchant or description.";
    const days = diffDays(values.transaction_date, sem.start_date);
    if (!parseIsoDate(values.transaction_date) || days < 0 || days > 97) {
      fieldErrors.transaction_date = `Date must fall between ${fmtDate(sem.start_date)} and ${fmtDate(sem.end_date)}.`;
    }
    const amt = parseRmToSen(values.total_rm);
    if (!amt.ok) fieldErrors.total_rm = amt.error;
    if (values.transaction_time && !/^([01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$/.test(values.transaction_time)) {
      fieldErrors.transaction_time = "Enter time as HH:MM (24-hour clock).";
    }
    if (Object.keys(fieldErrors).length) {
      return { ok: false, formError: "Please fix the highlighted fields.", fieldErrors };
    }

    const dupHash = await computeTransactionHash(values.merchant_name, values.transaction_date, amt.sen);
    const invKey = await computeInvoiceKey(values.merchant_name, values.invoice_id);
    const candidates = findDuplicateCandidates(dupHash, invKey, excludeTxId);
    let confirmedIdentity = dupHash;
    let resReason = null;

    if (candidates.length) {
      if (!values.allow_dup) {
        return {
          ok: false,
          formError: `A ${fmtRM(amt.sen)} purchase at ${values.merchant_name} is already recorded for ${fmtDate(values.transaction_date)}.`,
          candidates,
          fieldErrors,
        };
      }
      if (!values.dup_reason) {
        return {
          ok: false,
          formError: "Enter a reason to save this as a separate purchase.",
          candidates,
          fieldErrors: { dup_reason: "Explain why this is a separate purchase." },
        };
      }
      if (invKey && candidates.some((c) => c.invoice_key === invKey)) {
        return {
          ok: false,
          formError: `Invoice reference '${values.invoice_id}' is already recorded.`,
          candidates,
          fieldErrors: { invoice_id: "Enter a distinct reference number." },
        };
      }
      const normInv = normalizeText(values.invoice_id);
      const normTime = (values.transaction_time || "").slice(0, 5);
      const existingInvs = new Set(candidates.map((c) => normalizeText(c.invoice_id)));
      const existingTimes = new Set(candidates.map((c) => (c.transaction_time || "").slice(0, 5)).filter(Boolean));
      const distinctInv = Boolean(normInv && !existingInvs.has(normInv));
      const distinctTime = Boolean(normTime && !existingTimes.has(normTime));
      if (!distinctInv && !distinctTime) {
        return {
          ok: false,
          formError: "Provide a distinct purchase time (HH:MM) or distinct reference number.",
          candidates,
          fieldErrors: { transaction_time: "Must differ from the existing record." },
        };
      }
      confirmedIdentity = await sha256Hex(JSON.stringify(["resolved-v1", dupHash, distinctInv ? normInv : "", distinctTime ? normTime : ""]));
      resReason = values.dup_reason;
    }

    if (excludeTxId !== null) {
      const tx = state.expenses.find((e) => e.transaction_id === excludeTxId);
      tx.revision++;
      tx.category_id = Number(values.category_id);
      tx.merchant_name = values.merchant_name;
      tx.transaction_date = values.transaction_date;
      tx.transaction_time = values.transaction_time || null;
      tx.invoice_id = values.invoice_id || null;
      tx.invoice_key = invKey;
      tx.total_sen = amt.sen;
      tx.duplicate_hash = dupHash;
      tx.confirmed_identity = confirmedIdentity;
      tx.duplicate_resolution_reason = resReason;
      tx.memo = values.memo || null;
      saveState(state);
      return { ok: true, transaction_id: tx.transaction_id };
    }

    const newId = state.next_id.expense++;
    if (receiptId !== null) {
      const rec = state.receipts.find((r) => r.receipt_id === receiptId);
      if (rec) rec.status = "confirmed";
    }
    state.expenses.push({
      transaction_id: newId,
      revision: 1,
      semester_id: sem.semester_id,
      category_id: Number(values.category_id),
      receipt_id: receiptId,
      merchant_name: values.merchant_name,
      transaction_date: values.transaction_date,
      transaction_time: values.transaction_time || null,
      invoice_id: values.invoice_id || null,
      invoice_key: invKey,
      total_sen: amt.sen,
      entry_source: receiptId !== null ? "scan" : "manual",
      duplicate_hash: dupHash,
      confirmed_identity: confirmedIdentity,
      duplicate_resolution_reason: resReason,
      memo: values.memo || null,
    });
    saveState(state);
    return { ok: true, transaction_id: newId };
  }

  function renderManual(root, extraState = null) {
    updateNavHighlight("add");
    const sem = activeSemester();
    if (!sem) { location.hash = "#semesters"; return; }
    const cats = categoriesFor(sem.semester_id);
    const d = extraState?.values || { merchant_name: "", transaction_date: state.as_of_date, transaction_time: "", invoice_id: "", category_id: String(cats[0]?.category_id ?? ""), total_rm: "", memo: "", allow_dup: false, dup_reason: "" };
    const fe = extraState?.fieldErrors || {};
    const dups = extraState?.candidates || [];
    root.innerHTML = `
      <div class="page-header">
        <div><h1 class="page-title">Add expense manually</h1><p class="page-subtitle">Checked against the same 3-tier duplicate rules.</p></div>
        <a class="btn btn-secondary btn-sm" href="#scan">Scan receipt instead</a>
      </div>
      ${extraState?.formError ? `<div class="alert alert-error" role="alert">${escapeHtml(extraState.formError)}</div>` : ""}
      ${dups.length ? `<div class="dup-card" role="alert"><h2 class="section-title" style="margin-bottom:0.35rem;">Possible repeat purchase detected</h2>${dups.map((c) => `
        <div class="dup-compare"><div style="display:flex; justify-content:space-between;"><strong>${escapeHtml(c.merchant_name)}</strong><strong class="money">${fmtRM(c.total_sen)}</strong></div>
        <div class="list-row-meta">${fmtDate(c.transaction_date)}${c.transaction_time ? " · " + escapeHtml(c.transaction_time) : ""}${c.invoice_id ? " · Ref: " + escapeHtml(c.invoice_id) : ""}</div>
        <a class="btn btn-secondary btn-sm" style="margin-top:0.35rem;" href="#expense/${c.transaction_id}">View saved expense</a></div>`).join("")}</div>` : ""}
      <section class="panel"><form id="mn-form">
        <div class="field ${fe.merchant_name ? "has-error" : ""}"><label for="mn-merchant">Merchant or description</label><input id="mn-merchant" type="text" required value="${escapeHtml(d.merchant_name)}">${fe.merchant_name ? `<p class="field-error">${escapeHtml(fe.merchant_name)}</p>` : ""}</div>
        <div class="grid-2">
          <div class="field ${fe.transaction_date ? "has-error" : ""}"><label for="mn-date">Purchase date</label><input id="mn-date" type="date" required value="${escapeHtml(d.transaction_date)}"><p class="field-hint">${fmtDate(sem.start_date)} – ${fmtDate(sem.end_date)}</p>${fe.transaction_date ? `<p class="field-error">${escapeHtml(fe.transaction_date)}</p>` : ""}</div>
          <div class="field"><label for="mn-cat">Category</label><select id="mn-cat" required>${cats.map((c) => `<option value="${c.category_id}" ${String(d.category_id) === String(c.category_id) ? "selected" : ""}>${escapeHtml(c.category_name)}</option>`).join("")}</select></div>
        </div>
        <div class="field ${fe.total_rm ? "has-error" : ""}"><label for="mn-total">Amount</label><div class="money-input-wrap"><span class="money-prefix">RM</span><input id="mn-total" type="text" inputmode="decimal" required placeholder="7.50" value="${escapeHtml(d.total_rm)}"></div>${fe.total_rm ? `<p class="field-error">${escapeHtml(fe.total_rm)}</p>` : ""}</div>
        <div class="grid-2">
          <div class="field ${fe.invoice_id ? "has-error" : ""}"><label for="mn-inv">Reference number (optional)</label><input id="mn-inv" type="text" value="${escapeHtml(d.invoice_id)}"></div>
          <div class="field ${fe.transaction_time ? "has-error" : ""}"><label for="mn-time">Purchase time (HH:MM)</label><input id="mn-time" type="text" placeholder="12:15" value="${escapeHtml(d.transaction_time)}"></div>
        </div>
        ${dups.length ? `<div class="panel panel-muted" style="border-color:var(--pending-fg);"><div class="checkbox-row"><input id="mn-allow-dup" type="checkbox" ${d.allow_dup ? "checked" : ""}><label for="mn-allow-dup" style="margin:0;">Save as separate purchase</label></div><div class="field" style="margin:0;"><label for="mn-dup-reason">Reason</label><input id="mn-dup-reason" type="text" value="${escapeHtml(d.dup_reason || "")}"></div></div>` : ""}
        <div class="field"><label for="mn-memo">Note (optional)</label><input id="mn-memo" type="text" value="${escapeHtml(d.memo || "")}"></div>
        <div class="btn-row"><button type="submit" class="btn btn-primary" ${sem.status === "closed" ? "disabled" : ""}>Save expense</button><a class="btn btn-secondary" href="#expenses">Cancel</a></div>
      </form></section>`;
    document.getElementById("mn-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = {
        merchant_name: document.getElementById("mn-merchant").value.trim(),
        transaction_date: document.getElementById("mn-date").value.trim(),
        transaction_time: document.getElementById("mn-time").value.trim(),
        invoice_id: document.getElementById("mn-inv").value.trim(),
        category_id: document.getElementById("mn-cat").value,
        total_rm: document.getElementById("mn-total").value.trim(),
        memo: document.getElementById("mn-memo").value.trim(),
        allow_dup: Boolean(document.getElementById("mn-allow-dup")?.checked),
        dup_reason: document.getElementById("mn-dup-reason")?.value.trim() || "",
      };
      const res = await commitExpense({ sem, values: v });
      if (!res.ok) { renderManual(root, { values: v, ...res }); return; }
      setFlash("Added manual expense: " + v.merchant_name + ".", "success");
      location.hash = "#expense/" + res.transaction_id;
    });
  }

  function renderExpenses(root, query = {}) {
    updateNavHighlight("expenses");
    const sem = activeSemester();
    if (!sem) { location.hash = "#semesters"; return; }
    const cats = categoriesFor(sem.semester_id);
    const weeks = weekRanges(sem.start_date);
    const selWeek = query.week ? Number(query.week) : null;
    const selCat = query.category_id ? Number(query.category_id) : null;
    const list = state.expenses.filter((e) => {
      if (e.semester_id !== sem.semester_id) return false;
      if (selCat && e.category_id !== selCat) return false;
      if (selWeek) {
        const w = weeks[selWeek - 1];
        if (!w || e.transaction_date < w.start_date || e.transaction_date > w.end_date) return false;
      }
      return true;
    }).sort((a, b) => b.transaction_date.localeCompare(a.transaction_date) || b.transaction_id - a.transaction_id);
    const totalSen = list.reduce((a, b) => a + b.total_sen, 0);
    const drafts = state.receipts.filter((r) => r.status === "draft");

    root.innerHTML = `
      <div class="page-header">
        <div><h1 class="page-title">Expenses</h1><p class="page-subtitle">${escapeHtml(sem.semester_name)} · ${fmtDate(sem.start_date)} – ${fmtDate(sem.end_date)}</p></div>
        <div class="btn-row"><a class="btn btn-primary btn-sm" href="#scan">Scan receipt</a><a class="btn btn-secondary btn-sm" href="#manual">Add manually</a></div>
      </div>
      ${drafts.length ? `<section class="panel" style="border-color:var(--pending-fg);"><h2 class="section-title">Drafts awaiting review <span class="badge badge-draft">RM0.00 counted</span></h2><ul class="list-rows">${drafts.map((dr) =>
        `<li class="list-row"><a class="list-row-link" href="#review/${dr.receipt_id}"><div><strong>${escapeHtml(dr.draft.merchant_name || "Unreviewed receipt")}</strong><div class="list-row-meta">${escapeHtml(dr.original_filename)}</div></div><strong class="money">${dr.draft.total_sen !== null && dr.draft.total_sen !== undefined ? fmtRM(dr.draft.total_sen) : "Total needed"}</strong></a></li>`
      ).join("")}</ul></section>` : ""}
      <section class="panel">
        <div class="filter-bar">
          <div class="field"><label for="ex-wk">Budget week</label><select id="ex-wk"><option value="">All 14 weeks</option>${weeks.map((w) => `<option value="${w.week}" ${selWeek === w.week ? "selected" : ""}>Week ${w.week} (${w.label})</option>`).join("")}</select></div>
          <div class="field"><label for="ex-ct">Category</label><select id="ex-ct"><option value="">All categories</option>${cats.map((c) => `<option value="${c.category_id}" ${selCat === c.category_id ? "selected" : ""}>${escapeHtml(c.category_name)}</option>`).join("")}</select></div>
          <div class="btn-row"><button type="button" class="btn btn-primary btn-sm" id="ex-filter-btn">Filter</button>${(selWeek || selCat) ? `<a class="btn btn-secondary btn-sm" href="#expenses">Clear</a>` : ""}</div>
        </div>
      </section>
      <section class="panel">
        <div style="display:flex; justify-content:space-between; align-items:baseline; margin-bottom:0.5rem;">
          <h2 class="section-title" style="margin:0;">Confirmed expenses (${list.length})</h2>
          <strong class="money">${fmtRM(totalSen)}</strong>
        </div>
        ${list.length ? `<ul class="list-rows">${list.map((e) => {
          const cat = state.categories.find((c) => c.category_id === e.category_id);
          const wNum = Math.floor(diffDays(e.transaction_date, sem.start_date) / 7) + 1;
          return `<li class="list-row"><a class="list-row-link" href="#expense/${e.transaction_id}">
            <div><div style="font-weight:600;">${escapeHtml(e.merchant_name)}</div>
            <div class="list-row-meta">${fmtDate(e.transaction_date)} (W${wNum}) · ${escapeHtml(cat ? cat.category_name : "—")} · ${e.entry_source === "scan" ? "Receipt" : "Manual"}${e.transaction_time ? " · " + escapeHtml(e.transaction_time) : ""}${e.invoice_id ? " · Ref: " + escapeHtml(e.invoice_id) : ""}</div></div>
            <div class="amount-right" style="font-weight:650;">${fmtRM(e.total_sen)}</div>
          </a></li>`;
        }).join("")}</ul>` : `<p class="stat-label empty-state">No matching confirmed expenses found.</p>`}
      </section>`;
    document.getElementById("ex-filter-btn").addEventListener("click", () => {
      const w = document.getElementById("ex-wk").value;
      const c = document.getElementById("ex-ct").value;
      const params = new URLSearchParams();
      if (w) params.set("week", w);
      if (c) params.set("category_id", c);
      location.hash = "#expenses" + (params.toString() ? "?" + params.toString() : "");
    });
  }

  function renderExpenseDetail(root, txId, extraState = null) {
    updateNavHighlight("expenses");
    const tx = state.expenses.find((e) => e.transaction_id === txId);
    if (!tx) { setFlash("Expense not found.", "error"); location.hash = "#expenses"; return; }
    const sem = state.semesters.find((s) => s.semester_id === tx.semester_id);
    const cats = categoriesFor(tx.semester_id);
    const rec = tx.receipt_id ? state.receipts.find((r) => r.receipt_id === tx.receipt_id) : null;
    const wNum = Math.floor(diffDays(tx.transaction_date, sem.start_date) / 7) + 1;
    const d = extraState?.values || { merchant_name: tx.merchant_name, transaction_date: tx.transaction_date, transaction_time: tx.transaction_time || "", invoice_id: tx.invoice_id || "", category_id: String(tx.category_id), total_rm: senToInput(tx.total_sen), memo: tx.memo || "", allow_dup: false, dup_reason: "" };
    const dups = extraState?.candidates || [];

    root.innerHTML = `
      <div class="page-header">
        <div><h1 class="page-title">${escapeHtml(tx.merchant_name)}</h1><p class="page-subtitle">${fmtDate(tx.transaction_date)} (Budget week ${wNum} of 14) · Revision ${tx.revision}</p></div>
        <a class="btn btn-secondary btn-sm" href="#expenses">Back to expenses</a>
      </div>
      ${extraState?.formError ? `<div class="alert alert-error" role="alert">${escapeHtml(extraState.formError)}</div>` : ""}
      ${dups.length ? `<div class="dup-card" role="alert"><h2 class="section-title">Possible repeat purchase detected</h2>${dups.map((c) => `<div class="dup-compare"><strong>${escapeHtml(c.merchant_name)}</strong> · ${fmtRM(c.total_sen)} (${fmtDate(c.transaction_date)})</div>`).join("")}</div>` : ""}
      <div class="review-layout">
        <section class="panel">
          <p class="stat-label">Saved amount</p><p class="available-amount">${fmtRM(tx.total_sen)}</p>
          <div style="display:flex; flex-wrap:wrap; gap:0.4rem; margin:0.5rem 0 1rem;">
            <span class="badge badge-received">Confirmed</span>
            <span class="badge badge-neutral">${tx.entry_source === "scan" ? "Scanned receipt" : "Manual entry"}</span>
            ${tx.duplicate_resolution_reason ? `<span class="badge badge-pending">Verified separate purchase</span>` : ""}
          </div>
          ${rec ? `<div style="border-top:1px solid var(--border-subtle); padding-top:0.85rem;"><h2 class="section-title">Attached receipt evidence</h2><div class="viewer-stage"><img src="${rec.orig_url}" alt="Saved receipt"></div><p class="field-hint">${escapeHtml(rec.original_filename)}</p></div>` : ""}
          ${tx.duplicate_resolution_reason ? `<p class="field-hint"><strong>Separate-purchase note:</strong> ${escapeHtml(tx.duplicate_resolution_reason)}</p>` : ""}
        </section>
        <section class="panel">
          <h2 class="section-title">Edit expense</h2>
          ${sem.status === "closed" ? `<p class="stat-label">This semester is closed. Historical expenses are read-only.</p>` : `
            <form id="ed-form">
              <div class="field"><label for="ed-merchant">Merchant name</label><input id="ed-merchant" type="text" required value="${escapeHtml(d.merchant_name)}"></div>
              <div class="grid-2">
                <div class="field"><label for="ed-date">Purchase date</label><input id="ed-date" type="date" required value="${escapeHtml(d.transaction_date)}"></div>
                <div class="field"><label for="ed-cat">Category</label><select id="ed-cat">${cats.map((c) => `<option value="${c.category_id}" ${String(d.category_id) === String(c.category_id) ? "selected" : ""}>${escapeHtml(c.category_name)}</option>`).join("")}</select></div>
              </div>
              <div class="field"><label for="ed-total">Amount</label><div class="money-input-wrap"><span class="money-prefix">RM</span><input id="ed-total" type="text" inputmode="decimal" required value="${escapeHtml(d.total_rm)}"></div></div>
              <div class="grid-2">
                <div class="field"><label for="ed-inv">Invoice / reference</label><input id="ed-inv" type="text" value="${escapeHtml(d.invoice_id)}"></div>
                <div class="field"><label for="ed-time">Purchase time (HH:MM)</label><input id="ed-time" type="text" value="${escapeHtml(d.transaction_time)}"></div>
              </div>
              ${dups.length ? `<div class="panel panel-muted"><div class="checkbox-row"><input id="ed-allow-dup" type="checkbox"><label for="ed-allow-dup" style="margin:0;">Save as separate purchase</label></div><div class="field" style="margin:0;"><label for="ed-dup-reason">Reason</label><input id="ed-dup-reason" type="text"></div></div>` : ""}
              <div class="field"><label for="ed-memo">Note</label><input id="ed-memo" type="text" value="${escapeHtml(d.memo || "")}"></div>
              <button type="submit" class="btn btn-primary">Save changes</button>
            </form>`}
        </section>
      </div>`;
    const form = document.getElementById("ed-form");
    if (form) form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = {
        merchant_name: document.getElementById("ed-merchant").value.trim(),
        transaction_date: document.getElementById("ed-date").value.trim(),
        transaction_time: document.getElementById("ed-time").value.trim(),
        invoice_id: document.getElementById("ed-inv").value.trim(),
        category_id: document.getElementById("ed-cat").value,
        total_rm: document.getElementById("ed-total").value.trim(),
        memo: document.getElementById("ed-memo").value.trim(),
        allow_dup: Boolean(document.getElementById("ed-allow-dup")?.checked),
        dup_reason: document.getElementById("ed-dup-reason")?.value.trim() || "",
      };
      const res = await commitExpense({ sem, excludeTxId: txId, values: v });
      if (!res.ok) { renderExpenseDetail(root, txId, { values: v, ...res }); return; }
      setFlash("Updated saved expense and recalculated semester totals.", "success");
      renderExpenseDetail(root, txId);
    });
  }

  function renderFunding(root) {
    updateNavHighlight("funding");
    const sem = activeSemester();
    if (!sem) { location.hash = "#semesters"; return; }
    const dash = computeDashboard(sem);
    const pending = state.funding.filter((f) => f.semester_id === sem.semester_id && f.status === "pending");
    const received = state.funding.filter((f) => f.semester_id === sem.semester_id && f.status === "received");

    root.innerHTML = `
      <div class="page-header"><div><h1 class="page-title">Student funding aid</h1><p class="page-subtitle">${escapeHtml(sem.semester_name)} · Pending aid stays separate from available funds.</p></div></div>
      <div class="grid-3" style="margin-bottom:1rem;">
        <div class="panel" style="margin:0;"><p class="stat-label">Available now</p><p class="stat-value money ${dash.available_funds_sen < 0 ? "is-shortfall" : ""}">${fmtRM(dash.available_funds_sen)}</p></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Pending aid</p><p class="stat-value money">${fmtRM(dash.pending_aid_sen)}</p><span class="badge badge-pending">Pending</span></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Received aid</p><p class="stat-value money">${fmtRM(dash.received_aid_sen)}</p><span class="badge badge-received">Received</span></div>
      </div>
      <section class="panel">
        <h2 class="section-title">Pending (${pending.length})</h2>
        ${pending.length ? `<ul class="list-rows">${pending.map((f) => `
          <li class="list-row" style="flex-direction:column; align-items:stretch;">
            <div style="display:flex; justify-content:space-between; gap:0.5rem;">
              <div><strong>${escapeHtml(f.source_name)}</strong> <span class="badge badge-pending">Pending</span><div class="list-row-meta">${escapeHtml(f.source_type)}${f.expected_date ? " · Expected " + fmtDate(f.expected_date) : ""}</div></div>
              <strong class="money">${fmtRM(f.amount_sen)}</strong>
            </div>
            ${sem.status === "open" ? `<details style="margin-top:0.35rem;"><summary>Record payment (full or partial)</summary>
              <form class="filter-bar" data-rcv-form="${f.funding_id}" style="margin-top:0.45rem;">
                <div class="field"><label>Amount received (RM)</label><input type="text" inputmode="decimal" class="rcv-amt" required value="${senToInput(f.amount_sen)}"></div>
                <div class="field"><label>Date received</label><input type="date" class="rcv-date" required value="${state.as_of_date}"></div>
                <button type="submit" class="btn btn-primary btn-sm">Record payment</button>
              </form></details>` : ""}
          </li>`).join("")}</ul>` : `<p class="stat-label">No pending funding entries.</p>`}
      </section>
      <section class="panel">
        <h2 class="section-title">Received (${received.length})</h2>
        ${received.length ? `<ul class="list-rows">${received.map((f) => `
          <li class="list-row"><div><strong>${escapeHtml(f.source_name)}</strong> <span class="badge badge-received">Received</span>
          <div class="list-row-meta">${escapeHtml(f.source_type)} · Received ${fmtDate(f.received_date)}${f.parent_funding_id ? " · Partial disbursement" : ""}</div></div>
          <strong class="money">${fmtRM(f.amount_sen)}</strong></li>`).join("")}</ul>` : `<p class="stat-label">No received aid yet.</p>`}
      </section>
      ${sem.status === "open" ? `<section class="panel">
        <h2 class="section-title">Add funding entry</h2>
        <form id="fnd-form">
          <div class="grid-2">
            <div class="field"><label for="fnd-type">Source type</label><select id="fnd-type">${SOURCE_TYPES.map((t) => `<option>${t}</option>`).join("")}</select></div>
            <div class="field"><label for="fnd-name">Source name</label><input id="fnd-name" type="text" required placeholder="e.g. Campus Zakat"></div>
          </div>
          <div class="grid-2">
            <div class="field"><label for="fnd-amt">Amount (RM)</label><input id="fnd-amt" type="text" inputmode="decimal" required placeholder="500.00"></div>
            <div class="field"><label for="fnd-status">Status</label><select id="fnd-status"><option value="pending">Pending</option><option value="received">Received</option></select></div>
          </div>
          <div class="grid-2">
            <div class="field"><label for="fnd-exp">Expected date</label><input id="fnd-exp" type="date"></div>
            <div class="field" id="fnd-rec-wrap" style="display:none;"><label for="fnd-rec">Date received</label><input id="fnd-rec" type="date" value="${state.as_of_date}"></div>
          </div>
          <button type="submit" class="btn btn-primary">Add aid entry</button>
        </form></section>` : ""}`;

    const st = document.getElementById("fnd-status");
    if (st) st.addEventListener("change", () => { document.getElementById("fnd-rec-wrap").style.display = st.value === "received" ? "block" : "none"; });

    root.querySelectorAll("[data-rcv-form]").forEach((form) => {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const fid = Number(form.getAttribute("data-rcv-form"));
        const entry = state.funding.find((f) => f.funding_id === fid);
        const amt = parseRmToSen(form.querySelector(".rcv-amt").value);
        const rDate = form.querySelector(".rcv-date").value;
        if (!amt.ok || !parseIsoDate(rDate)) { setFlash(amt.ok ? "Enter a valid date received." : amt.error, "error"); render(); return; }
        if (amt.sen > entry.amount_sen) { setFlash(`Cannot record ${fmtRM(amt.sen)} because only ${fmtRM(entry.amount_sen)} remains pending.`, "error"); render(); return; }
        if (amt.sen === entry.amount_sen) {
          entry.status = "received";
          entry.received_date = rDate;
          setFlash(`Marked ${fmtRM(amt.sen)} as received.`, "success");
        } else {
          entry.amount_sen -= amt.sen;
          state.funding.push({
            funding_id: state.next_id.funding++,
            semester_id: entry.semester_id,
            parent_funding_id: entry.funding_id,
            source_type: entry.source_type,
            source_name: entry.source_name,
            amount_sen: amt.sen,
            status: "received",
            expected_date: entry.expected_date,
            received_date: rDate,
            memo: entry.memo,
          });
          setFlash(`Recorded partial payment of ${fmtRM(amt.sen)}. ${fmtRM(entry.amount_sen)} remains pending.`, "success");
        }
        saveState(state);
        render();
      });
    });

    const addForm = document.getElementById("fnd-form");
    if (addForm) addForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const amt = parseRmToSen(document.getElementById("fnd-amt").value);
      if (!amt.ok) { setFlash(amt.error, "error"); render(); return; }
      const status = document.getElementById("fnd-status").value;
      state.funding.push({
        funding_id: state.next_id.funding++,
        semester_id: sem.semester_id,
        parent_funding_id: null,
        source_type: document.getElementById("fnd-type").value,
        source_name: document.getElementById("fnd-name").value.trim(),
        amount_sen: amt.sen,
        status,
        expected_date: document.getElementById("fnd-exp").value || null,
        received_date: status === "received" ? document.getElementById("fnd-rec").value : null,
        memo: null,
      });
      saveState(state);
      setFlash(`Added ${status} aid: ${fmtRM(amt.sen)}.`, "success");
      render();
    });
  }

  function renderBudget(root) {
    updateNavHighlight("budget");
    const sem = activeSemester();
    if (!sem) { location.hash = "#semesters"; return; }
    const dash = computeDashboard(sem);
    root.innerHTML = `
      <div class="page-header">
        <div><h1 class="page-title">Semester budget</h1><p class="page-subtitle">${escapeHtml(sem.semester_name)} · 14 continuous weeks including holidays (${fmtDate(sem.start_date)} – ${fmtDate(sem.end_date)})</p></div>
        <a class="btn btn-secondary btn-sm" href="#semesters">Edit allocations &amp; close term</a>
      </div>
      <div class="grid-3" style="margin-bottom:1rem;">
        <div class="panel" style="margin:0;"><p class="stat-label">Term spent</p><p class="stat-value money">${fmtRM(dash.actual_expenses_sen)}</p></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Planned budget</p><p class="stat-value money">${fmtRM(dash.planned_total_sen)}</p></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Budget remaining</p><p class="stat-value money ${dash.budget_remaining_sen < 0 ? "is-shortfall" : ""}">${fmtRM(dash.budget_remaining_sen)}</p>${dash.budget_remaining_sen < 0 ? `<span class="badge badge-error">${fmtRM(Math.abs(dash.budget_remaining_sen))} over plan</span>` : ""}</div>
      </div>
      <section class="panel">
        <h2 class="section-title">14-week plan vs actual</h2>
        <div class="week-chart">${dash.weeks.map((w) => `
          <a class="week-bar-col ${w.week === dash.current_week ? "is-current" : ""}" href="#expenses?week=${w.week}" title="Week ${w.week}: Planned ${fmtRM(w.planned_sen)}, Actual ${fmtRM(w.actual_sen)}">
            <div class="week-bar-pair"><div class="w-planned" style="height:${w.planned_pct}%;"></div><div class="w-actual ${w.is_over_plan ? "is-over" : ""}" style="height:${w.actual_pct}%;"></div></div>
            <span class="w-label">W${w.week}</span>
          </a>`).join("")}</div>
        <div class="chart-legend"><span><span class="legend-swatch legend-planned"></span>Planned</span><span><span class="legend-swatch legend-actual"></span>Actual</span><span><span class="legend-swatch legend-over"></span>Over plan</span></div>
        <details style="margin-top:0.85rem;"><summary>Show 14-week table values</summary><div class="table-wrap" style="margin-top:0.5rem;"><table>
          <thead><tr><th>Week</th><th>Dates</th><th class="amount-right">Planned</th><th class="amount-right">Actual</th><th class="amount-right">Status</th></tr></thead>
          <tbody>${dash.weeks.map((w) => `<tr><td><a href="#expenses?week=${w.week}">Week ${w.week}</a></td><td>${w.label}</td><td class="amount-right">${fmtRM(w.planned_sen)}</td><td class="amount-right">${fmtRM(w.actual_sen)}</td><td class="amount-right">${w.is_over_plan ? `<span class="badge badge-error">${fmtRM(Math.abs(w.remaining_sen))} over plan</span>` : fmtRM(w.remaining_sen) + " left"}</td></tr>`).join("")}</tbody>
        </table></div></details>
      </section>
      <section class="panel">
        <h2 class="section-title">Categories</h2>
        <ul class="list-rows">${dash.categories.map((c) => `
          <li class="list-row" style="flex-direction:column; align-items:stretch;">
            <div style="display:flex; justify-content:space-between;"><strong>${escapeHtml(c.category_name)}</strong><a href="#expenses?category_id=${c.category_id}">View expenses</a></div>
            <div class="list-row-meta"><span class="money">${fmtRM(c.spent_sen)}</span> of <span class="money">${fmtRM(c.planned_sen)}</span> · ${c.is_over_plan ? `<span class="badge badge-error">${fmtRM(Math.abs(c.remaining_sen))} over plan</span>` : `<strong class="money">${fmtRM(c.remaining_sen)}</strong> left`}</div>
            <div class="bar-track"><div class="bar-fill ${c.is_over_plan ? "is-over" : ""}" style="width:${c.pct}%;"></div></div>
          </li>`).join("")}</ul>
      </section>`;
  }

  function renderSemesters(root) {
    updateNavHighlight("budget");
    const sem = activeSemester();
    const cats = sem ? categoriesFor(sem.semester_id) : [];
    const dash = sem ? computeDashboard(sem) : null;
    root.innerHTML = `
      <div class="page-header"><div><h1 class="page-title">Semesters &amp; allocations</h1><p class="page-subtitle">Each semester spans 14 continuous weeks (98 calendar days), including holidays.</p></div></div>
      ${sem ? `
        <section class="panel">
          <h2 class="section-title">${escapeHtml(sem.semester_name)} categories <span class="badge ${sem.status === "open" ? "badge-received" : "badge-neutral"}">${sem.status === "open" ? "Open" : "Closed · Read-only"}</span></h2>
          <form id="cat-form"><div class="table-wrap"><table><thead><tr><th>Category</th><th class="amount-right">14-week plan (RM)</th></tr></thead><tbody>
            ${cats.map((c) => `<tr><td><input type="text" class="cat-name" data-cid="${c.category_id}" value="${escapeHtml(c.category_name)}" ${sem.status === "closed" ? "readonly" : ""} style="width:100%;min-height:40px;padding:0.4rem 0.6rem;border:1px solid #9EB1BC;border-radius:10px;"></td>
            <td class="amount-right"><div class="money-input-wrap"><span class="money-prefix">RM</span><input type="text" class="cat-amt" value="${senToInput(c.planned_sen)}" ${sem.status === "closed" ? "readonly" : ""} style="min-height:40px;padding:0.4rem 0.6rem;border:1px solid #9EB1BC;border-radius:0 10px 10px 0;"></div></td></tr>`).join("")}
          </tbody></table></div>
          ${sem.status === "open" ? `<div class="btn-row" style="margin-top:0.85rem;"><button type="submit" class="btn btn-primary">Save allocations</button></div>` : ""}</form>
        </section>
        ${sem.status === "open" ? `
          <section class="panel">
            <h2 class="section-title">Close semester &amp; roll over balance</h2>
            <p class="field-hint">Current balance: <strong>${fmtRM(dash.available_funds_sen)}</strong>. ${dash.available_funds_sen > 0 ? `Positive funds (${fmtRM(dash.available_funds_sen)}) carry forward once.` : `Shortfall is not carried over.`}</p>
            <form id="close-form" class="grid-3">
              <div class="field"><label for="cl-name">Next semester name</label><input id="cl-name" type="text" required placeholder="Semester 2 2026/2027"></div>
              <div class="field"><label for="cl-start">Next start date</label><input id="cl-start" type="date" required value="${addDaysIso(sem.end_date, 1)}"></div>
              <div class="field" style="display:flex; align-items:end;"><button type="submit" class="btn btn-secondary btn-block">Close semester</button></div>
            </form>
          </section>` : ""}` : ""}
      <section class="panel">
        <h2 class="section-title">Create a new semester</h2>
        <form id="new-sem-form" class="grid-3">
          <div class="field"><label for="ns-name">Semester name</label><input id="ns-name" type="text" required placeholder="Semester 1 2026/2027"></div>
          <div class="field"><label for="ns-start">Start date (+97 days)</label><input id="ns-start" type="date" required value="2026-10-05"></div>
          <div class="field"><label for="ns-roll">Opening rollover (RM)</label><input id="ns-roll" type="text" inputmode="decimal" value="0.00"></div>
          <div class="field"><button type="submit" class="btn btn-primary">Create 14-week semester</button></div>
        </form>
      </section>`;

    document.getElementById("cat-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const rows = e.target.querySelectorAll("tbody tr");
      for (const tr of rows) {
        const nameInp = tr.querySelector(".cat-name");
        const amt = parseRmToSen(tr.querySelector(".cat-amt").value, { allowZero: true });
        if (!amt.ok) { setFlash(amt.error, "error"); render(); return; }
        const cat = state.categories.find((c) => c.category_id === Number(nameInp.getAttribute("data-cid")));
        if (cat) { cat.category_name = nameInp.value.trim() || cat.category_name; cat.planned_sen = amt.sen; }
      }
      saveState(state);
      setFlash("Saved category allocations.", "success");
      location.hash = "#budget";
    });

    document.getElementById("close-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!confirm("Close this semester and transfer positive funds once?")) return;
      const nextStart = document.getElementById("cl-start").value;
      if (nextStart <= sem.end_date) { setFlash(`Next semester must start after ${fmtDate(sem.end_date)}.`, "error"); render(); return; }
      const carry = Math.max(0, dash.available_funds_sen);
      sem.status = "closed";
      const nid = state.next_id.semester++;
      state.semesters.push({ semester_id: nid, semester_name: document.getElementById("cl-name").value.trim(), start_date: nextStart, end_date: addDaysIso(nextStart, 97), rollover_sen: carry, previous_semester_id: sem.semester_id, status: "open" });
      cats.forEach((c) => state.categories.push({ category_id: state.next_id.category++, semester_id: nid, category_name: c.category_name, planned_sen: c.planned_sen }));
      state.active_semester_id = nid;
      saveState(state);
      setFlash(`Semester closed. Carried forward ${fmtRM(carry)}.`, "success");
      location.hash = "#home";
    });

    document.getElementById("new-sem-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const start = document.getElementById("ns-start").value;
      const end = addDaysIso(start, 97);
      if (state.semesters.some((s) => s.start_date <= end && s.end_date >= start)) {
        setFlash("Dates overlap with an existing semester.", "error");
        render();
        return;
      }
      const roll = parseRmToSen(document.getElementById("ns-roll").value, { allowZero: true });
      if (!roll.ok) { setFlash(roll.error, "error"); render(); return; }
      const nid = state.next_id.semester++;
      state.semesters.push({ semester_id: nid, semester_name: document.getElementById("ns-name").value.trim(), start_date: start, end_date: end, rollover_sen: roll.sen, previous_semester_id: null, status: "open" });
      [["Food", 70000], ["Transportation", 20000], ["Academic Materials", 20000], ["Mobile & Data", 10000], ["Personal & Other", 20000]]
        .forEach(([n, p]) => state.categories.push({ category_id: state.next_id.category++, semester_id: nid, category_name: n, planned_sen: p }));
      state.active_semester_id = nid;
      saveState(state);
      setFlash("Created 14-week semester.", "success");
      location.hash = "#home";
    });
  }

  function render() {
    renderFlash();
    const root = document.getElementById("app-view");
    const rawHash = (location.hash || "#home").slice(1);
    const [path, qs] = rawHash.split("?");
    const query = Object.fromEntries(new URLSearchParams(qs || ""));
    if (path === "" || path === "home") renderHome(root);
    else if (path === "scan") renderScan(root);
    else if (path.startsWith("review/")) renderReview(root, Number(path.split("/")[1]));
    else if (path === "manual") renderManual(root);
    else if (path === "expenses") renderExpenses(root, query);
    else if (path.startsWith("expense/")) renderExpenseDetail(root, Number(path.split("/")[1]));
    else if (path === "funding") renderFunding(root);
    else if (path === "budget") renderBudget(root);
    else if (path === "semesters") renderSemesters(root);
    else renderHome(root);
  }

  /* Global controls & sheet */
  const addSheet = document.getElementById("add-sheet");
  document.querySelectorAll("[data-open-add-sheet]").forEach((b) => b.addEventListener("click", () => addSheet.classList.add("is-open")));
  addSheet.querySelectorAll("[data-close-add-sheet]").forEach((b) => b.addEventListener("click", () => addSheet.classList.remove("is-open")));
  addSheet.addEventListener("click", (e) => { if (e.target === addSheet) addSheet.classList.remove("is-open"); });

  document.querySelectorAll("[data-reset-demo], #btn-reset-demo").forEach((b) =>
    b.addEventListener("click", () => {
      saveState(makeDemoState());
      setFlash("Reset to the official Week 4 IIUM sample semester.", "success");
      location.hash = "#home";
      render();
    })
  );
  document.querySelectorAll("[data-empty-start]").forEach((b) =>
    b.addEventListener("click", () => {
      saveState(makeEmptyState());
      setFlash("Cleared browser data for a fresh semester setup.", "info");
      location.hash = "#home";
      render();
    })
  );

  window.addEventListener("hashchange", render);
  ensureSeedHashes().then(render);
})();
