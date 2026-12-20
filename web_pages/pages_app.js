/* PocketLedger · v3 Consumer Interactive App (GitHub Pages) */
(function () {
  "use strict";

  const STORAGE_KEY = "pocketledger_fyp1_v2";
  const MASK_KEY = "pl_hide_amounts";
  const DEMO_AS_OF = "2026-10-28";
  const MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const SOURCE_TYPES = ["PTPTN", "Scholarship", "Zakat", "Family Allowance", "Part-Time Wages", "Other"];
  const MAX_BYTES = 16 * 1024 * 1024;
  const DONUT_R = 78;
  const DONUT_CIRC = 2 * Math.PI * DONUT_R;

  const ICONS = {
    food: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 3v7a2 2 0 0 0 2 2h0a2 2 0 0 0 2-2V3"/><path d="M6 12v9"/><path d="M18 3v18"/><path d="M18 3c-2.5 0-4 3-4 6 0 2 1.5 3.5 4 3.5"/></svg>',
    transport: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="4" width="16" height="13" rx="3"/><path d="M4 11h16"/><circle cx="8" cy="14" r="1"/><circle cx="16" cy="14" r="1"/><path d="M6 17v2M18 17v2"/></svg>',
    academic: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H12v18H6.5A2.5 2.5 0 0 1 4 18.5z"/><path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H12v18h5.5a2.5 2.5 0 0 0 2.5-2.5z"/></svg>',
    mobile: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="7" y="2.5" width="10" height="19" rx="2.2"/><path d="M11 18h2"/></svg>',
    personal: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8h12l1 12H5z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/></svg>',
    other: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/></svg>',
  };

  function catVisual(name) {
    const low = String(name || "").toLowerCase().trim();
    if (/food|meal|dining|cafe|café|makan|lunch|dinner|grocer/.test(low)) return { color: "#006858", tint: "#E5F6ED", icon: ICONS.food, short: "Food" };
    if (/transport|ride|bus|fuel|grab|mrt|lrt|train|travel/.test(low)) return { color: "#1D5FBF", tint: "#EAF1FC", icon: ICONS.transport, short: "Transport" };
    if (/academic|book|print|tuition|study|stationery|lab/.test(low)) return { color: "#6B3FA0", tint: "#F2ECFA", icon: ICONS.academic, short: "Books" };
    if (/mobile|data|internet|phone|telco|wifi|prepaid/.test(low)) return { color: "#0E7490", tint: "#E6F6F9", icon: ICONS.mobile, short: "Data" };
    if (/personal|shop|cloth|care|laundry|health/.test(low)) return { color: "#B45309", tint: "#FEF3C7", icon: ICONS.personal, short: "Personal" };
    return { color: "#526675", tint: "#EDF1F4", icon: ICONS.other, short: String(name || "Other").trim() };
  }

  let state = loadState();
  let flashMsg = null;
  let activeViewerState = { variant: "original", zoom: 100 };
  let isMasked = sessionStorage.getItem(MASK_KEY) === "1";

  function esc(v) {
    return String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function makeDemoState() {
    return {
      version: 2,
      active_semester_id: 1,
      next_id: { semester: 2, category: 6, funding: 3, expense: 7, receipt: 1 },
      as_of_date: DEMO_AS_OF,
      semesters: [
        { semester_id: 1, semester_name: "Semester 1 2026/2027", start_date: "2026-10-05", end_date: "2027-01-10", rollover_sen: 10000, previous_semester_id: null, status: "open" },
      ],
      categories: [
        { category_id: 1, semester_id: 1, category_name: "Food", planned_sen: 70000 },
        { category_id: 2, semester_id: 1, category_name: "Transportation", planned_sen: 20000 },
        { category_id: 3, semester_id: 1, category_name: "Academic Materials", planned_sen: 20000 },
        { category_id: 4, semester_id: 1, category_name: "Mobile & Data", planned_sen: 10000 },
        { category_id: 5, semester_id: 1, category_name: "Personal & Other", planned_sen: 20000 },
      ],
      funding: [
        { funding_id: 1, semester_id: 1, parent_funding_id: null, source_type: "Scholarship", source_name: "University Scholarship", amount_sen: 120000, status: "received", expected_date: "2026-10-05", received_date: "2026-10-05", memo: "" },
        { funding_id: 2, semester_id: 1, parent_funding_id: null, source_type: "PTPTN", source_name: "PTPTN", amount_sen: 200000, status: "pending", expected_date: "2026-11-10", received_date: null, memo: "" },
      ],
      receipts: [],
      expenses: [
        { transaction_id: 1, semester_id: 1, category_id: 1, receipt_id: null, merchant_name: "Mahallah Cafe", transaction_date: "2026-10-07", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 8500, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-1", duplicate_resolution_reason: null, memo: "" },
        { transaction_id: 2, semester_id: 1, category_id: 2, receipt_id: null, merchant_name: "RapidKL Transit", transaction_date: "2026-10-09", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 5000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-2", duplicate_resolution_reason: null, memo: "" },
        { transaction_id: 3, semester_id: 1, category_id: 1, receipt_id: null, merchant_name: "Restoran Maju", transaction_date: "2026-10-14", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 6500, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-3", duplicate_resolution_reason: null, memo: "" },
        { transaction_id: 4, semester_id: 1, category_id: 3, receipt_id: null, merchant_name: "IIUM Bookshop", transaction_date: "2026-10-16", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 6000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-4", duplicate_resolution_reason: null, memo: "" },
        { transaction_id: 5, semester_id: 1, category_id: 1, receipt_id: null, merchant_name: "Campus Bistro", transaction_date: "2026-10-21", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 5000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-5", duplicate_resolution_reason: null, memo: "" },
        { transaction_id: 6, semester_id: 1, category_id: 4, receipt_id: null, merchant_name: "Prepaid Data Plan", transaction_date: "2026-10-22", transaction_time: null, invoice_id: null, invoice_key: null, total_sen: 4000, entry_source: "manual", duplicate_hash: "", confirmed_identity: "seed-6", duplicate_resolution_reason: null, memo: "" },
      ],
    };
  }

  function makeEmptyState() {
    return { version: 2, active_semester_id: null, next_id: { semester: 1, category: 1, funding: 1, expense: 1, receipt: 1 }, as_of_date: DEMO_AS_OF, semesters: [], categories: [], funding: [], receipts: [], expenses: [] };
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) { const p = JSON.parse(raw); if (p && p.version === 2) return p; }
    } catch (_e) {}
    const demo = makeDemoState();
    saveState(demo);
    return demo;
  }

  function saveState(next) {
    state = next;
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(next)); } catch (_e) { setFlash("Storage is full.", "warning"); }
  }

  function parseRmToSen(raw, { allowZero = false, allowNegative = false } = {}) {
    const c = String(raw ?? "").replace(/^(?:MYR|RM)\s*/i, "").replace(/,/g, "").trim();
    if (!c || !/^-?\d+(?:\.\d{1,2})?$/.test(c)) return { ok: false, error: "Enter a valid amount (e.g. 28.50)." };
    const neg = c.startsWith("-");
    const u = neg ? c.slice(1) : c;
    const parts = u.split(".");
    let sen = Number(parts[0]) * 100 + Number((parts[1] || "").padEnd(2, "0"));
    if (neg) sen = -sen;
    if (!allowNegative && sen < 0) return { ok: false, error: "Amount cannot be negative." };
    if (!allowZero && sen === 0) return { ok: false, error: "Enter an amount above RM0.00." };
    return { ok: true, sen };
  }

  function senToInput(sen) {
    if (sen === null || sen === undefined) return "";
    return (sen < 0 ? "-" : "") + Math.floor(Math.abs(sen) / 100) + "." + String(Math.abs(sen) % 100).padStart(2, "0");
  }

  function fmtRM(sen, signed = false) {
    if (sen === null || sen === undefined) return "—";
    const abs = Math.abs(sen);
    const body = Math.floor(abs / 100).toLocaleString("en-MY") + "." + String(abs % 100).padStart(2, "0");
    return (sen < 0 ? "-RM" : (signed && sen > 0 ? "+RM" : "RM")) + body;
  }

  function parseIsoDate(str) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(str || ""))) return null;
    const [y, m, d] = str.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    return dt.getUTCFullYear() === y && dt.getUTCMonth() + 1 === m && dt.getUTCDate() === d ? dt : null;
  }

  function addDaysIso(iso, days) {
    const dt = parseIsoDate(iso);
    if (!dt) return iso;
    dt.setUTCDate(dt.getUTCDate() + days);
    return dt.toISOString().slice(0, 10);
  }

  function diffDays(a, b) {
    const da = parseIsoDate(a); const db = parseIsoDate(b);
    return da && db ? Math.round((da.getTime() - db.getTime()) / 86400000) : -1;
  }

  function fmtDate(iso) {
    const dt = parseIsoDate(iso);
    return dt ? `${dt.getUTCDate()} ${MONTHS[dt.getUTCMonth() + 1]} ${dt.getUTCFullYear()}` : (iso || "—");
  }

  function fmtShortRange(sIso, eIso) {
    const s = parseIsoDate(sIso); const e = parseIsoDate(eIso);
    if (!s || !e) return sIso + " – " + eIso;
    if (s.getUTCFullYear() === e.getUTCFullYear() && s.getUTCMonth() === e.getUTCMonth()) return `${s.getUTCDate()} – ${e.getUTCDate()} ${MONTHS[e.getUTCMonth() + 1]}`;
    if (s.getUTCFullYear() === e.getUTCFullYear()) return `${s.getUTCDate()} ${MONTHS[s.getUTCMonth() + 1]} – ${e.getUTCDate()} ${MONTHS[e.getUTCMonth() + 1]}`;
    return `${fmtDate(sIso)} – ${fmtDate(eIso)}`;
  }

  function weekRanges(startIso) {
    return Array.from({ length: 14 }, (_, i) => {
      const ws = addDaysIso(startIso, i * 7);
      const we = addDaysIso(ws, 6);
      return { week: i + 1, start_date: ws, end_date: we, label: fmtShortRange(ws, we) };
    });
  }

  function weeklyPlan(sen) {
    const q = Math.floor(sen / 14);
    const r = sen % 14;
    return Array.from({ length: 14 }, (_, i) => q + (i < r ? 1 : 0));
  }

  function normalizeText(v) { return String(v || "").normalize("NFKC").toLowerCase().trim().replace(/\s+/g, " "); }

  async function digestHex(input) {
    const bytes = input instanceof Uint8Array ? input : new TextEncoder().encode(String(input));
    if (window.crypto?.subtle) {
      const d = await crypto.subtle.digest("SHA-256", bytes);
      return Array.from(new Uint8Array(d)).map((b) => b.toString(16).padStart(2, "0")).join("");
    }
    let h = 2166136261;
    for (let i = 0; i < bytes.length; i++) { h ^= bytes[i]; h = Math.imul(h, 16777619); }
    return ("00000000" + (h >>> 0).toString(16)).slice(-8);
  }

  async function txKey(m, d, amt) { return digestHex(JSON.stringify(["v1", normalizeText(m), d, Number(amt), "MYR"])); }
  async function invKeyFn(m, inv) { const n = normalizeText(inv); return n ? digestHex(JSON.stringify(["inv-v1", normalizeText(m), n])) : null; }

  async function ensureSeedKeys() {
    let ch = false;
    for (const e of state.expenses) {
      if (!e.duplicate_hash) { e.duplicate_hash = await txKey(e.merchant_name, e.transaction_date, e.total_sen); ch = true; }
    }
    if (ch) saveState(state);
  }

  function activeSemester() {
    if (!state.semesters.length) return null;
    return state.semesters.find((s) => s.semester_id === state.active_semester_id) || state.semesters[0];
  }

  function catsFor(sid) { return state.categories.filter((c) => c.semester_id === sid); }

  function buildDonut(categories) {
    const nz = categories.filter((c) => c.spent_sen > 0).sort((a, b) => b.spent_sen - a.spent_sen);
    if (!nz.length) return { empty: true, total: 0, slices: [] };
    let grouped = [];
    if (nz.length > 5) {
      grouped = nz.slice(0, 5).map((c) => ({ ...c, vis: catVisual(c.category_name) }));
      const rest = nz.slice(5).reduce((a, b) => a + b.spent_sen, 0);
      grouped.push({ category_id: null, category_name: "Other", spent_sen: rest, vis: catVisual("Other") });
    } else {
      grouped = nz.map((c) => ({ ...c, vis: catVisual(c.category_name) }));
    }
    const total = grouped.reduce((a, b) => a + b.spent_sen, 0);
    const gap = grouped.length > 1 ? 3.5 : 0;
    let cum = 0;
    const slices = grouped.map((s, idx) => {
      const frac = s.spent_sen / total;
      const raw = frac * DONUT_CIRC;
      const dash = Math.max(2, raw - gap);
      const out = {
        idx,
        category_id: s.category_id,
        name: s.category_name,
        short: s.vis.short,
        color: s.vis.color,
        spent_sen: s.spent_sen,
        pct: Math.max(1, Math.round(frac * 100)) + "%",
        dashArray: `${dash.toFixed(2)} ${DONUT_CIRC.toFixed(2)}`,
        dashOffset: (-cum).toFixed(2),
        delay: idx * 55,
      };
      cum += raw;
      return out;
    });
    return { empty: false, total, slices };
  }

  function computeDashboard(sem) {
    const sid = sem.semester_id;
    const fnd = state.funding.filter((f) => f.semester_id === sid);
    const exps = state.expenses.filter((e) => e.semester_id === sid);
    const rawCats = catsFor(sid);
    const received = fnd.filter((f) => f.status === "received").reduce((a, b) => a + b.amount_sen, 0);
    const pending = fnd.filter((f) => f.status === "pending").reduce((a, b) => a + b.amount_sen, 0);
    const spent = exps.reduce((a, b) => a + b.total_sen, 0);
    const avail = sem.rollover_sen + received - spent;
    const planned = rawCats.reduce((a, b) => a + b.planned_sen, 0);
    const rem = planned - spent;

    const wPlan = new Array(14).fill(0);
    const categories = rawCats.map((c) => {
      const s = exps.filter((e) => e.category_id === c.category_id).reduce((a, b) => a + b.total_sen, 0);
      weeklyPlan(c.planned_sen).forEach((v, i) => { wPlan[i] += v; });
      return { ...c, spent_sen: s, remaining_sen: c.planned_sen - s, is_over: s > c.planned_sen, pct: c.planned_sen > 0 ? Math.min(100, Math.round((s / c.planned_sen) * 100)) : (s > 0 ? 100 : 0), vis: catVisual(c.category_name) };
    });

    const wAct = new Array(14).fill(0);
    exps.forEach((e) => { const d = diffDays(e.transaction_date, sem.start_date); if (d >= 0 && d <= 97) wAct[Math.floor(d / 7)] += e.total_sen; });
    const maxB = Math.max(100, ...wPlan, ...wAct);
    const weeks = weekRanges(sem.start_date).map((wr, i) => ({
      ...wr, planned_sen: wPlan[i], actual_sen: wAct[i], remaining_sen: wPlan[i] - wAct[i],
      is_over: wAct[i] > wPlan[i], planned_pct: Math.round((wPlan[i] / maxB) * 1000) / 10, actual_pct: Math.round((wAct[i] / maxB) * 1000) / 10,
    }));
    const dRef = diffDays(state.as_of_date, sem.start_date);
    const currentWeek = dRef >= 0 && dRef <= 97 ? Math.floor(dRef / 7) + 1 : (dRef > 97 ? 14 : 1);
    const recent = [...exps].sort((a, b) => b.transaction_date.localeCompare(a.transaction_date) || b.transaction_id - a.transaction_id).slice(0, 8);
    return { sem, currentWeek, weekInfo: weeks[currentWeek - 1], received, pending, spent, avail, planned, rem, categories, donut: buildDonut(categories), weeks, drafts: state.receipts.filter((r) => r.status === "draft"), recent };
  }

  function setFlash(msg, kind = "info") { flashMsg = { msg, kind }; }
  function renderFlash() {
    const el = document.getElementById("flash-area");
    if (!flashMsg) { el.innerHTML = ""; return; }
    el.innerHTML = `<div class="alert alert-${esc(flashMsg.kind)}" role="status"><span>${esc(flashMsg.msg)}</span></div>`;
    flashMsg = null;
  }

  function applyMask() {
    document.querySelectorAll(".money").forEach((el) => {
      if (!el.hasAttribute("data-real-money")) el.setAttribute("data-real-money", el.textContent);
      el.textContent = isMasked ? "RM••••" : el.getAttribute("data-real-money");
    });
    document.querySelectorAll("[data-toggle-mask]").forEach((btn) => {
      btn.setAttribute("aria-pressed", isMasked ? "true" : "false");
      const l = btn.querySelector("[data-mask-label]");
      if (l) l.textContent = isMasked ? "Show" : "Hide";
    });
  }

  function syncNav(key) {
    document.querySelectorAll("[data-nav]").forEach((el) => {
      const a = el.getAttribute("data-nav") === key;
      el.classList.toggle("is-active", a);
      if (a) el.setAttribute("aria-current", "page"); else el.removeAttribute("aria-current");
    });
    const b = document.getElementById("mobile-term-badge");
    const s = activeSemester();
    if (b) b.textContent = s ? s.semester_name : "Start";
  }

  function wireSheets(root) {
    root.querySelectorAll("[data-open-sheet]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sheet = document.getElementById(btn.getAttribute("data-open-sheet"));
        if (!sheet) return;
        if (sheet.id === "receive-sheet") {
          const fid = Number(btn.getAttribute("data-fid"));
          const f = state.funding.find((x) => x.funding_id === fid);
          if (f) {
            sheet.querySelector("#rcv-title").textContent = f.source_name;
            sheet.querySelector("#rcv-hint").textContent = "Pending: " + fmtRM(f.amount_sen);
            sheet.querySelector("#rcv-amt").value = senToInput(f.amount_sen);
            sheet.querySelector("#rcv-form").setAttribute("data-fid", String(fid));
          }
        }
        sheet.classList.add("is-open");
      });
    });
    root.querySelectorAll("[data-close-sheet]").forEach((btn) => {
      btn.addEventListener("click", () => btn.closest(".sheet-backdrop")?.classList.remove("is-open"));
    });
    root.querySelectorAll(".sheet-backdrop").forEach((s) => {
      s.addEventListener("click", (e) => { if (e.target === s) s.classList.remove("is-open"); });
    });
  }

  function alignStripToPill(strip, pill, smooth) {
    if (!strip || !pill) return;
    const stripRect = strip.getBoundingClientRect();
    const pillRect = pill.getBoundingClientRect();
    if (!stripRect.width || !pillRect.width) return;
    const currentLeft = strip.scrollLeft;
    const desiredLeft =
      currentLeft + (pillRect.left - stripRect.left) - (stripRect.width - pillRect.width) / 2;
    const maxScroll = Math.max(0, strip.scrollWidth - strip.clientWidth);
    const targetLeft = Math.max(0, Math.min(maxScroll, desiredLeft));
    if (Math.abs(targetLeft - currentLeft) < 1) return;
    const red = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (smooth && !red && typeof strip.scrollTo === "function") {
      strip.scrollTo({ left: targetLeft, behavior: "smooth" });
    } else {
      strip.scrollLeft = targetLeft;
    }
  }

  function centerActivePills(root, smooth = false) {
    root.querySelectorAll(".snap-strip").forEach((strip) => {
      alignStripToPill(strip, strip.querySelector(".snap-pill.is-active"), smooth);
    });
  }

  /* Canvas Receipt Processing */
  function analyzeImage(imageData) {
    const { width, height, data } = imageData;
    const gray = new Float32Array(width * height);
    for (let i = 0; i < width * height; i++) {
      const idx = i * 4;
      gray[i] = 0.299 * data[idx] + 0.587 * data[idx + 1] + 0.114 * data[idx + 2];
    }
    let sum = 0, sq = 0, cnt = 0;
    for (let y = 1; y < height - 1; y += 2) {
      for (let x = 1; x < width - 1; x += 2) {
        const i = y * width + x;
        const lap = -4 * gray[i] + gray[i - 1] + gray[i + 1] + gray[i - width] + gray[i + width];
        sum += lap; sq += lap * lap; cnt++;
      }
    }
    const mean = cnt ? sum / cnt : 0;
    const variance = cnt ? Math.max(0, sq / cnt - mean * mean) : 0;
    const enh = new Uint8ClampedArray(data.length);
    for (let i = 0; i < width * height; i++) {
      const v = Math.min(255, Math.max(0, Math.round((gray[i] - 128) * 1.25 + 128)));
      const idx = i * 4;
      enh[idx] = enh[idx + 1] = enh[idx + 2] = v; enh[idx + 3] = 255;
    }
    return { isBlurry: variance < 60, enhData: enh };
  }

  async function runSampleReceipt() {
    const c = document.createElement("canvas");
    c.width = 480; c.height = 420;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
    ctx.strokeStyle = "#172B38"; ctx.lineWidth = 2; ctx.strokeRect(14, 14, 452, 392);
    ctx.fillStyle = "#111827";
    const lines = [["bold 22px monospace", "CAMPUS CAFE", 58], ["15px monospace", "REF: INV-2026-88", 92], ["15px monospace", "28 Oct 2026 · 12:15", 118], ["15px monospace", "-----------------------------", 148], ["16px monospace", "1x Nasi Lemak           12.50", 184], ["16px monospace", "1x Ayam Goreng          16.00", 216], ["15px monospace", "-----------------------------", 248], ["bold 18px monospace", "TOTAL                 RM28.50", 296]];
    lines.forEach(([f, t, y]) => { ctx.font = f; ctx.fillText(t, 34, y); });
    const origUrl = c.toDataURL("image/png");
    const an = analyzeImage(ctx.getImageData(0, 0, c.width, c.height));
    ctx.putImageData(new ImageData(an.enhData, c.width, c.height), 0, 0);
    const enhUrl = c.toDataURL("image/png");
    const fileHash = await digestHex("sample-campus-cafe-inv-2026-88-2850");
    const existing = state.receipts.find((r) => r.file_hash === fileHash);
    if (existing) {
      if (existing.status === "confirmed") {
        const tx = state.expenses.find((e) => e.receipt_id === existing.receipt_id);
        setFlash("Already saved — opened existing purchase.", "info");
        location.hash = tx ? "#expense/" + tx.transaction_id : "#expenses";
        return;
      }
      location.hash = "#review/" + existing.receipt_id; return;
    }
    const id = state.next_id.receipt++;
    state.receipts.push({
      receipt_id: id, original_filename: "campus_cafe.png", file_hash: fileHash, orig_url: origUrl, enh_url: enhUrl, is_blurry: false, status: "draft",
      draft: { merchant_name: "Campus Café", transaction_date: "2026-10-28", transaction_time: "12:15", invoice_id: "INV-2026-88", category_id: catsFor(activeSemester()?.semester_id).find((x) => x.category_name === "Food")?.category_id || "", total_sen: 2850, items: [{ description: "Nasi Lemak", quantity: "1", line_total_sen: 1250 }, { description: "Ayam Goreng", quantity: "1", line_total_sen: 1600 }], raw_rows: lines.map((l) => l[1]), warnings: {} },
    });
    saveState(state);
    location.hash = "#review/" + id;
  }

  async function processFile(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    const fileHash = await digestHex(bytes);
    const existing = state.receipts.find((r) => r.file_hash === fileHash);
    if (existing) {
      if (existing.status === "confirmed") {
        const tx = state.expenses.find((e) => e.receipt_id === existing.receipt_id);
        setFlash("Already saved — opened existing purchase.", "info");
        location.hash = tx ? "#expense/" + tx.transaction_id : "#expenses";
        return;
      }
      setFlash("Resumed your draft.", "info");
      location.hash = "#review/" + existing.receipt_id; return;
    }
    const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
    let origUrl = "", enhUrl = "", isBlurry = false;
    const warnings = { total_rm: "Enter the total printed on the receipt." };
    let totalSen = null;
    if (isPdf) {
      const ascii = new TextDecoder("latin1").decode(bytes);
      const match = ascii.match(/(?:TOTAL|RM)\s*[:.]?\s*(\d+\.\d{2})/i);
      if (match) { totalSen = parseRmToSen(match[1]).sen; delete warnings.total_rm; }
      const c = document.createElement("canvas"); c.width = 420; c.height = 220;
      const ctx = c.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, 420, 220);
      ctx.fillStyle = "#172B38"; ctx.font = "bold 18px sans-serif"; ctx.fillText("PDF Receipt", 28, 60);
      ctx.font = "14px sans-serif"; ctx.fillStyle = "#485E6B"; ctx.fillText(file.name.slice(0, 38), 28, 96);
      origUrl = enhUrl = c.toDataURL("image/png");
    } else {
      const dataUrl = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
      const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = () => rej(new Error("Could not read image.")); i.src = dataUrl; });
      const sc = Math.min(1, 900 / Math.max(img.width, img.height));
      const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(img.width * sc)); c.height = Math.max(1, Math.round(img.height * sc));
      const ctx = c.getContext("2d"); ctx.drawImage(img, 0, 0, c.width, c.height);
      origUrl = c.toDataURL("image/jpeg", 0.8);
      const an = analyzeImage(ctx.getImageData(0, 0, c.width, c.height));
      isBlurry = an.isBlurry;
      if (isBlurry) warnings.general = "Photo looks blurry — please check the numbers.";
      ctx.putImageData(new ImageData(an.enhData, c.width, c.height), 0, 0);
      enhUrl = c.toDataURL("image/jpeg", 0.8);
    }
    const id = state.next_id.receipt++;
    state.receipts.push({ receipt_id: id, original_filename: file.name, file_hash: fileHash, orig_url: origUrl, enh_url: enhUrl, is_blurry: isBlurry, status: "draft", draft: { merchant_name: "", transaction_date: state.as_of_date, transaction_time: "", invoice_id: "", total_sen: totalSen, items: [], raw_rows: [], warnings } });
    saveState(state);
    location.hash = "#review/" + id;
  }

  /* Views */
  function renderHome(root) {
    syncNav("home");
    const sem = activeSemester();
    if (!sem) {
      root.innerHTML = `<div class="panel empty-state animate-in" style="margin-top:1.5rem;">
        <div class="dropzone-icon" style="margin:0 auto 1rem;">${ICONS.food}</div>
        <h1 class="page-title">PocketLedger</h1>
        <p class="stat-label" style="max-width:34ch; margin:0.5rem auto 1.25rem;">See what arrived, what you spent, and what is left this semester.</p>
        <div class="btn-row" style="justify-content:center;">
          <a class="btn btn-primary" href="#semesters">Start semester</a>
          <button type="button" class="btn btn-secondary" id="empty-demo-btn">Try sample</button>
        </div></div>`;
      document.getElementById("empty-demo-btn").addEventListener("click", () => { saveState(makeDemoState()); render(); });
      return;
    }
    const d = computeDashboard(sem);
    const totalPct = d.planned > 0 ? Math.min(100, Math.round((d.spent / d.planned) * 100)) : 0;
    const isShort = d.avail < 0;
    const isOver = d.rem < 0;

    root.innerHTML = `
      <div class="page-header animate-in">
        <div>
          <h1 class="page-title">${esc(sem.semester_name)}</h1>
          <p class="page-meta"><span>Week ${d.currentWeek}</span><span>·</span><span>${esc(d.weekInfo.label)}</span></p>
        </div>
        ${state.semesters.length > 1 ? `<div class="semester-switcher"><select id="home-sem-sw" aria-label="Semester">${state.semesters.map((s) => `<option value="${s.semester_id}" ${s.semester_id === sem.semester_id ? "selected" : ""}>${esc(s.semester_name)}</option>`).join("")}</select></div>` : ""}
      </div>
      ${sem.status === "closed" ? `<div class="alert alert-warning"><strong>Closed</strong> · ${esc(sem.semester_name)} is read-only.</div>` : ""}
      <div class="bento-home">
        <section class="panel hero-balance animate-in stagger-1">
          <div>
            <div style="display:flex; align-items:center; justify-content:space-between;">
              <p class="stat-label">Available now</p>
              <button type="button" class="icon-pill-btn" data-open-sheet="balance-sheet">How it adds up</button>
            </div>
            <p class="available-amount money ${isShort ? "is-shortfall" : ""}">${fmtRM(d.avail)}</p>
            <div class="btn-row" style="gap:0.45rem;">
              ${isShort ? `<span class="badge badge-error">${fmtRM(Math.abs(d.avail))} short</span>` : ""}
              <a class="badge badge-pending" href="#funding">Pending · <span class="money">${fmtRM(d.pending)}</span></a>
            </div>
          </div>
          <div>
            <div style="display:flex; justify-content:space-between; font-size:0.84rem; color:var(--fg-muted);">
              <span>Plan left</span>
              <strong class="money" style="color:${isOver ? "var(--error-fg)" : "var(--fg-body)"};">${fmtRM(d.rem)}</strong>
            </div>
            <div class="bar-track"><div class="bar-fill ${isOver ? "is-over" : ""}" style="width:${totalPct}%;"></div></div>
            <div class="btn-row" style="margin-top:0.9rem;">
              <a class="btn btn-primary" style="flex:1;" href="#scan">Scan receipt</a>
              <a class="btn btn-secondary" style="flex:1;" href="#manual">Add manually</a>
            </div>
          </div>
        </section>
        <section class="panel donut-card-body animate-in stagger-2">
          <div class="donut-card-head"><h2 class="section-title">Spending</h2><a href="#budget" style="font-size:0.85rem;">Budget →</a></div>
          <div class="donut-wrap">
            <svg id="spending-donut-svg" class="donut-svg" viewBox="0 0 220 220" role="img"
                 data-default-label="${d.donut.empty ? "No spending yet" : "Spent"}"
                 data-default-amount="${fmtRM(d.donut.total)}" aria-label="Spending donut chart">
              <circle class="donut-track" cx="110" cy="110" r="78"></circle>
              ${d.donut.slices.map((sl) => `<circle class="donut-arc" cx="110" cy="110" r="78" stroke="${sl.color}" stroke-dasharray="${sl.dashArray}" stroke-dashoffset="${sl.dashOffset}" style="animation-delay:${sl.delay}ms;" tabindex="0" role="link" data-idx="${sl.idx}" data-name="${esc(sl.short)}" data-amount="${fmtRM(sl.spent_sen)}" data-pct="${sl.pct}" data-href="${sl.category_id ? "#expenses?category_id=" + sl.category_id : "#expenses"}"></circle>`).join("")}
            </svg>
            <div class="donut-center">
              <span id="donut-center-label" class="donut-center-label">${d.donut.empty ? "No spending yet" : "Spent"}</span>
              <span id="donut-center-amount" class="donut-center-amount money">${fmtRM(d.donut.total)}</span>
              <span id="donut-center-sub" class="donut-center-sub"></span>
            </div>
          </div>
          ${d.donut.slices.length ? `<div class="donut-chips">${d.donut.slices.map((sl) => `<a class="donut-chip" style="--chip-color:${sl.color};" data-donut-idx="${sl.idx}" href="${sl.category_id ? "#expenses?category_id=" + sl.category_id : "#expenses"}"><span class="chip-dot" style="background:${sl.color};"></span><span class="chip-text"><span class="chip-name">${esc(sl.short)}</span><span class="chip-val"><span class="money">${fmtRM(sl.spent_sen)}</span> · ${sl.pct}</span></span></a>`).join("")}</div>` : `<p class="stat-label" style="text-align:center;">Add a purchase to see your breakdown.</p>`}
        </section>
      </div>
      ${d.drafts.length ? `<div class="alert alert-info animate-in stagger-2"><strong>${d.drafts.length} draft waiting</strong><a class="btn btn-secondary btn-sm" href="#review/${d.drafts[0].receipt_id}">Resume</a></div>` : ""}
      <section class="panel animate-in stagger-3">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.35rem;"><h2 class="section-title">Recent</h2><a href="#expenses" style="font-size:0.85rem;">See all</a></div>
        ${d.recent.length ? `<ul class="list-rows">${d.recent.map((e) => {
          const cat = state.categories.find((c) => c.category_id === e.category_id);
          const vis = catVisual(cat ? cat.category_name : "Other");
          return `<li class="list-row"><a class="list-row-link" href="#expense/${e.transaction_id}"><span class="cat-badge" style="background:${vis.tint}; color:${vis.color};">${vis.icon}</span><div class="list-row-body"><div class="list-row-title">${esc(e.merchant_name)}</div><div class="list-row-meta">${fmtDate(e.transaction_date)} · ${esc(vis.short)}</div></div><div class="amount-right money" style="font-weight:700;">${fmtRM(e.total_sen)}</div></a></li>`;
        }).join("")}</ul>` : `<p class="stat-label" style="padding:0.75rem 0;">No purchases yet.</p>`}
      </section>
      <div id="balance-sheet" class="sheet-backdrop" role="dialog" aria-modal="true">
        <div class="sheet-card">
          <div class="sheet-handle"></div>
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.75rem;"><h2 class="section-title">How it adds up</h2><button type="button" class="btn btn-secondary btn-sm" data-close-sheet>Close</button></div>
          <table><tbody>
            <tr><td>Opening balance</td><td class="amount-right money">${fmtRM(sem.rollover_sen)}</td></tr>
            <tr><td>Received aid</td><td class="amount-right money">+${fmtRM(d.received)}</td></tr>
            <tr><td>Spent</td><td class="amount-right money">-${fmtRM(d.spent)}</td></tr>
            <tr><th>Available now</th><th class="amount-right money">${fmtRM(d.avail)}</th></tr>
          </tbody></table>
          <p class="field-hint" style="margin-top:0.75rem;">Pending aid (<span class="money">${fmtRM(d.pending)}</span>) counts once received.</p>
        </div>
      </div>`;

    wireSheets(root);
    document.getElementById("home-sem-sw")?.addEventListener("change", (e) => { state.active_semester_id = Number(e.target.value); saveState(state); render(); });
    // Interactive Donut
    const svg = document.getElementById("spending-donut-svg");
    if (svg) {
      const cLbl = document.getElementById("donut-center-label");
      const cAmt = document.getElementById("donut-center-amount");
      const cSub = document.getElementById("donut-center-sub");
      const arcs = Array.from(svg.querySelectorAll(".donut-arc"));
      const chips = Array.from(root.querySelectorAll("[data-donut-idx]"));
      let picked = null;
      const setSel = (idx) => {
        picked = idx;
        if (idx === null) {
          svg.classList.remove("has-selection");
          arcs.forEach((a) => a.classList.remove("is-active"));
          chips.forEach((c) => c.classList.remove("is-active"));
          cLbl.textContent = svg.getAttribute("data-default-label");
          const def = svg.getAttribute("data-default-amount");
          cAmt.setAttribute("data-real-money", def);
          cAmt.textContent = isMasked ? "RM••••" : def;
          cSub.textContent = "";
          return;
        }
        const arc = arcs.find((a) => a.getAttribute("data-idx") === String(idx));
        if (!arc) return;
        svg.classList.add("has-selection");
        arcs.forEach((a) => a.classList.toggle("is-active", a.getAttribute("data-idx") === String(idx)));
        chips.forEach((c) => c.classList.toggle("is-active", c.getAttribute("data-donut-idx") === String(idx)));
        cLbl.textContent = arc.getAttribute("data-name");
        const am = arc.getAttribute("data-amount");
        cAmt.setAttribute("data-real-money", am);
        cAmt.textContent = isMasked ? "RM••••" : am;
        cSub.textContent = arc.getAttribute("data-pct") + " of spending";
      };
      arcs.forEach((a) => {
        const i = a.getAttribute("data-idx");
        a.addEventListener("mouseenter", () => setSel(i));
        a.addEventListener("focus", () => setSel(i));
        a.addEventListener("click", () => { if (picked === i) location.hash = a.getAttribute("data-href"); else setSel(i); });
      });
      chips.forEach((c) => {
        const i = c.getAttribute("data-donut-idx");
        c.addEventListener("mouseenter", () => setSel(i));
        c.addEventListener("focus", () => setSel(i));
      });
      svg.closest(".donut-card-body")?.addEventListener("mouseleave", () => setSel(null));
    }
  }

  function renderScan(root) {
    syncNav("add");
    root.innerHTML = `
      <div class="page-header animate-in"><h1 class="page-title">Scan receipt</h1><a class="btn btn-secondary btn-sm" href="#manual">Enter manually</a></div>
      <section class="panel animate-in stagger-1">
        <label for="pg-file" class="dropzone">
          <span class="dropzone-icon"><svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7h3l2-2h6l2 2h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="3.5"/></svg></span>
          <strong style="font-size:1.02rem; color:var(--fg-body);">Tap to take photo or choose file</strong>
          <span class="field-hint" style="margin:0;">JPG, PNG or PDF · up to 5 pages</span>
          <input id="pg-file" type="file" accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf" capture="environment" class="sr-only">
        </label>
        <div id="pg-scan-err"></div>
        <button type="button" class="btn btn-primary btn-block" id="pg-sample">Try sample receipt</button>
      </section>`;
    document.getElementById("pg-sample").addEventListener("click", runSampleReceipt);
    document.getElementById("pg-file").addEventListener("change", async (e) => {
      const f = e.target.files[0]; if (!f) return;
      if (f.size > MAX_BYTES) { document.getElementById("pg-scan-err").innerHTML = `<div class="alert alert-error">File is too large (max 16 MB).</div>`; return; }
      try { await processFile(f); } catch (err) { document.getElementById("pg-scan-err").innerHTML = `<div class="alert alert-error">${esc(err.message || "Could not read file.")}</div>`; }
    });
  }

  async function saveExpenseFlow({ sem, receiptId = null, excludeId = null, vals }) {
    const fe = {};
    if (sem.status !== "open") return { ok: false, formError: "This semester is closed.", fe };
    if (!vals.merchant_name) fe.merchant_name = "Enter a merchant.";
    const days = diffDays(vals.transaction_date, sem.start_date);
    if (!parseIsoDate(vals.transaction_date) || days < 0 || days > 97) fe.transaction_date = `Use a date between ${fmtDate(sem.start_date)} and ${fmtDate(sem.end_date)}.`;
    const amt = parseRmToSen(vals.total_rm);
    if (!amt.ok) fe.total_rm = amt.error;
    if (vals.transaction_time && !/^([01]\d|2[0-3]):[0-5]\d$/.test(vals.transaction_time)) fe.transaction_time = "Use HH:MM (e.g. 12:15).";
    if (Object.keys(fe).length) return { ok: false, formError: "Check highlighted fields.", fe };

    const dh = await txKey(vals.merchant_name, vals.transaction_date, amt.sen);
    const ik = await invKeyFn(vals.merchant_name, vals.invoice_id);
    const cands = state.expenses.filter((e) => (excludeId === null || e.transaction_id !== excludeId) && (e.duplicate_hash === dh || (ik && e.invoice_key === ik)));
    let iden = dh, reason = null;
    if (cands.length) {
      if (!vals.allow_dup) return { ok: false, formError: `Already recorded: ${fmtRM(amt.sen)} at ${vals.merchant_name} on ${fmtDate(vals.transaction_date)}.`, cands, fe };
      if (!vals.dup_reason) return { ok: false, formError: "Add a short reason for saving separately.", cands, fe: { dup_reason: "Required." } };
      if (ik && cands.some((c) => c.invoice_key === ik)) return { ok: false, formError: "This reference is already saved.", cands, fe: { invoice_id: "Must be different." } };
      const ni = normalizeText(vals.invoice_id), nt = vals.transaction_time || "";
      const di = ni && !cands.some((c) => normalizeText(c.invoice_id) === ni);
      const dt = nt && !cands.some((c) => (c.transaction_time || "") === nt);
      if (!di && !dt) return { ok: false, formError: "Enter a different reference or time.", cands, fe: { transaction_time: "Must differ from saved entry." } };
      iden = await digestHex(JSON.stringify(["resolved-v1", dh, di ? ni : "", dt ? nt : ""]));
      reason = vals.dup_reason;
    }

    if (excludeId !== null) {
      const tx = state.expenses.find((x) => x.transaction_id === excludeId);
      Object.assign(tx, { category_id: Number(vals.category_id), merchant_name: vals.merchant_name, transaction_date: vals.transaction_date, transaction_time: vals.transaction_time || null, invoice_id: vals.invoice_id || null, invoice_key: ik, total_sen: amt.sen, duplicate_hash: dh, confirmed_identity: iden, duplicate_resolution_reason: reason, memo: vals.memo || null });
      saveState(state);
      return { ok: true, id: excludeId };
    }
    const id = state.next_id.expense++;
    if (receiptId !== null) { const r = state.receipts.find((x) => x.receipt_id === receiptId); if (r) r.status = "confirmed"; }
    state.expenses.push({ transaction_id: id, semester_id: sem.semester_id, category_id: Number(vals.category_id), receipt_id: receiptId, merchant_name: vals.merchant_name, transaction_date: vals.transaction_date, transaction_time: vals.transaction_time || null, invoice_id: vals.invoice_id || null, invoice_key: ik, total_sen: amt.sen, entry_source: receiptId !== null ? "scan" : "manual", duplicate_hash: dh, confirmed_identity: iden, duplicate_resolution_reason: reason, memo: vals.memo || null });
    saveState(state);
    return { ok: true, id };
  }

  function renderReview(root, rid, extra = null) {
    syncNav("expenses");
    const rec = state.receipts.find((r) => r.receipt_id === rid);
    if (!rec) { location.hash = "#expenses"; return; }
    if (rec.status === "confirmed") { const tx = state.expenses.find((e) => e.receipt_id === rid); location.hash = tx ? "#expense/" + tx.transaction_id : "#expenses"; return; }
    const sem = activeSemester(); if (!sem) { location.hash = "#semesters"; return; }
    const cats = catsFor(sem.semester_id);
    const v = extra?.vals || { merchant_name: rec.draft.merchant_name || "", transaction_date: rec.draft.transaction_date || sem.start_date, transaction_time: rec.draft.transaction_time || "", invoice_id: rec.draft.invoice_id || "", category_id: String(rec.draft.category_id || cats[0]?.category_id || ""), total_rm: rec.draft.total_sen !== null && rec.draft.total_sen !== undefined ? senToInput(rec.draft.total_sen) : "", memo: rec.draft.memo || "", allow_dup: false, dup_reason: "" };
    const fe = extra?.fe || {}; const cands = extra?.cands || []; const w = rec.draft.warnings || {};

    root.innerHTML = `
      <div class="page-header animate-in"><div><h1 class="page-title">Review <span class="badge badge-draft">Draft</span></h1><p class="page-meta">${esc(rec.original_filename)}</p></div><a class="btn btn-secondary btn-sm" href="#scan">Retake</a></div>
      ${extra?.formError ? `<div class="alert alert-error">${esc(extra.formError)}</div>` : ""}
      ${w.general ? `<div class="alert alert-warning">${esc(w.general)}</div>` : ""}
      ${cands.length ? `<div class="dup-card"><h2 class="section-title" style="margin-bottom:0.3rem;">Already recorded?</h2>${cands.map((c) => `<div class="dup-compare"><div style="display:flex; justify-content:space-between;"><strong>${esc(c.merchant_name)}</strong><strong class="money">${fmtRM(c.total_sen)}</strong></div><div class="list-row-meta">${fmtDate(c.transaction_date)}${c.transaction_time ? " · " + esc(c.transaction_time) : ""}</div><a class="btn btn-secondary btn-sm" style="margin-top:0.35rem;" href="#expense/${c.transaction_id}">Open saved</a></div>`).join("")}</div>` : ""}
      <div class="review-layout animate-in stagger-1">
        <aside id="pg-viewer" class="receipt-viewer-pane">
          <div class="receipt-viewer-card">
            <div class="sheet-handle mobile-only" style="display:block;"></div>
            <div class="viewer-toolbar">
              <div class="btn-row" style="gap:0.35rem;"><button type="button" class="btn ${activeViewerState.variant === "original" ? "btn-primary" : "btn-secondary"} btn-sm" data-pv="original">Original</button><button type="button" class="btn ${activeViewerState.variant === "enhanced" ? "btn-primary" : "btn-secondary"} btn-sm" data-pv="enhanced">Enhanced</button></div>
              <div class="btn-row" style="gap:0.35rem;"><button type="button" class="btn btn-secondary btn-sm" id="pv-out">-</button><button type="button" class="btn btn-secondary btn-sm" id="pv-in">+</button><button type="button" class="btn btn-secondary btn-sm viewer-close-btn" id="pv-close">Close</button></div>
            </div>
            <div class="viewer-stage"><img id="pv-img" src="${activeViewerState.variant === "enhanced" ? rec.enh_url : rec.orig_url}" style="width:${activeViewerState.zoom}%; max-width:${activeViewerState.zoom > 100 ? "none" : "100%"};" alt="Receipt"></div>
          </div>
        </aside>
        <section class="panel"><form id="rv-f">
          <div class="field ${fe.merchant_name ? "has-error" : ""}"><label for="rv-m">Merchant</label><input id="rv-m" type="text" required value="${esc(v.merchant_name)}">${fe.merchant_name ? `<p class="field-error">${esc(fe.merchant_name)}</p>` : ""}</div>
          <div class="grid-2">
            <div class="field ${fe.transaction_date ? "has-error" : ""}"><label for="rv-d">Date</label><input id="rv-d" type="date" required value="${esc(v.transaction_date)}">${fe.transaction_date ? `<p class="field-error">${esc(fe.transaction_date)}</p>` : ""}</div>
            <div class="field"><label for="rv-c">Category</label><select id="rv-c">${cats.map((c) => `<option value="${c.category_id}" ${String(v.category_id) === String(c.category_id) ? "selected" : ""}>${esc(c.category_name)}</option>`).join("")}</select></div>
          </div>
          <div class="field ${fe.total_rm ? "has-error" : (w.total_rm ? "has-warning" : "")}">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.28rem;"><label for="rv-t" style="margin:0;">Total</label><button type="button" class="btn btn-secondary btn-sm mobile-only" id="pv-open">Original</button></div>
            <div class="money-input-wrap"><span class="money-prefix">RM</span><input id="rv-t" type="text" inputmode="decimal" required placeholder="Enter printed total" value="${esc(v.total_rm)}"></div>
            ${fe.total_rm ? `<p class="field-error">${esc(fe.total_rm)}</p>` : (w.total_rm ? `<p class="field-warning">${esc(w.total_rm)}</p>` : "")}
          </div>
          <div class="grid-2">
            <div class="field ${fe.invoice_id ? "has-error" : ""}"><label for="rv-i">Ref no. (optional)</label><input id="rv-i" type="text" value="${esc(v.invoice_id)}"></div>
            <div class="field ${fe.transaction_time ? "has-error" : ""}"><label for="rv-tm">Time (optional)</label><input id="rv-tm" type="text" placeholder="12:15" value="${esc(v.transaction_time)}"></div>
          </div>
          ${cands.length ? `<div class="panel panel-muted"><div class="checkbox-row"><input id="rv-ad" type="checkbox" ${v.allow_dup ? "checked" : ""}><label for="rv-ad" style="margin:0;">Save as separate purchase</label></div><div class="field" style="margin:0;"><label for="rv-dr">Reason</label><input id="rv-dr" type="text" value="${esc(v.dup_reason || "")}"></div></div>` : ""}
          <div class="btn-row" style="margin-top:0.85rem;"><button type="submit" class="btn btn-primary" style="flex:1;">Save</button><button type="button" class="btn btn-secondary" id="rv-later">Finish later</button></div>
        </form>
        <div style="margin-top:0.75rem;"><button type="button" class="btn btn-danger btn-sm" id="rv-del">Discard</button></div></section>
      </div>`;
    const pane = document.getElementById("pg-viewer"), pvi = document.getElementById("pv-img");
    const syncV = () => { pvi.src = activeViewerState.variant === "enhanced" ? rec.enh_url : rec.orig_url; pvi.style.width = activeViewerState.zoom + "%"; pvi.style.maxWidth = activeViewerState.zoom > 100 ? "none" : "100%"; pane.querySelectorAll("[data-pv]").forEach((b) => { const a = b.getAttribute("data-pv") === activeViewerState.variant; b.classList.toggle("btn-primary", a); b.classList.toggle("btn-secondary", !a); }); };
    pane.querySelectorAll("[data-pv]").forEach((b) => b.addEventListener("click", () => { activeViewerState.variant = b.getAttribute("data-pv"); syncV(); }));
    document.getElementById("pv-in").addEventListener("click", () => { activeViewerState.zoom = Math.min(250, activeViewerState.zoom + 25); syncV(); });
    document.getElementById("pv-out").addEventListener("click", () => { activeViewerState.zoom = Math.max(75, activeViewerState.zoom - 25); syncV(); });
    document.getElementById("pv-open")?.addEventListener("click", () => pane.classList.add("is-open"));
    document.getElementById("pv-close")?.addEventListener("click", () => pane.classList.remove("is-open"));
    const grab = () => ({ merchant_name: document.getElementById("rv-m").value.trim(), transaction_date: document.getElementById("rv-d").value.trim(), transaction_time: document.getElementById("rv-tm").value.trim(), invoice_id: document.getElementById("rv-i").value.trim(), category_id: document.getElementById("rv-c").value, total_rm: document.getElementById("rv-t").value.trim(), allow_dup: Boolean(document.getElementById("rv-ad")?.checked), dup_reason: document.getElementById("rv-dr")?.value.trim() || "" });
    document.getElementById("rv-later").addEventListener("click", () => { const g = grab(); const t = parseRmToSen(g.total_rm, { allowZero: true }); rec.draft = { ...rec.draft, ...g, total_sen: t.ok ? t.sen : null }; saveState(state); setFlash("Draft saved.", "info"); renderReview(root, rid); });
    document.getElementById("rv-del").addEventListener("click", () => { if (!confirm("Discard this draft?")) return; state.receipts = state.receipts.filter((r) => r.receipt_id !== rid); saveState(state); location.hash = "#expenses"; });
    document.getElementById("rv-f").addEventListener("submit", async (e) => {
      e.preventDefault(); const vals = grab();
      const res = await saveExpenseFlow({ sem, receiptId: rid, vals });
      if (!res.ok) { renderReview(root, rid, { vals, ...res }); return; }
      setFlash(`Saved ${fmtRM(parseRmToSen(vals.total_rm).sen)}`, "success");
      location.hash = "#expense/" + res.id;
    });
  }

  function renderManual(root, extra = null) {
    syncNav("add");
    const sem = activeSemester(); if (!sem) { location.hash = "#semesters"; return; }
    const cats = catsFor(sem.semester_id);
    const v = extra?.vals || { merchant_name: "", transaction_date: state.as_of_date, transaction_time: "", invoice_id: "", category_id: String(cats[0]?.category_id || ""), total_rm: "", memo: "", allow_dup: false, dup_reason: "" };
    const fe = extra?.fe || {}; const cands = extra?.cands || [];
    root.innerHTML = `
      <div class="page-header animate-in"><h1 class="page-title">Add manually</h1><a class="btn btn-secondary btn-sm" href="#scan">Scan receipt</a></div>
      ${extra?.formError ? `<div class="alert alert-error">${esc(extra.formError)}</div>` : ""}
      ${cands.length ? `<div class="dup-card"><h2 class="section-title">Already recorded?</h2>${cands.map((c) => `<div class="dup-compare"><strong>${esc(c.merchant_name)}</strong> · <strong class="money">${fmtRM(c.total_sen)}</strong><div class="list-row-meta">${fmtDate(c.transaction_date)}${c.transaction_time ? " · " + esc(c.transaction_time) : ""}</div><a class="btn btn-secondary btn-sm" style="margin-top:0.35rem;" href="#expense/${c.transaction_id}">Open saved</a></div>`).join("")}</div>` : ""}
      <section class="panel animate-in stagger-1"><form id="mn-f">
        <div class="field ${fe.merchant_name ? "has-error" : ""}"><label for="mn-m">Merchant</label><input id="mn-m" type="text" required placeholder="e.g. Campus Café" value="${esc(v.merchant_name)}"></div>
        <div class="field ${fe.total_rm ? "has-error" : ""}"><label for="mn-t">Amount</label><div class="money-input-wrap"><span class="money-prefix">RM</span><input id="mn-t" type="text" inputmode="decimal" required placeholder="7.50" value="${esc(v.total_rm)}"></div>${fe.total_rm ? `<p class="field-error">${esc(fe.total_rm)}</p>` : ""}</div>
        <div class="grid-2">
          <div class="field"><label for="mn-c">Category</label><select id="mn-c">${cats.map((c) => `<option value="${c.category_id}" ${String(v.category_id) === String(c.category_id) ? "selected" : ""}>${esc(c.category_name)}</option>`).join("")}</select></div>
          <div class="field ${fe.transaction_date ? "has-error" : ""}"><label for="mn-d">Date</label><input id="mn-d" type="date" required value="${esc(v.transaction_date)}">${fe.transaction_date ? `<p class="field-error">${esc(fe.transaction_date)}</p>` : ""}</div>
        </div>
        <details style="margin:0.3rem 0 0.85rem;" ${cands.length ? "open" : ""}><summary>More details</summary><div class="grid-2" style="margin-top:0.45rem;">
          <div class="field"><label for="mn-i">Ref no. (optional)</label><input id="mn-i" type="text" value="${esc(v.invoice_id)}"></div>
          <div class="field"><label for="mn-tm">Time (optional)</label><input id="mn-tm" type="text" placeholder="12:15" value="${esc(v.transaction_time)}"></div>
        </div><div class="field"><label for="mn-no">Note</label><input id="mn-no" type="text" value="${esc(v.memo || "")}"></div></details>
        ${cands.length ? `<div class="panel panel-muted"><div class="checkbox-row"><input id="mn-ad" type="checkbox"><label for="mn-ad" style="margin:0;">Save as separate purchase</label></div><div class="field" style="margin:0;"><label for="mn-dr">Reason</label><input id="mn-dr" type="text"></div></div>` : ""}
        <div class="btn-row"><button type="submit" class="btn btn-primary" style="flex:1;" ${sem.status === "closed" ? "disabled" : ""}>Save</button><a class="btn btn-secondary" href="#expenses">Cancel</a></div>
      </form></section>`;
    document.getElementById("mn-f").addEventListener("submit", async (e) => {
      e.preventDefault();
      const vals = { merchant_name: document.getElementById("mn-m").value.trim(), transaction_date: document.getElementById("mn-d").value.trim(), transaction_time: document.getElementById("mn-tm").value.trim(), invoice_id: document.getElementById("mn-i").value.trim(), category_id: document.getElementById("mn-c").value, total_rm: document.getElementById("mn-t").value.trim(), memo: document.getElementById("mn-no").value.trim(), allow_dup: Boolean(document.getElementById("mn-ad")?.checked), dup_reason: document.getElementById("mn-dr")?.value.trim() || "" };
      const res = await saveExpenseFlow({ sem, vals });
      if (!res.ok) { renderManual(root, { vals, ...res }); return; }
      setFlash(`Saved ${fmtRM(parseRmToSen(vals.total_rm).sen)}`, "success");
      location.hash = "#expense/" + res.id;
    });
  }

  function renderExpenses(root, query = {}) {
    syncNav("expenses");
    const sem = activeSemester(); if (!sem) { location.hash = "#semesters"; return; }
    const cats = catsFor(sem.semester_id);
    const weeks = weekRanges(sem.start_date);
    const drafts = state.receipts.filter((r) => r.status === "draft");
    const rawWk = query.week ? Number(query.week) : null;
    const wk = rawWk && Number.isInteger(rawWk) && rawWk >= 1 && rawWk <= 14 ? rawWk : null;
    const rawCid = query.category_id ? Number(query.category_id) : null;
    const cid = rawCid && Number.isInteger(rawCid) && rawCid > 0 ? rawCid : null;
    const qs = (nw, nc) => { const p = new URLSearchParams(); if (nw) p.set("week", nw); if (nc) p.set("category_id", nc); return "#expenses" + (p.toString() ? "?" + p.toString() : ""); };

    function updateExpensesInPlace(nextWk, nextCid, options = {}) {
      const shell = document.getElementById("pg-expenses-shell");
      if (!shell) return;
      const prevWk = shell.dataset.wk ? Number(shell.dataset.wk) : null;
      const prevCid = shell.dataset.cid ? Number(shell.dataset.cid) : null;
      const wkChanged = nextWk !== prevWk;
      const cidChanged = nextCid !== prevCid;
      const catStrip = document.getElementById("pg-cat-strip");
      const weekStrip = document.getElementById("pg-week-strip");

      if (!wkChanged && !cidChanged && !options.force) {
        if (options.alignStrip && options.alignPill) {
          alignStripToPill(options.alignStrip, options.alignPill, true);
        }
        return;
      }

      shell.dataset.wk = nextWk ? String(nextWk) : "";
      shell.dataset.cid = nextCid ? String(nextCid) : "";

      if (catStrip) {
        let activeCatPill = null;
        catStrip.querySelectorAll("[data-cat-pill]").forEach((pill) => {
          const val = pill.getAttribute("data-cat-pill");
          const pCid = val ? Number(val) : null;
          const isAct = pCid === nextCid;
          pill.classList.toggle("is-active", isAct);
          if (isAct) { pill.setAttribute("aria-current", "true"); activeCatPill = pill; }
          else pill.removeAttribute("aria-current");
          pill.setAttribute("href", qs(nextWk, pCid));
        });
        if (options.initial) alignStripToPill(catStrip, activeCatPill, false);
        else if (cidChanged || options.alignStrip === catStrip) alignStripToPill(catStrip, activeCatPill, options.smooth !== false);
      }

      if (weekStrip) {
        let activeWeekPill = null;
        weekStrip.querySelectorAll("[data-week-pill]").forEach((pill) => {
          const val = pill.getAttribute("data-week-pill");
          const pWk = val ? Number(val) : null;
          const isAct = pWk === nextWk;
          pill.classList.toggle("is-active", isAct);
          if (isAct) { pill.setAttribute("aria-current", "true"); activeWeekPill = pill; }
          else pill.removeAttribute("aria-current");
          pill.setAttribute("href", qs(pWk, nextCid));
        });
        if (options.initial) alignStripToPill(weekStrip, activeWeekPill, false);
        else if (wkChanged || options.alignStrip === weekStrip) alignStripToPill(weekStrip, activeWeekPill, options.smooth !== false);
      }

      const list = state.expenses.filter((e) => {
        if (e.semester_id !== sem.semester_id) return false;
        if (nextCid && e.category_id !== nextCid) return false;
        if (nextWk) { const w = weeks[nextWk - 1]; if (!w || e.transaction_date < w.start_date || e.transaction_date > w.end_date) return false; }
        return true;
      }).sort((a, b) => b.transaction_date.localeCompare(a.transaction_date) || b.transaction_id - a.transaction_id);

      const totalEl = document.getElementById("pg-exp-total");
      if (totalEl) {
        const real = fmtRM(list.reduce((a, b) => a + b.total_sen, 0));
        totalEl.setAttribute("data-real-money", real);
        totalEl.textContent = isMasked ? "RM••••" : real;
      }

      const bodyEl = document.getElementById("pg-exp-list-body");
      if (bodyEl) {
        if (list.length) {
          bodyEl.innerHTML = `<ul class="list-rows">${list.map((e) => {
            const cat = state.categories.find((c) => c.category_id === e.category_id);
            const vis = catVisual(cat ? cat.category_name : "Other");
            const wn = Math.floor(diffDays(e.transaction_date, sem.start_date) / 7) + 1;
            return `<li class="list-row"><a class="list-row-link" href="#expense/${e.transaction_id}"><span class="cat-badge" style="background:${vis.tint}; color:${vis.color};">${vis.icon}</span><div class="list-row-body"><div class="list-row-title">${esc(e.merchant_name)}</div><div class="list-row-meta">${fmtDate(e.transaction_date)} · W${wn} · ${e.entry_source === "scan" ? "Receipt" : "Manual"}</div></div><div class="amount-right money" style="font-weight:700;">${fmtRM(e.total_sen)}</div></a></li>`;
          }).join("")}</ul>`;
        } else {
          bodyEl.innerHTML = `<div class="empty-state"><p class="stat-label">No purchases match these filters.</p>${(nextWk || nextCid) ? `<a class="btn btn-secondary btn-sm" style="margin-top:0.5rem;" data-clear-exp-filters href="#expenses">Clear filters</a>` : ""}</div>`;
        }

        const red = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (!options.initial && !red) {
          bodyEl.classList.remove("is-swapping");
          void bodyEl.offsetWidth;
          bodyEl.classList.add("is-swapping");
        }
      }

      applyMask();

      if (options.pushHistory && window.history && typeof window.history.pushState === "function") {
        window.history.pushState(null, "", qs(nextWk, nextCid));
      }
    }

    const existingShell = document.getElementById("pg-expenses-shell");
    if (
      existingShell &&
      existingShell.getAttribute("data-sem-id") === String(sem.semester_id) &&
      existingShell.getAttribute("data-draft-count") === String(drafts.length)
    ) {
      updateExpensesInPlace(wk, cid, { smooth: true, pushHistory: false });
      return;
    }

    root.innerHTML = `
      <div id="pg-expenses-shell" data-sem-id="${sem.semester_id}" data-draft-count="${drafts.length}" data-wk="${wk || ""}" data-cid="${cid || ""}">
      <div class="page-header animate-in"><div><h1 class="page-title">Expenses</h1><p class="page-meta">${esc(sem.semester_name)} · <strong id="pg-exp-total" class="money">RM0.00</strong></p></div><div class="btn-row"><a class="btn btn-primary btn-sm" href="#scan">Scan receipt</a><a class="btn btn-secondary btn-sm" href="#manual">Add manually</a></div></div>
      ${drafts.length ? `<section class="panel" style="border-color:var(--pending-fg);"><h2 class="section-title">Drafts</h2><ul class="list-rows">${drafts.map((dr) => `<li class="list-row"><a class="list-row-link" href="#review/${dr.receipt_id}"><div class="list-row-body"><div class="list-row-title">${esc(dr.draft.merchant_name || "Draft receipt")}</div><div class="list-row-meta">${esc(dr.original_filename)}</div></div><strong class="money">${dr.draft.total_sen !== null && dr.draft.total_sen !== undefined ? fmtRM(dr.draft.total_sen) : "—"}</strong></a></li>`).join("")}</ul></section>` : ""}
      <div id="pg-cat-strip" class="snap-strip animate-in stagger-1" role="navigation" aria-label="Filter by category">
        <a class="snap-pill ${!cid ? "is-active" : ""}" data-cat-pill="" href="${qs(wk, null)}">All</a>
        ${cats.map((c) => `<a class="snap-pill ${cid === c.category_id ? "is-active" : ""}" data-cat-pill="${c.category_id}" href="${qs(wk, c.category_id)}">${esc(c.category_name)}</a>`).join("")}
      </div>
      <div id="pg-week-strip" class="snap-strip animate-in stagger-2" role="navigation" aria-label="Filter by budget week">
        <a class="snap-pill ${!wk ? "is-active" : ""}" data-week-pill="" href="${qs(null, cid)}">All weeks</a>
        ${weeks.map((w) => `<a class="snap-pill ${wk === w.week ? "is-active" : ""}" data-week-pill="${w.week}" href="${qs(w.week, cid)}" title="${w.label}">W${w.week}</a>`).join("")}
      </div>
      <section class="panel animate-in stagger-3" aria-label="Expense history"><div id="pg-exp-list-body" class="expenses-list-body"></div></section>
      </div>`;

    const shell = document.getElementById("pg-expenses-shell");
    updateExpensesInPlace(wk, cid, { force: true, initial: true, pushHistory: false });

    shell.addEventListener("click", (e) => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const catPill = e.target.closest("[data-cat-pill]");
      if (catPill) {
        e.preventDefault();
        const curWk = shell.dataset.wk ? Number(shell.dataset.wk) : null;
        const nextCid = catPill.getAttribute("data-cat-pill") ? Number(catPill.getAttribute("data-cat-pill")) : null;
        updateExpensesInPlace(curWk, nextCid, { pushHistory: true, smooth: true, alignStrip: document.getElementById("pg-cat-strip"), alignPill: catPill });
        return;
      }
      const weekPill = e.target.closest("[data-week-pill]");
      if (weekPill) {
        e.preventDefault();
        const curCid = shell.dataset.cid ? Number(shell.dataset.cid) : null;
        const nextWk = weekPill.getAttribute("data-week-pill") ? Number(weekPill.getAttribute("data-week-pill")) : null;
        updateExpensesInPlace(nextWk, curCid, { pushHistory: true, smooth: true, alignStrip: document.getElementById("pg-week-strip"), alignPill: weekPill });
        return;
      }
      const clearBtn = e.target.closest("[data-clear-exp-filters]");
      if (clearBtn) {
        e.preventDefault();
        updateExpensesInPlace(null, null, { pushHistory: true, smooth: true });
      }
    });
  }

  function renderExpenseDetail(root, txId, extra = null) {
    syncNav("expenses");
    const tx = state.expenses.find((e) => e.transaction_id === txId); if (!tx) { location.hash = "#expenses"; return; }
    const sem = state.semesters.find((s) => s.semester_id === tx.semester_id);
    const cats = catsFor(tx.semester_id);
    const cat = cats.find((c) => c.category_id === tx.category_id);
    const vis = catVisual(cat ? cat.category_name : "Other");
    const rec = tx.receipt_id ? state.receipts.find((r) => r.receipt_id === tx.receipt_id) : null;
    const wn = Math.floor(diffDays(tx.transaction_date, sem.start_date) / 7) + 1;
    const v = extra?.vals || { merchant_name: tx.merchant_name, transaction_date: tx.transaction_date, transaction_time: tx.transaction_time || "", invoice_id: tx.invoice_id || "", category_id: String(tx.category_id), total_rm: senToInput(tx.total_sen), memo: tx.memo || "" };
    const cands = extra?.cands || [];
    root.innerHTML = `
      <div class="page-header animate-in"><div style="display:flex; align-items:center; gap:0.75rem;"><span class="cat-badge" style="width:44px; height:44px; background:${vis.tint}; color:${vis.color};">${vis.icon}</span><div><h1 class="page-title">${esc(tx.merchant_name)}</h1><p class="page-meta">${fmtDate(tx.transaction_date)} · Week ${wn}</p></div></div><a class="btn btn-secondary btn-sm" href="#expenses">Back</a></div>
      ${extra?.formError ? `<div class="alert alert-error">${esc(extra.formError)}</div>` : ""}
      <div class="review-layout animate-in stagger-1">
        <section class="panel"><p class="stat-label">Amount</p><p class="available-amount money">${fmtRM(tx.total_sen)}</p><div style="display:flex; gap:0.4rem; margin:0.4rem 0 0.85rem;"><span class="badge badge-received">Saved</span><span class="badge badge-neutral">${tx.entry_source === "scan" ? "Receipt" : "Manual"}</span></div>${rec ? `<div class="viewer-stage"><img src="${rec.orig_url}" alt="Receipt"></div>` : ""}</section>
        <section class="panel"><h2 class="section-title" style="margin-bottom:0.7rem;">Edit</h2>${sem.status === "closed" ? `<p class="stat-label">This semester is closed.</p>` : `<form id="ed-f">
          <div class="field"><label for="ed-m">Merchant</label><input id="ed-m" type="text" required value="${esc(v.merchant_name)}"></div>
          <div class="grid-2"><div class="field"><label for="ed-d">Date</label><input id="ed-d" type="date" required value="${esc(v.transaction_date)}"></div><div class="field"><label for="ed-c">Category</label><select id="ed-c">${cats.map((c) => `<option value="${c.category_id}" ${String(v.category_id) === String(c.category_id) ? "selected" : ""}>${esc(c.category_name)}</option>`).join("")}</select></div></div>
          <div class="field"><label for="ed-t">Amount</label><div class="money-input-wrap"><span class="money-prefix">RM</span><input id="ed-t" type="text" inputmode="decimal" required value="${esc(v.total_rm)}"></div></div>
          <div class="grid-2"><div class="field"><label for="ed-i">Ref no.</label><input id="ed-i" type="text" value="${esc(v.invoice_id)}"></div><div class="field"><label for="ed-tm">Time</label><input id="ed-tm" type="text" value="${esc(v.transaction_time)}"></div></div>
          ${cands.length ? `<div class="panel panel-muted"><div class="checkbox-row"><input id="ed-ad" type="checkbox"><label for="ed-ad" style="margin:0;">Save as separate purchase</label></div><div class="field" style="margin:0;"><label for="ed-dr">Reason</label><input id="ed-dr" type="text"></div></div>` : ""}
          <button type="submit" class="btn btn-primary btn-block">Save changes</button></form>`}</section>
      </div>`;
    document.getElementById("ed-f")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const vals = { merchant_name: document.getElementById("ed-m").value.trim(), transaction_date: document.getElementById("ed-d").value.trim(), transaction_time: document.getElementById("ed-tm").value.trim(), invoice_id: document.getElementById("ed-i").value.trim(), category_id: document.getElementById("ed-c").value, total_rm: document.getElementById("ed-t").value.trim(), memo: v.memo, allow_dup: Boolean(document.getElementById("ed-ad")?.checked), dup_reason: document.getElementById("ed-dr")?.value.trim() || "" };
      const res = await saveExpenseFlow({ sem, excludeId: txId, vals });
      if (!res.ok) { renderExpenseDetail(root, txId, { vals, ...res }); return; }
      setFlash("Updated.", "success");
      renderExpenseDetail(root, txId);
    });
  }

  function renderFunding(root) {
    syncNav("funding");
    const sem = activeSemester(); if (!sem) { location.hash = "#semesters"; return; }
    const d = computeDashboard(sem);
    const pending = state.funding.filter((f) => f.semester_id === sem.semester_id && f.status === "pending");
    const received = state.funding.filter((f) => f.semester_id === sem.semester_id && f.status === "received");
    root.innerHTML = `
      <div class="page-header animate-in"><div><h1 class="page-title">Funding</h1><p class="page-meta">${esc(sem.semester_name)}</p></div>${sem.status === "open" ? `<button type="button" class="btn btn-primary btn-sm" data-open-sheet="add-aid-sheet">+ Add aid</button>` : ""}</div>
      <div class="grid-3 animate-in stagger-1" style="margin-bottom:1rem;">
        <div class="panel" style="margin:0;"><p class="stat-label">Available</p><p class="stat-value money ${d.avail < 0 ? "is-shortfall" : ""}">${fmtRM(d.avail)}</p></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Pending</p><p class="stat-value money">${fmtRM(d.pending)}</p></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Received</p><p class="stat-value money">${fmtRM(d.received)}</p></div>
      </div>
      <section class="panel animate-in stagger-2"><div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.35rem;"><h2 class="section-title">Pending</h2><span class="badge badge-pending">${pending.length}</span></div>
        ${pending.length ? `<ul class="list-rows">${pending.map((f) => `<li class="list-row" style="flex-wrap:wrap;"><div style="flex:1; min-width:170px;"><strong>${esc(f.source_name)}</strong><div class="list-row-meta">${esc(f.source_type)}${f.expected_date ? " · " + fmtDate(f.expected_date) : ""}</div></div><div style="display:flex; align-items:center; gap:0.65rem;"><strong class="money">${fmtRM(f.amount_sen)}</strong>${sem.status === "open" ? `<button type="button" class="btn btn-primary btn-sm" data-open-sheet="receive-sheet" data-fid="${f.funding_id}">Mark received</button>` : ""}</div></li>`).join("")}</ul>` : `<p class="stat-label">Nothing pending.</p>`}
      </section>
      <section class="panel animate-in stagger-3"><div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.35rem;"><h2 class="section-title">Received</h2><span class="badge badge-received">${received.length}</span></div>
        ${received.length ? `<ul class="list-rows">${received.map((f) => `<li class="list-row"><div><strong>${esc(f.source_name)}</strong><div class="list-row-meta">${esc(f.source_type)} · ${fmtDate(f.received_date)}${f.parent_funding_id ? " · Partial" : ""}</div></div><strong class="money">${fmtRM(f.amount_sen)}</strong></li>`).join("")}</ul>` : `<p class="stat-label">No received aid yet.</p>`}
      </section>
      <div id="receive-sheet" class="sheet-backdrop" role="dialog" aria-modal="true"><div class="sheet-card"><div class="sheet-handle"></div>
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.35rem;"><h2 id="rcv-title" class="section-title">Mark received</h2><button type="button" class="btn btn-secondary btn-sm" data-close-sheet>Close</button></div>
        <p id="rcv-hint" class="field-hint" style="margin-bottom:0.75rem;"></p>
        <form id="rcv-form"><div class="field"><label for="rcv-amt">Amount received</label><div class="money-input-wrap"><span class="money-prefix">RM</span><input id="rcv-amt" type="text" inputmode="decimal" required></div></div><div class="field"><label for="rcv-date">Date received</label><input id="rcv-date" type="date" required value="${state.as_of_date}"></div><button type="submit" class="btn btn-primary btn-block">Confirm</button></form>
      </div></div>
      <div id="add-aid-sheet" class="sheet-backdrop" role="dialog" aria-modal="true"><div class="sheet-card"><div class="sheet-handle"></div>
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.7rem;"><h2 class="section-title">Add aid</h2><button type="button" class="btn btn-secondary btn-sm" data-close-sheet>Close</button></div>
        <form id="aid-form"><div class="grid-2"><div class="field"><label for="af-tp">Type</label><select id="af-tp">${SOURCE_TYPES.map((t) => `<option>${t}</option>`).join("")}</select></div><div class="field"><label for="af-st">Status</label><select id="af-st"><option value="pending">Pending</option><option value="received">Received</option></select></div></div>
        <div class="field"><label for="af-nm">Name</label><input id="af-nm" type="text" required placeholder="e.g. Campus Zakat"></div>
        <div class="field"><label for="af-am">Amount</label><div class="money-input-wrap"><span class="money-prefix">RM</span><input id="af-am" type="text" inputmode="decimal" required></div></div>
        <div class="field"><label for="af-dt">Date</label><input id="af-dt" type="date" value="${state.as_of_date}"></div><button type="submit" class="btn btn-primary btn-block">Save aid</button></form>
      </div></div>`;
    wireSheets(root);
    document.getElementById("rcv-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const fid = Number(e.target.getAttribute("data-fid"));
      const entry = state.funding.find((x) => x.funding_id === fid);
      const amt = parseRmToSen(document.getElementById("rcv-amt").value);
      const dt = document.getElementById("rcv-date").value;
      if (!amt.ok || !entry || amt.sen > entry.amount_sen) { setFlash(amt.ok ? "Amount exceeds pending remainder." : amt.error, "error"); render(); return; }
      if (amt.sen === entry.amount_sen) { entry.status = "received"; entry.received_date = dt; setFlash(`Received ${fmtRM(amt.sen)}`, "success"); }
      else {
        entry.amount_sen -= amt.sen;
        state.funding.push({ funding_id: state.next_id.funding++, semester_id: entry.semester_id, parent_funding_id: entry.funding_id, source_type: entry.source_type, source_name: entry.source_name, amount_sen: amt.sen, status: "received", expected_date: entry.expected_date, received_date: dt, memo: "" });
        setFlash(`Received ${fmtRM(amt.sen)} · ${fmtRM(entry.amount_sen)} pending`, "success");
      }
      saveState(state); render();
    });
    document.getElementById("aid-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const amt = parseRmToSen(document.getElementById("af-am").value);
      if (!amt.ok) { setFlash(amt.error, "error"); render(); return; }
      const st = document.getElementById("af-st").value;
      const dt = document.getElementById("af-dt").value || state.as_of_date;
      state.funding.push({ funding_id: state.next_id.funding++, semester_id: sem.semester_id, parent_funding_id: null, source_type: document.getElementById("af-tp").value, source_name: document.getElementById("af-nm").value.trim(), amount_sen: amt.sen, status: st, expected_date: st === "pending" ? dt : null, received_date: st === "received" ? dt : null, memo: "" });
      saveState(state); setFlash("Aid saved.", "success"); render();
    });
  }

  function renderBudget(root) {
    syncNav("budget");
    const sem = activeSemester(); if (!sem) { location.hash = "#semesters"; return; }
    const d = computeDashboard(sem);
    root.innerHTML = `
      <div class="page-header animate-in"><div><h1 class="page-title">Budget</h1><p class="page-meta">14 weeks · ${fmtDate(sem.start_date)} – ${fmtDate(sem.end_date)}</p></div><a class="btn btn-secondary btn-sm" href="#semesters">Edit limits</a></div>
      <div class="grid-3 animate-in stagger-1" style="margin-bottom:1rem;">
        <div class="panel" style="margin:0;"><p class="stat-label">Spent</p><p class="stat-value money">${fmtRM(d.spent)}</p></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Planned</p><p class="stat-value money">${fmtRM(d.planned)}</p></div>
        <div class="panel" style="margin:0;"><p class="stat-label">Left</p><p class="stat-value money ${d.rem < 0 ? "is-shortfall" : ""}">${fmtRM(d.rem)}</p></div>
      </div>
      <div class="snap-strip animate-in stagger-1">${d.weeks.map((w) => `<a class="snap-pill ${w.week === d.currentWeek ? "is-active" : ""}" href="#expenses?week=${w.week}" title="${w.label}"><span>W${w.week}</span><span class="money" style="opacity:0.85;">${fmtRM(w.actual_sen)}</span></a>`).join("")}</div>
      <section class="panel week-chart-desktop animate-in stagger-2"><h2 class="section-title">14-week overview</h2>
        <div class="week-chart">${d.weeks.map((w) => `<a class="week-bar-col ${w.week === d.currentWeek ? "is-current" : ""}" href="#expenses?week=${w.week}"><div class="week-bar-pair"><div class="w-planned" style="height:${w.planned_pct}%;"></div><div class="w-actual ${w.is_over ? "is-over" : ""}" style="height:${w.actual_pct}%;"></div></div><span class="w-label">W${w.week}</span></a>`).join("")}</div>
        <div class="chart-legend"><span><span class="legend-swatch legend-planned"></span>Planned</span><span><span class="legend-swatch legend-actual"></span>Spent</span><span><span class="legend-swatch legend-over"></span>Over plan</span></div>
      </section>
      <div class="cat-grid animate-in stagger-3">${d.categories.map((c) => `
        <a class="panel" href="#expenses?category_id=${c.category_id}" style="margin:0; color:inherit; text-decoration:none; display:block;">
          <div style="display:flex; align-items:center; justify-content:space-between; gap:0.65rem;">
            <div style="display:flex; align-items:center; gap:0.65rem;"><span class="cat-badge" style="background:${c.vis.tint}; color:${c.vis.color};">${c.vis.icon}</span><strong>${esc(c.category_name)}</strong></div>
            ${c.is_over ? `<span class="badge badge-error">${fmtRM(Math.abs(c.remaining_sen))} over</span>` : `<strong class="money" style="font-size:0.9rem;">${fmtRM(c.remaining_sen)} left</strong>`}
          </div>
          <div class="bar-track" style="margin-top:0.7rem;"><div class="bar-fill ${c.is_over ? "is-over" : ""}" style="width:${c.pct}%; background:${c.is_over ? "var(--error-fg)" : c.vis.color};"></div></div>
          <div class="list-row-meta" style="display:flex; justify-content:space-between;"><span><span class="money">${fmtRM(c.spent_sen)}</span> spent</span><span><span class="money">${fmtRM(c.planned_sen)}</span> limit</span></div>
        </a>`).join("")}</div>`;
    centerActivePills(root);
  }

  function renderSemesters(root) {
    syncNav("budget");
    const sem = activeSemester();
    const cats = sem ? catsFor(sem.semester_id) : [];
    const d = sem ? computeDashboard(sem) : null;
    root.innerHTML = `
      <div class="page-header animate-in"><div><h1 class="page-title">Semesters</h1><p class="page-meta">14 weeks · includes breaks</p></div>
        <div class="btn-row"><button type="button" class="btn btn-secondary btn-sm" id="pg-reset-demo">Reset sample</button><button type="button" class="btn btn-secondary btn-sm" id="pg-clear-all">Fresh start</button></div>
      </div>
      ${sem ? `<section class="panel animate-in stagger-1"><h2 class="section-title" style="margin-bottom:0.5rem;">${esc(sem.semester_name)} <span class="badge ${sem.status === "open" ? "badge-received" : "badge-neutral"}">${sem.status === "open" ? "Open" : "Closed"}</span></h2>
        <form id="sc-f"><div class="table-wrap"><table><thead><tr><th>Category</th><th class="amount-right">Limit (RM)</th></tr></thead><tbody>
        ${cats.map((c) => `<tr><td><input type="text" class="sc-n" data-cid="${c.category_id}" value="${esc(c.category_name)}" ${sem.status === "closed" ? "readonly" : ""} style="width:100%;min-height:40px;padding:0.4rem 0.6rem;border:1px solid #9EB1BC;border-radius:10px;"></td><td class="amount-right"><div class="money-input-wrap"><span class="money-prefix">RM</span><input type="text" class="sc-a" value="${senToInput(c.planned_sen)}" ${sem.status === "closed" ? "readonly" : ""} style="min-height:40px;padding:0.4rem 0.6rem;border:1px solid #9EB1BC;border-radius:0 10px 10px 0;"></div></td></tr>`).join("")}
        </tbody></table></div>${sem.status === "open" ? `<button type="submit" class="btn btn-primary" style="margin-top:0.8rem;">Save limits</button>` : ""}</form></section>
        ${sem.status === "open" ? `<section class="panel animate-in stagger-2"><h2 class="section-title" style="margin-bottom:0.4rem;">Close term</h2><p class="field-hint" style="margin-bottom:0.7rem;">Balance <strong class="money">${fmtRM(d.avail)}</strong></p><form id="cl-f" class="grid-3"><div class="field"><label for="cl-n">Next semester</label><input id="cl-n" type="text" required placeholder="Semester 2"></div><div class="field"><label for="cl-s">Start date</label><input id="cl-s" type="date" required value="${addDaysIso(sem.end_date, 1)}"></div><div class="field" style="display:flex; align-items:end;"><button type="submit" class="btn btn-secondary btn-block">Close term</button></div></form></section>` : ""}` : ""}
      <section class="panel animate-in stagger-3"><h2 class="section-title" style="margin-bottom:0.65rem;">New semester</h2><form id="ns-f" class="grid-3">
        <div class="field"><label for="ns-n">Name</label><input id="ns-n" type="text" required placeholder="Semester 1"></div>
        <div class="field"><label for="ns-s">Start date</label><input id="ns-s" type="date" required value="2026-10-05"></div>
        <div class="field"><label for="ns-r">Opening (RM)</label><input id="ns-r" type="text" inputmode="decimal" value="0.00"></div>
        <div><button type="submit" class="btn btn-primary">Create semester</button></div>
      </form></section>`;
    document.getElementById("pg-reset-demo").addEventListener("click", () => { saveState(makeDemoState()); setFlash("Sample loaded.", "success"); location.hash = "#home"; render(); });
    document.getElementById("pg-clear-all").addEventListener("click", () => { saveState(makeEmptyState()); location.hash = "#home"; render(); });
    document.getElementById("sc-f")?.addEventListener("submit", (e) => {
      e.preventDefault();
      for (const tr of e.target.querySelectorAll("tbody tr")) {
        const amt = parseRmToSen(tr.querySelector(".sc-a").value, { allowZero: true });
        if (!amt.ok) { setFlash(amt.error, "error"); render(); return; }
        const c = state.categories.find((x) => x.category_id === Number(tr.querySelector(".sc-n").getAttribute("data-cid")));
        if (c) { c.category_name = tr.querySelector(".sc-n").value.trim() || c.category_name; c.planned_sen = amt.sen; }
      }
      saveState(state); setFlash("Limits saved.", "success"); location.hash = "#budget";
    });
    document.getElementById("cl-f")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const ns = document.getElementById("cl-s").value;
      if (ns <= sem.end_date) { setFlash("Pick a later start date.", "error"); render(); return; }
      const carry = Math.max(0, d.avail); sem.status = "closed";
      const nid = state.next_id.semester++;
      state.semesters.push({ semester_id: nid, semester_name: document.getElementById("cl-n").value.trim(), start_date: ns, end_date: addDaysIso(ns, 97), rollover_sen: carry, previous_semester_id: sem.semester_id, status: "open" });
      cats.forEach((c) => state.categories.push({ category_id: state.next_id.category++, semester_id: nid, category_name: c.category_name, planned_sen: c.planned_sen }));
      state.active_semester_id = nid; saveState(state); setFlash(`Carried forward ${fmtRM(carry)}`, "success"); location.hash = "#home";
    });
    document.getElementById("ns-f").addEventListener("submit", (e) => {
      e.preventDefault();
      const s = document.getElementById("ns-s").value, en = addDaysIso(s, 97);
      if (state.semesters.some((x) => x.start_date <= en && x.end_date >= s)) { setFlash("Dates overlap another term.", "error"); render(); return; }
      const r = parseRmToSen(document.getElementById("ns-r").value, { allowZero: true });
      if (!r.ok) { setFlash(r.error, "error"); render(); return; }
      const nid = state.next_id.semester++;
      state.semesters.push({ semester_id: nid, semester_name: document.getElementById("ns-n").value.trim(), start_date: s, end_date: en, rollover_sen: r.sen, previous_semester_id: null, status: "open" });
      [["Food", 70000], ["Transportation", 20000], ["Academic Materials", 20000], ["Mobile & Data", 10000], ["Personal & Other", 20000]].forEach(([n, p]) => state.categories.push({ category_id: state.next_id.category++, semester_id: nid, category_name: n, planned_sen: p }));
      state.active_semester_id = nid; saveState(state); location.hash = "#home";
    });
  }

  function render() {
    renderFlash();
    const root = document.getElementById("app-view");
    const [path, qs] = (location.hash || "#home").slice(1).split("?");
    const query = Object.fromEntries(new URLSearchParams(qs || ""));
    if (!path || path === "home") renderHome(root);
    else if (path === "scan") renderScan(root);
    else if (path.startsWith("review/")) renderReview(root, Number(path.split("/")[1]));
    else if (path === "manual") renderManual(root);
    else if (path === "expenses") renderExpenses(root, query);
    else if (path.startsWith("expense/")) renderExpenseDetail(root, Number(path.split("/")[1]));
    else if (path === "funding") renderFunding(root);
    else if (path === "budget") renderBudget(root);
    else if (path === "semesters") renderSemesters(root);
    else renderHome(root);
    applyMask();
  }

  const addSheet = document.getElementById("add-sheet");
  document.querySelectorAll("[data-open-add-sheet]").forEach((b) => b.addEventListener("click", () => addSheet.classList.add("is-open")));
  addSheet.querySelectorAll("[data-close-add-sheet]").forEach((b) => b.addEventListener("click", () => addSheet.classList.remove("is-open")));
  addSheet.addEventListener("click", (e) => { if (e.target === addSheet) addSheet.classList.remove("is-open"); });
  document.querySelectorAll("[data-toggle-mask]").forEach((b) => b.addEventListener("click", () => { isMasked = !isMasked; sessionStorage.setItem(MASK_KEY, isMasked ? "1" : "0"); applyMask(); }));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.querySelectorAll(".sheet-backdrop.is-open").forEach((s) => s.classList.remove("is-open")); });

  window.addEventListener("hashchange", render);
  window.addEventListener("popstate", render);
  ensureSeedKeys().then(render);
})();
