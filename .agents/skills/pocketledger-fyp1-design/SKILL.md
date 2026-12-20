---
name: pocketledger-fyp1-design
description: >-
  Authoritative specification and workflow guide for PocketLedger AI (FYP1 Flask web prototype and FYP2/Flutter continuity).
  Use whenever building, modifying, reviewing, or testing PocketLedger AI features: offline RapidOCR receipt scanning (JPG/PNG/PDF),
  editable receipt review and manual entry, three-tier duplicate detection and distinct-purchase resolution, student funding aid tracking
  with partial disbursements, 14-week continuous semester budgeting with rollover, responsive mobile-first UI, or F1-F24 acceptance tests.
---

# PocketLedger AI · FYP1 Design Skill

PocketLedger AI helps Malaysian university students (initially IIUM) answer two questions across a **14-week continuous semester** (98 calendar days, including holidays and mid-semester breaks):

1. **How much money has actually arrived?** (`available_funds_sen` — excludes pending aid)
2. **How does spending compare with the 14-week plan?** (`budget_remaining_sen` — tracks planned allocations minus confirmed spending)

- **FYP1 deliverable:** Responsive local **Flask + SQLite + OpenCV + RapidOCR + PyMuPDF** web prototype (`http://127.0.0.1:8000`), designed mobile-first (`360 px`) and adapted to laptop width (`1280 px`).
- **Final product (FYP2/standalone):** Standalone Flutter mobile app with on-device OCR/storage (`F23` reserved for physical phone offline verification).
- **Upstream design source:** `E:\Project\antigravity\Project FYP 1\docs\fyp1_design\` (branch `design/v3-consumer-visual-ux`, tag `v3.0-consumer-visual-ux`).

## Core Five Features

1. **AI Receipt Scanner** — Local JPG, PNG, and multi-page PDF decoding (16 MiB cap, 25 MP cap, max 5 PDF pages at 200 DPI), EXIF orientation, Laplacian sharpness check (`< 60`), conservative 4-corner perspective dewarp, 50:50 CLAHE blend, and offline RapidOCR with ONNX Runtime.
2. **Editable Digital Receipt & Manual Entry** — Draft review alongside original/enhanced previews, field-level warnings, blank total on missing amount (`"Enter the total printed on the receipt."`), editable line items and total-only verification, resumable drafts, and manual entry for purchases without a receipt.
3. **Three-Tier Duplicate Detection** — Original-file SHA-256 (`file_hash`), merchant-scoped `invoice_key`, and versioned canonical `transaction_hash` (`["v1", normalized_merchant, date_iso, amount_sen, currency]`). Distinct repeat purchases require verified distinct reference/time + reason.
4. **Student Funding Aid Tracker** — Separate **Received** vs **Pending** totals, partial payment split inside one SQLite write transaction (`parent_funding_id`), idempotent `request_id` replay protection.
5. **Smart Semester Budget** — Continuous 14-week calendar (`end_date = start_date + 97 days`), integer-sen weekly distribution (remainder distributed 1 sen/week to earliest weeks), separate aggregate queries (never cross-join funding and expenses), saved-expense revision locking, and one-time positive rollover on semester close.

## v3 Consumer Visual UX Rules

- **Zero developer jargon:** Never show CLI commands (`python app.py`), library names (`OpenCV`, `RapidOCR`, `PyMuPDF`, `SQLite`, `SHA-256`), revision numbers, raw blur floats, or mode banners in student screens.
- **Word budgets:** Screen titles 1–3 words, buttons 1–3 words, badges 1–2 words, no paragraph subtitles beneath headings.
- **Visual dashboard:** Home pairs a **Balance Hero** card with an interactive **Spending Donut Chart** (max 5 slices + `Other`, `RM350.00 / Spent` in centre, tap/keyboard slice pop + category icon chips) and `36–38 px` tinted category icon badges across rows and budget cards.
- **Native app-shell scroll & M3 motion:** `100dvh` app shell (`overscroll-behavior-y: contain`), frosted sticky top bar, horizontal snap-scrolling pill strips (`scroll-snap-type: x proximity`), slide-up bottom sheets, and GPU-composited M3 easing curves respecting `prefers-reduced-motion: reduce`.

## Reference Guides

- [Architecture & SQLite Schema](./references/architecture_and_schema.md) — 5 ERD tables + `operation_log`, `PRAGMA foreign_keys = ON`, `BEGIN IMMEDIATE`, and Flask route/JSON contracts.
- [Business & Duplicate Rules](./references/business_and_duplicate_rules.md) — Exact integer `_sen` formulas, 14-week holiday calendar, monetary audit, 3-tier dedup, distinct-purchase resolution, partial aid split, revision edits, and rollover.
- [UI & Design System](./references/ui_and_design_system.md) — Colour tokens (`>= 4.5:1`), typography (`tabular-nums`, `RM1,421.50`, `28 Oct 2026`), mobile bottom nav + desktop rail, responsive receipt viewer, and Week 4 IIUM worked example.
- [Acceptance Tests F1–F24](./references/acceptance_tests_f1_f24.md) — Complete matrix for `F1`–`F22`, `F24` (plus `F23` Flutter handoff), and failure/concurrency checks.

## Verification Workflow

Run all commands from `E:\Project\antigravity\Project Development FYP 1`:

```powershell
# Run full automated test suite (F1-F22, F24, layout parser, real offline RapidOCR smoke)
.\.venv\Scripts\python.exe -m pytest -v

# Seed the official Week 4 IIUM worked example into instance/pocketledger.sqlite3
.\.venv\Scripts\python.exe seed_demo.py

# Start the local offline Flask server at http://127.0.0.1:8000
.\.venv\Scripts\python.exe app.py
```
