# PocketLedger AI — FYP1 Flask Web Prototype

- **Live Web App (GitHub Pages interactive edition):** https://hikari9riki.github.io/pocketledger-fyp1/
- **Full Python + RapidOCR + SQLite Backend in GitHub Cloud (Codespaces):** https://codespaces.new/Hikari9Riki/pocketledger-fyp1
- **Local Server:** `http://127.0.0.1:8000` (run `python app.py`)

Local, offline-capable Flask web prototype implementing the five FYP1 features specified in `E:\Project\antigravity\Project FYP 1\docs\fyp1_design\` (branch `design/v2-flask-prototype-flutter-app`).

## Features

1. **Offline AI Receipt Scanner** — Validates JPG, PNG, and multi-page PDF receipts (up to 16 MiB, 25 MP, 5 PDF pages at 200 DPI), runs OpenCV preprocessing (EXIF orientation, Laplacian sharpness check, conservative perspective dewarp, 50:50 CLAHE blend), and extracts text via local **RapidOCR + ONNX Runtime**.
2. **Editable Receipt Review & Manual Entry** — Responsive split pane (desktop) and in-page **View original** drawer (mobile), field-level warnings, blank total when unreadable, editable line items/adjustments, resumable drafts, and manual entry without a receipt.
3. **Three-Tier Duplicate Detection** — Checks original-file SHA-256, merchant-scoped `invoice_key`, and canonical `transaction_hash` across scanned and manual records. Supports deliberate distinct-purchase resolution requiring a verified distinct time or reference plus a reason.
4. **Student Funding Aid Tracker** — Keeps **Pending** aid separate from **Available funds**, records full or partial disbursements inside a single atomic SQLite transaction, and prevents double-counting via `operation_log` request IDs.
5. **Smart 14-Week Semester Budget** — Continuous 98-day calendar including holidays (`week = (date - start).days // 7 + 1`), integer-sen arithmetic, independent SQL aggregates, 14-week chart + accessible data table, revision-checked edits on open terms, and one-time positive rollover on close.

## Antigravity Skill

This repository includes the distilled design skill at:

- [`.agents/skills/pocketledger-fyp1-design/SKILL.md`](.agents/skills/pocketledger-fyp1-design/SKILL.md)

It is also mirrored globally at `C:\Users\kaneki-window\.gemini\config\skills\pocketledger-fyp1-design\`.

## Quick Start (Windows PowerShell)

```powershell
cd "E:\Project\antigravity\Project Development FYP 1"

# (Optional) Load the official Week 4 IIUM worked example
.\.venv\Scripts\python.exe seed_demo.py

# Start the local Flask server (offline, zero CDNs)
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:8000` in your browser.

### Setup from Scratch

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Covers **F1–F22** and **F24** (plus layout parser regression tests, backup/restore, and a real offline RapidOCR + PyMuPDF smoke test). **F23** is reserved for the standalone Flutter mobile app milestone.

## Project Layout

```text
app.py                  # Flask app factory & local entry point
config.py               # Limits, paths, and instance secret management
seed_demo.py            # CLI loader for the Week 4 IIUM demo fixture
db/
  connection.py         # SQLite explicit transactions, migrations, backup/restore
  migrations/           # 001_initial.sql (5 core ERD tables + operation_log)
routes/                 # Dashboard, semesters, receipts, expenses, funding
services/               # Integer-sen domain logic, OCR, preprocessing, layout parser
templates/              # Mobile-first Jinja templates (zero CDN links)
static/                 # Local offline CSS and vanilla JS
tests/                  # F1-F22, F24, parser, and real RapidOCR tests
instance/               # Gitignored runtime SQLite DB, originals, and previews
```
