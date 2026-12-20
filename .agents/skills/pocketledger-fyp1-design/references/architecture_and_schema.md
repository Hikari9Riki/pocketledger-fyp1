# Architecture & SQLite Schema

## Stack & Runtime Rules

- **Framework:** Flask 3 + Jinja2 + plain JS (zero CDNs, 100% locally packaged assets for offline use).
- **Database:** SQLite via Python `sqlite3` with `isolation_level=None`, `row_factory=sqlite3.Row`, `PRAGMA foreign_keys = ON`, and `PRAGMA busy_timeout = 5000` on every connection.
- **Transactions:** Wrap all multi-step writes in `BEGIN IMMEDIATE` ... `COMMIT` (with `ROLLBACK` on error). Keep OCR inference strictly outside database write transactions.
- **Money & Dates:** Integer `*_sen` (100 sen = RM1.00) parsed once via `Decimal`. Academic dates use ISO `YYYY-MM-DD` (Malaysian local calendar). Audit timestamps use UTC ISO strings.
- **Private Storage:** Store originals and previews inside `instance/receipts/` and `instance/previews/` with generated UUID filenames. Serve previews strictly via DB lookup + path-containment check (`is_relative_to`). Never expose filesystem paths to clients.
- **Offline Serving:** Bind to `127.0.0.1:8000` by default. Serialize RapidOCR CPU calls with a process-level `threading.Lock()`.

## Relational Schema (`db/migrations/001_initial.sql`)

Five core ERD tables plus `operation_log` and `schema_migrations`:

1. **`semester`** — `semester_id`, `semester_name`, `start_date`, `end_date` (`CHECK(end_date = date(start_date, '+97 days'))`), `duration_weeks` (`CHECK = 14`), `rollover_sen` (`CHECK >= 0`), `previous_semester_id` (`UNIQUE` FK), `status` (`'open'|'closed'`), `created_at`.
2. **`budget_category`** — `category_id`, `semester_id` (FK), `category_name`, `planned_sen` (`CHECK >= 0`), `UNIQUE(semester_id, category_name)`, `UNIQUE(semester_id, category_id)`.
3. **`funding_aid`** — `funding_id`, `semester_id` (FK), `parent_funding_id` (nullable FK for partial disbursements), `source_type`, `source_name`, `amount_sen` (`CHECK > 0`), `status` (`'pending'|'received'`), `expected_date`, `received_date` (NULL when pending, required when received), `request_id` (`UNIQUE`), `memo`, `created_at`.
4. **`receipt_document`** — `receipt_id`, `public_id` (`UNIQUE` UUID), `file_path`, `original_filename`, `media_type`, `page_count`, `file_hash` (`UNIQUE` SHA-256 of raw bytes), `raw_ocr_json`, `draft_json`, `confirmed_json`, `draft_revision`, `confidence_flag` (`0|1`), `status` (`'draft'|'confirmed'|'discarded'`), `uploaded_at`. Unconfirmed discarded drafts delete their DB row and unreferenced files so the same file can be uploaded again later.
5. **`expense_transaction`** — `transaction_id`, `revision` (`>= 1`), `semester_id`, `category_id`, `receipt_id` (`UNIQUE` nullable FK), `merchant_name`, `transaction_date`, `transaction_time`, `invoice_id`, `invoice_key`, `total_sen` (`CHECK > 0`), `currency` (`'MYR'`), `entry_source` (`'scan'|'manual'`), `duplicate_hash`, `confirmed_identity` (`UNIQUE`), `duplicate_resolution_reason`, `request_id` (`UNIQUE`), `memo`, `created_at`, `updated_at`. Composite FK `(semester_id, category_id) REFERENCES budget_category(semester_id, category_id)`. `CHECK(entry_source = 'manual' OR receipt_id IS NOT NULL)`.
6. **`operation_log`** — `(operation_scope, request_id)` PK, `payload_hash`, `result_json`, `created_at`. Used to return the original saved result on exact retries and reject conflicting reuse of the same `request_id`.

### Critical Query Invariant

Never join `funding_aid` and `expense_transaction` in a single `SUM(...)` query (causes row multiplication). Always execute separate aggregate queries per table and combine in Python.

## HTTP Route Contracts

| Route | Purpose | Key Status Codes |
| --- | --- | --- |
| `GET /`, `GET /dashboard` | Active/selected semester summary, aid, categories, 14-week chart | `200` |
| `GET/POST /semesters` | List or create a 14-week semester | `200`, `201`, `302`, `422`, `409` |
| `GET/POST /semesters/<id>/categories` | Edit category allocations | `200`, `302`, `422`, `409` |
| `POST /semesters/<id>/close` | Close term and transfer positive rollover once | `200`, `302`, `409`, `422` |
| `GET /receipts/new` | Scan/upload JPG, PNG, PDF or go to manual entry | `200` |
| `POST /receipts/scan` | Hash check, offline OCR, create draft or reopen existing | `200`, `201`, `302`, `400`, `413`, `422`, `503` |
| `GET /receipts/<id>/review` | Responsive split/drawer draft review | `200`, `404` |
| `POST /receipts/<id>/draft` | Save draft edits without affecting spending | `200`, `302`, `409`, `422` |
| `POST /receipts/<id>/confirm` | Audit, dedup check, commit expense | `200`, `201`, `302`, `409`, `422` |
| `POST /receipts/<id>/discard` | Delete unconfirmed draft and unreferenced files | `200`, `302`, `409` |
| `GET /receipts/<id>/preview` | Stream original/enhanced preview (`?variant=&page=`) | `200`, `404` |
| `GET/POST /expenses/manual` | Manual expense without receipt | `200`, `201`, `302`, `409`, `422` |
| `GET /expenses` | Filtered ledger (semester, week, category) + drafts | `200` |
| `GET /expenses/<id>` | Expense detail + edit form (if open term) | `200`, `404` |
| `POST /expenses/<id>/edit` | Revision-checked edit in open term | `200`, `302`, `409`, `422` |
| `GET/POST /funding` | Pending & received aid tracker | `200`, `201`, `302`, `422` |
| `POST /funding/<id>/receive` | Full or partial disbursement inside one transaction | `200`, `302`, `409`, `422` |
| `GET /budget` | 14-week chart, dated table, category breakdown, close preview | `200` |
| `POST /demo/seed` | Load official Week 4 IIUM worked example (empty DB helper) | `302`, `200` |
