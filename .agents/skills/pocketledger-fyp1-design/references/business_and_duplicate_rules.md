# Business & Duplicate Rules

## Integer-Sen Financial Formulas

```text
received_aid_sen     = SUM(funding_aid.amount_sen WHERE status='received' AND received_date <= as_of_date)
pending_aid_sen      = SUM(funding_aid.amount_sen WHERE status='pending')
actual_expenses_sen  = SUM(expense_transaction.total_sen WHERE transaction_date <= as_of_date)
available_funds_sen  = semester.rollover_sen + received_aid_sen - actual_expenses_sen
planned_total_sen    = SUM(budget_category.planned_sen)
budget_remaining_sen = planned_total_sen - actual_expenses_sen
category_remaining   = planned_category_sen - category_actual_sen
```

- Draft saves and edits contribute **RM0.00** to spending until confirmation succeeds.
- Editing a confirmed purchase from `X` to `Y` shifts `available_funds_sen` by `X - Y` and moves spend cleanly between the old and new week/category.
- Planned allocations are independent of currently received funds. Negative `available_funds_sen` and negative `category_remaining` are displayed explicitly as shortfalls/overages.

## 14-Week Continuous Calendar

- Every semester spans **98 calendar days** (`end_date = start_date + 97 days`).
- Weekends, public holidays, and mid-semester breaks count normally — the budget does not pause or extend.
- `week_number = (transaction_date - semester_start_date).days // 7 + 1` (valid range: `1` through `14`).
- Reject dates before day `0` or after day `97`.
- Weekly category allocation uses exact integer division, distributing leftover sen one at a time to the earliest weeks:
  ```python
  def weekly_plan(planned_sen: int, weeks: int = 14) -> list[int]:
      q, r = divmod(planned_sen, weeks)
      return [q + (i < r) for i in range(weeks)]
  ```
  Example: `RM100.00` (`10000` sen) → weeks 1–4 get `RM7.15`, weeks 5–14 get `RM7.14` (sum = `RM100.00`).

## Receipt Monetary Audit

- Keep missing OCR values as `None` (never coerce missing `total` to `0`). If total is missing, leave the field blank and warn: `"Enter the total printed on the receipt."`
- `items_sum_sen = sum(net_line_total_sen)`
- `expected_total_sen = items_sum_sen + discount_sen + service_sen + exclusive_tax_sen + rounding_sen`
- Note: `discount_sen` and `rounding_sen` are signed integers; inclusive tax already inside item totals is not double-counted.
- Validate subtotal match and `cash_paid_sen - change_sen == total_sen` when clear.
- Blur warning triggers below Laplacian variance `60.0`; low box confidence triggers below `0.65`; aggregate confidence threshold is `0.80`.
- Total-only confirmation is permitted when itemized detail is incomplete and the student explicitly confirms the printed total.

## Three-Tier Duplicate Detection

1. **Exact file (`file_hash`)** — SHA-256 of original uploaded bytes before transformation.
   - Linked to a `confirmed` expense → open existing expense; block second debit.
   - Linked to a `draft` → resume existing draft without re-running OCR.
2. **Merchant-scoped invoice (`invoice_key`)** — `None` when invoice ID is blank; otherwise SHA-256 of `["inv-v1", norm(merchant), norm(invoice_id)]`. Different merchants may share invoice numbers.
3. **Canonical transaction (`duplicate_hash`)** — Exact formula:
   ```python
   normalized = " ".join(unicodedata.normalize("NFKC", merchant).casefold().split())
   payload = ["v1", normalized, date_iso, amount_sen, currency]
   sha256(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
   ```

### Distinct-Purchase Resolution

- Ordinary confirmation is blocked (`409 possible_duplicate`) whenever `duplicate_hash` or `invoice_key` matches another saved transaction (excluding self during edits).
- **Save as separate purchase** requires:
  1. Non-empty `reason`.
  2. No matching non-null `invoice_key`.
  3. Either a distinct non-empty `invoice_id` OR a valid `transaction_time` (`HH:MM` / `HH:MM:SS`) distinct from every matching candidate.
- `confirmed_identity` hashes `duplicate_hash` plus the distinguishing reference/time so reusing that same evidence a second time still collides.

## Partial Funding & Closed-Term Rollover

- **Full receipt:** Update pending row to `received` with `received_date` and verify status transition.
- **Partial receipt (`0 < receive_sen < pending.amount_sen`):** In one `BEGIN IMMEDIATE` transaction, decrement pending row by `receive_sen` and insert a new `received` row with `parent_funding_id` pointing to the original pending row.
- **Stale/excessive payment:** Reject if `receive_sen > remaining_pending_sen` and return current remaining pending amount.
- **Idempotency:** Checked via `operation_log('funding_receive', request_id)`.
- **Closed semester:** Read-only. Reject expense creation, confirmation, and edits on closed terms. On close, transfer positive `available_funds_sen` once to successor `rollover_sen` (`UNIQUE previous_semester_id`). If negative, show shortfall and set successor rollover to `0` (debt carryover is outside FYP1).
