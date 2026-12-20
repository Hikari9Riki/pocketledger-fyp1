# PocketLedger AI · FYP1 Development Rules

Refer to `.agents/skills/pocketledger-fyp1-design/SKILL.md` for the complete PocketLedger AI FYP1 design specification (`design/v2-flask-prototype-flutter-app`).

## Always-On Conventions

- Keep Flask routes focused on request parsing, CSRF/input handling, and responses. Put financial, OCR, duplicate, funding, and budget rules in `services/`.
- Name monetary fields with the suffix `_sen`. Parse RM decimal strings via `Decimal` at boundaries and store/compute strictly as integer sen. Keep unknown OCR amounts as `None` (distinct from `0`).
- Use ISO `YYYY-MM-DD` dates for the Malaysian academic calendar (14 continuous weeks = 98 calendar days, including holidays). Store audit timestamps in UTC.
- Use parameterized SQL, `PRAGMA foreign_keys = ON`, `isolation_level = None`, and explicit `BEGIN IMMEDIATE` transactions for linked writes. Keep OCR strictly outside DB write transactions.
- Never join `funding_aid` and `expense_transaction` in a single `SUM` query; aggregate each table independently.
- Maintain idempotency via `operation_log` and unique `request_id`. Return structured field errors and preserve user input after rejected submissions.
- Escape all recognized receipt text in templates. Keep `instance/`, `.venv/`, model caches, and personal receipts outside version control.
- Use 100% locally packaged CSS/JS/SVG assets — zero CDN references — so the app runs offline.
- Run `.\.venv\Scripts\python.exe -m pytest -v` after behavioral changes.
