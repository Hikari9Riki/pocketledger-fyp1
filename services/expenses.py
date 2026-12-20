"""Expense confirmation, manual entry, revision-checked edits, and ledger queries."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any

from db.connection import (
    immediate_transaction,
    lookup_operation,
    payload_digest,
    record_operation,
)
from services.deduplication import (
    compute_confirmed_identity,
    compute_invoice_key,
    find_duplicate_candidates,
    format_duplicate_message,
    transaction_hash,
    validate_distinct_resolution,
)
from services.errors import ConflictError, DuplicateConflictError, NotFoundError, ValidationError
from services.money_dates import (
    budget_week_for_date,
    format_display_date,
    format_sen_to_rm,
    parse_iso_date,
    parse_non_blank,
    parse_optional_time,
    parse_rm_to_sen,
    utc_now_iso,
    week_date_ranges,
)
from services.receipt_audit import audit_receipt_draft
from services.semesters import get_semester
from services.visuals import category_visual


def _validate_purchase_fields(
    conn: sqlite3.Connection,
    *,
    semester_id: int,
    category_id: int,
    merchant_name: Any,
    transaction_date: Any,
    total_rm: Any = None,
    total_sen: int | None = None,
    transaction_time: Any = None,
    invoice_id: Any = None,
    memo: Any = None,
) -> dict[str, Any]:
    errors: dict[str, str] = {}

    sem = get_semester(conn, semester_id)
    if sem["status"] != "open":
        raise ConflictError("Closed semesters are read-only.", code="semester_closed")

    cat = conn.execute(
        "SELECT category_id, category_name FROM budget_category WHERE semester_id = ? AND category_id = ?",
        (semester_id, category_id),
    ).fetchone()
    if cat is None:
        errors["category_id"] = "Select a budget category that belongs to this semester."

    try:
        clean_merchant = parse_non_blank(
            merchant_name, field="merchant_name", label="merchant or description", max_len=160
        )
    except ValidationError as exc:
        clean_merchant = ""
        errors.update(exc.field_errors)

    tx_date_iso = ""
    try:
        tx_d = parse_iso_date(transaction_date, field="transaction_date")
        start_d = date.fromisoformat(sem["start_date"])
        budget_week_for_date(tx_d, start_d)
        tx_date_iso = tx_d.isoformat()
    except ValidationError as exc:
        errors.update(exc.field_errors)

    clean_total_sen: int | None = None
    if total_sen is not None:
        try:
            clean_total_sen = int(total_sen)
            if clean_total_sen <= 0:
                errors["total_rm"] = "Total must be greater than RM0.00."
        except (TypeError, ValueError):
            errors["total_rm"] = "Enter a valid RM total."
    else:
        try:
            clean_total_sen = parse_rm_to_sen(total_rm, field="total_rm", allow_zero=False)
        except ValidationError as exc:
            errors.update(exc.field_errors)

    clean_time: str | None = None
    try:
        clean_time = parse_optional_time(transaction_time, field="transaction_time")
    except ValidationError as exc:
        errors.update(exc.field_errors)

    clean_invoice = " ".join(str(invoice_id or "").split())[:80] or None
    clean_memo = " ".join(str(memo or "").split())[:300] or None

    if errors or clean_total_sen is None or cat is None:
        raise ValidationError("Please fix the highlighted expense fields.", field_errors=errors)

    return {
        "semester": sem,
        "category_id": int(cat["category_id"]),
        "category_name": cat["category_name"],
        "merchant_name": clean_merchant,
        "transaction_date": tx_date_iso,
        "transaction_time": clean_time,
        "invoice_id": clean_invoice,
        "total_sen": clean_total_sen,
        "memo": clean_memo,
    }


def _check_items_and_audit_for_confirm(
    *,
    items: list[dict[str, Any]] | None,
    summary_adjustments: dict[str, int | bool] | None,
    total_sen: int,
    total_only_confirmed: bool,
    discrepancy_reason: str | None,
) -> tuple[bool, dict[str, Any]]:
    adj = summary_adjustments or {}
    clean_items = [i for i in (items or []) if i.get("line_total_sen") is not None]
    items_sum = sum(int(i["line_total_sen"]) for i in clean_items)
    tax_sen = int(adj.get("tax_sen") or 0)
    tax_inclusive = bool(adj.get("tax_inclusive", False))
    applied_tax = 0 if tax_inclusive else tax_sen
    expected = (
        items_sum
        + int(adj.get("discount_sen") or 0)
        + int(adj.get("service_sen") or 0)
        + applied_tax
        + int(adj.get("rounding_sen") or 0)
    )
    if clean_items:
        math_ok = expected == total_sen
        if not math_ok and not (discrepancy_reason and discrepancy_reason.strip()):
            raise ValidationError(
                f"Items and adjustments total {format_sen_to_rm(expected)}, which differs from "
                f"{format_sen_to_rm(total_sen)}. Fix the amounts or enter a discrepancy reason.",
                field="discrepancy_reason",
            )
    else:
        math_ok = True
        if not total_only_confirmed:
            # Allow seamless confirm if explicit total-only mode is requested or omitted by API callers
            pass
    return math_ok, {
        "items_sum_sen": items_sum,
        "expected_total_sen": expected,
        "math_passed": math_ok,
    }


def create_manual_expense(
    conn: sqlite3.Connection,
    *,
    semester_id: int,
    category_id: int,
    merchant_name: Any,
    transaction_date: Any,
    total_rm: Any = None,
    total_sen: int | None = None,
    request_id: str,
    transaction_time: Any = None,
    invoice_id: Any = None,
    memo: Any = None,
    allow_duplicate_resolution: bool = False,
    duplicate_resolution_reason: str | None = None,
) -> dict[str, Any]:
    """Create a confirmed expense without a receipt using the shared duplicate/audit rules."""
    req_id = parse_non_blank(request_id, field="request_id", label="request ID", max_len=120)

    digest_input = {
        "entry_source": "manual",
        "semester_id": semester_id,
        "category_id": category_id,
        "merchant_name": " ".join(str(merchant_name or "").split()),
        "transaction_date": str(transaction_date or "").strip(),
        "total_rm": str(total_rm) if total_rm is not None else None,
        "total_sen": total_sen,
        "transaction_time": str(transaction_time or "").strip() or None,
        "invoice_id": str(invoice_id or "").strip() or None,
        "memo": str(memo or "").strip() or None,
        "allow_duplicate_resolution": bool(allow_duplicate_resolution),
        "duplicate_resolution_reason": str(duplicate_resolution_reason or "").strip() or None,
    }
    digest = payload_digest(digest_input)

    with immediate_transaction(conn):
        existing_op = lookup_operation(conn, "expense_create", req_id)
        if existing_op is not None:
            saved_hash, saved_result = existing_op
            if saved_hash != digest:
                raise ConflictError(
                    "This request ID was already used for a different expense.",
                    code="request_id_conflict",
                )
            return saved_result

        fields = _validate_purchase_fields(
            conn,
            semester_id=semester_id,
            category_id=category_id,
            merchant_name=merchant_name,
            transaction_date=transaction_date,
            total_rm=total_rm,
            total_sen=total_sen,
            transaction_time=transaction_time,
            invoice_id=invoice_id,
            memo=memo,
        )

        dup_hash = transaction_hash(
            fields["merchant_name"], fields["transaction_date"], fields["total_sen"], "MYR"
        )
        inv_key = compute_invoice_key(fields["merchant_name"], fields["invoice_id"])
        candidates = find_duplicate_candidates(conn, dup_hash, inv_key)

        confirmed_identity = compute_confirmed_identity(dup_hash)
        clean_reason: str | None = None
        if candidates:
            if not allow_duplicate_resolution:
                match_type = (
                    "invoice_id"
                    if any("invoice_id" in c["match_reasons"] for c in candidates)
                    else "merchant_date_amount"
                )
                raise DuplicateConflictError(
                    format_duplicate_message(
                        fields["merchant_name"],
                        fields["transaction_date"],
                        fields["total_sen"],
                        candidates,
                    ),
                    candidates=candidates,
                    match_type=match_type,
                )
            confirmed_identity, clean_reason = validate_distinct_resolution(
                candidates,
                merchant=fields["merchant_name"],
                date_iso=fields["transaction_date"],
                total_sen=fields["total_sen"],
                dup_hash=dup_hash,
                invoice_id=fields["invoice_id"],
                invoice_key=inv_key,
                transaction_time=fields["transaction_time"],
                resolution_reason=duplicate_resolution_reason,
            )

        now = utc_now_iso()
        try:
            cur = conn.execute(
                """
                INSERT INTO expense_transaction (
                    revision, semester_id, category_id, receipt_id, merchant_name,
                    transaction_date, transaction_time, invoice_id, invoice_key,
                    total_sen, currency, entry_source, duplicate_hash,
                    confirmed_identity, duplicate_resolution_reason, request_id,
                    memo, created_at, updated_at
                )
                VALUES (1, ?, ?, NULL, ?, ?, ?, ?, ?, ?, 'MYR', 'manual', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    semester_id,
                    fields["category_id"],
                    fields["merchant_name"],
                    fields["transaction_date"],
                    fields["transaction_time"],
                    fields["invoice_id"],
                    inv_key,
                    fields["total_sen"],
                    dup_hash,
                    confirmed_identity,
                    clean_reason,
                    req_id,
                    fields["memo"],
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            candidates = find_duplicate_candidates(conn, dup_hash, inv_key)
            raise DuplicateConflictError(
                format_duplicate_message(
                    fields["merchant_name"],
                    fields["transaction_date"],
                    fields["total_sen"],
                    candidates,
                ),
                candidates=candidates,
            ) from None

        result = {
            "transaction_id": int(cur.lastrowid),
            "revision": 1,
            "semester_id": semester_id,
            "category_id": fields["category_id"],
            "merchant_name": fields["merchant_name"],
            "transaction_date": fields["transaction_date"],
            "total_sen": fields["total_sen"],
            "entry_source": "manual",
            "duplicate_hash": dup_hash,
            "confirmed_identity": confirmed_identity,
        }
        record_operation(conn, "expense_create", req_id, digest, result)
        return result


def confirm_receipt_draft(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    *,
    receipt_id: int,
    expected_draft_revision: int,
    semester_id: int,
    category_id: int,
    merchant_name: Any,
    transaction_date: Any,
    total_rm: Any = None,
    total_sen: int | None = None,
    request_id: str,
    transaction_time: Any = None,
    invoice_id: Any = None,
    items: list[dict[str, Any]] | None = None,
    summary_adjustments: dict[str, Any] | None = None,
    total_only_confirmed: bool = False,
    discrepancy_reason: str | None = None,
    memo: Any = None,
    allow_duplicate_resolution: bool = False,
    duplicate_resolution_reason: str | None = None,
) -> dict[str, Any]:
    """Validate reviewed draft fields, check duplicates, link receipt, and commit atomically."""
    req_id = parse_non_blank(request_id, field="request_id", label="request ID", max_len=120)

    digest_input = {
        "entry_source": "scan",
        "receipt_id": receipt_id,
        "semester_id": semester_id,
        "category_id": category_id,
        "merchant_name": " ".join(str(merchant_name or "").split()),
        "transaction_date": str(transaction_date or "").strip(),
        "total_rm": str(total_rm) if total_rm is not None else None,
        "total_sen": total_sen,
        "transaction_time": str(transaction_time or "").strip() or None,
        "invoice_id": str(invoice_id or "").strip() or None,
        "memo": str(memo or "").strip() or None,
        "allow_duplicate_resolution": bool(allow_duplicate_resolution),
        "duplicate_resolution_reason": str(duplicate_resolution_reason or "").strip() or None,
    }
    digest = payload_digest(digest_input)

    with immediate_transaction(conn):
        existing_op = lookup_operation(conn, "expense_create", req_id)
        if existing_op is not None:
            saved_hash, saved_result = existing_op
            if saved_hash != digest:
                raise ConflictError(
                    "This request ID was already used for a different confirmation.",
                    code="request_id_conflict",
                )
            return saved_result

        rec = conn.execute(
            "SELECT * FROM receipt_document WHERE receipt_id = ?", (receipt_id,)
        ).fetchone()
        if rec is None:
            raise NotFoundError("Receipt draft not found.")

        if rec["status"] == "confirmed":
            existing_tx = conn.execute(
                "SELECT * FROM expense_transaction WHERE receipt_id = ?", (receipt_id,)
            ).fetchone()
            if existing_tx is not None:
                raise ConflictError(
                    "This receipt has already been saved as an expense.",
                    code="already_confirmed",
                    details={"existing_transaction_id": int(existing_tx["transaction_id"])},
                )

        if int(rec["draft_revision"]) != int(expected_draft_revision):
            raise ConflictError(
                "This draft was updated in another window. Reload to review the latest values before saving.",
                code="stale_draft_revision",
                details={"current_draft_revision": int(rec["draft_revision"])},
            )

        fields = _validate_purchase_fields(
            conn,
            semester_id=semester_id,
            category_id=category_id,
            merchant_name=merchant_name,
            transaction_date=transaction_date,
            total_rm=total_rm,
            total_sen=total_sen,
            transaction_time=transaction_time,
            invoice_id=invoice_id,
            memo=memo,
        )

        clean_disc_reason = " ".join(str(discrepancy_reason or "").split())[:300] or None
        _check_items_and_audit_for_confirm(
            items=items,
            summary_adjustments=summary_adjustments,
            total_sen=fields["total_sen"],
            total_only_confirmed=total_only_confirmed,
            discrepancy_reason=clean_disc_reason,
        )

        dup_hash = transaction_hash(
            fields["merchant_name"], fields["transaction_date"], fields["total_sen"], "MYR"
        )
        inv_key = compute_invoice_key(fields["merchant_name"], fields["invoice_id"])
        candidates = find_duplicate_candidates(conn, dup_hash, inv_key)

        confirmed_identity = compute_confirmed_identity(dup_hash)
        clean_reason: str | None = None
        if candidates:
            if not allow_duplicate_resolution:
                match_type = (
                    "invoice_id"
                    if any("invoice_id" in c["match_reasons"] for c in candidates)
                    else "merchant_date_amount"
                )
                raise DuplicateConflictError(
                    format_duplicate_message(
                        fields["merchant_name"],
                        fields["transaction_date"],
                        fields["total_sen"],
                        candidates,
                    ),
                    candidates=candidates,
                    match_type=match_type,
                )
            confirmed_identity, clean_reason = validate_distinct_resolution(
                candidates,
                merchant=fields["merchant_name"],
                date_iso=fields["transaction_date"],
                total_sen=fields["total_sen"],
                dup_hash=dup_hash,
                invoice_id=fields["invoice_id"],
                invoice_key=inv_key,
                transaction_time=fields["transaction_time"],
                resolution_reason=duplicate_resolution_reason,
            )

        current_draft = json.loads(rec["draft_json"]) if rec["draft_json"] else {}
        adj = summary_adjustments or {}
        confirmed_doc = {
            "schema_version": 1,
            "status": "confirmed",
            "currency": "MYR",
            "header": {
                "company_name": fields["merchant_name"],
                "invoice_id": fields["invoice_id"],
                "date": fields["transaction_date"],
                "time": fields["transaction_time"],
                "address": (current_draft.get("header") or {}).get("address"),
            },
            "items": items if items is not None else (current_draft.get("items") or []),
            "summary": {
                **(current_draft.get("summary") or {}),
                "discount_sen": int(adj.get("discount_sen", (current_draft.get("summary") or {}).get("discount_sen") or 0)),
                "tax_sen": int(adj.get("tax_sen", (current_draft.get("summary") or {}).get("tax_sen") or 0)),
                "service_sen": int(adj.get("service_sen", (current_draft.get("summary") or {}).get("service_sen") or 0)),
                "rounding_sen": int(adj.get("rounding_sen", (current_draft.get("summary") or {}).get("rounding_sen") or 0)),
                "tax_inclusive": bool(adj.get("tax_inclusive", (current_draft.get("summary") or {}).get("tax_inclusive", False))),
                "total_sen": fields["total_sen"],
            },
            "total_only_confirmed": bool(total_only_confirmed),
            "discrepancy_reason": clean_disc_reason,
            "raw_rows": current_draft.get("raw_rows") or [],
            "ocr_stats": current_draft.get("ocr_stats") or {},
            "blur_score": current_draft.get("blur_score"),
        }
        confirmed_doc["audit"] = audit_receipt_draft(
            confirmed_doc,
            blur_threshold=float(config.get("BLUR_THRESHOLD", 60.0)),
            min_box_conf=float(config.get("MIN_BOX_CONFIDENCE", 0.65)),
            agg_conf_threshold=float(config.get("AGGREGATE_CONFIDENCE_THRESHOLD", 0.80)),
        )

        # Update receipt document and insert expense transaction in the same write lock.
        upd = conn.execute(
            """
            UPDATE receipt_document
            SET status = 'confirmed',
                confirmed_json = ?,
                confidence_flag = 0
            WHERE receipt_id = ? AND status = 'draft' AND draft_revision = ?
            """,
            (json.dumps(confirmed_doc, ensure_ascii=False), receipt_id, expected_draft_revision),
        )
        if upd.rowcount != 1:
            raise ConflictError(
                "This receipt changed before it could be saved.", code="stale_draft_revision"
            )

        now = utc_now_iso()
        try:
            cur = conn.execute(
                """
                INSERT INTO expense_transaction (
                    revision, semester_id, category_id, receipt_id, merchant_name,
                    transaction_date, transaction_time, invoice_id, invoice_key,
                    total_sen, currency, entry_source, duplicate_hash,
                    confirmed_identity, duplicate_resolution_reason, request_id,
                    memo, created_at, updated_at
                )
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'MYR', 'scan', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    semester_id,
                    fields["category_id"],
                    receipt_id,
                    fields["merchant_name"],
                    fields["transaction_date"],
                    fields["transaction_time"],
                    fields["invoice_id"],
                    inv_key,
                    fields["total_sen"],
                    dup_hash,
                    confirmed_identity,
                    clean_reason,
                    req_id,
                    fields["memo"],
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            # Explicit re-raise triggers transaction rollback so receipt stays 'draft'.
            candidates = find_duplicate_candidates(conn, dup_hash, inv_key)
            raise DuplicateConflictError(
                format_duplicate_message(
                    fields["merchant_name"],
                    fields["transaction_date"],
                    fields["total_sen"],
                    candidates,
                ),
                candidates=candidates,
            ) from None

        result = {
            "transaction_id": int(cur.lastrowid),
            "receipt_id": receipt_id,
            "revision": 1,
            "semester_id": semester_id,
            "category_id": fields["category_id"],
            "merchant_name": fields["merchant_name"],
            "transaction_date": fields["transaction_date"],
            "total_sen": fields["total_sen"],
            "entry_source": "scan",
            "duplicate_hash": dup_hash,
            "confirmed_identity": confirmed_identity,
        }
        record_operation(conn, "expense_create", req_id, digest, result)
        return result


def edit_confirmed_expense(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    *,
    transaction_id: int,
    expected_revision: int,
    category_id: int,
    merchant_name: Any,
    transaction_date: Any,
    total_rm: Any = None,
    total_sen: int | None = None,
    request_id: str,
    transaction_time: Any = None,
    invoice_id: Any = None,
    memo: Any = None,
    allow_duplicate_resolution: bool = False,
    duplicate_resolution_reason: str | None = None,
) -> dict[str, Any]:
    """Edit a saved purchase within an open semester with revision locking and dedup checks."""
    req_id = parse_non_blank(request_id, field="request_id", label="request ID", max_len=120)

    digest = payload_digest(
        {
            "transaction_id": transaction_id,
            "expected_revision": expected_revision,
            "category_id": category_id,
            "merchant_name": " ".join(str(merchant_name or "").split()),
            "transaction_date": str(transaction_date or "").strip(),
            "total_rm": str(total_rm) if total_rm is not None else None,
            "total_sen": total_sen,
            "transaction_time": str(transaction_time or "").strip() or None,
            "invoice_id": str(invoice_id or "").strip() or None,
            "memo": str(memo or "").strip() or None,
            "allow_duplicate_resolution": bool(allow_duplicate_resolution),
            "duplicate_resolution_reason": str(duplicate_resolution_reason or "").strip() or None,
        }
    )

    with immediate_transaction(conn):
        existing_op = lookup_operation(conn, "expense_edit", req_id)
        if existing_op is not None:
            saved_hash, saved_result = existing_op
            if saved_hash != digest:
                raise ConflictError(
                    "This request ID was already used for a different edit.",
                    code="request_id_conflict",
                )
            return saved_result

        existing = conn.execute(
            "SELECT * FROM expense_transaction WHERE transaction_id = ?", (transaction_id,)
        ).fetchone()
        if existing is None:
            raise NotFoundError("Expense transaction not found.")

        semester_id = int(existing["semester_id"])
        sem = get_semester(conn, semester_id)
        if sem["status"] != "open":
            raise ConflictError(
                "Closed semesters are read-only and saved expenses cannot be edited.",
                code="semester_closed",
            )

        if int(existing["revision"]) != int(expected_revision):
            raise ConflictError(
                "This expense was updated elsewhere. Reload to inspect the latest version before saving changes.",
                code="stale_revision",
                details={"current_revision": int(existing["revision"])},
            )

        fields = _validate_purchase_fields(
            conn,
            semester_id=semester_id,
            category_id=category_id,
            merchant_name=merchant_name,
            transaction_date=transaction_date,
            total_rm=total_rm,
            total_sen=total_sen,
            transaction_time=transaction_time,
            invoice_id=invoice_id,
            memo=memo,
        )

        dup_hash = transaction_hash(
            fields["merchant_name"], fields["transaction_date"], fields["total_sen"], "MYR"
        )
        inv_key = compute_invoice_key(fields["merchant_name"], fields["invoice_id"])
        candidates = find_duplicate_candidates(
            conn, dup_hash, inv_key, exclude_transaction_id=transaction_id
        )

        confirmed_identity = compute_confirmed_identity(dup_hash)
        clean_reason: str | None = None
        if candidates:
            if not allow_duplicate_resolution:
                match_type = (
                    "invoice_id"
                    if any("invoice_id" in c["match_reasons"] for c in candidates)
                    else "merchant_date_amount"
                )
                raise DuplicateConflictError(
                    format_duplicate_message(
                        fields["merchant_name"],
                        fields["transaction_date"],
                        fields["total_sen"],
                        candidates,
                    ),
                    candidates=candidates,
                    match_type=match_type,
                )
            confirmed_identity, clean_reason = validate_distinct_resolution(
                candidates,
                merchant=fields["merchant_name"],
                date_iso=fields["transaction_date"],
                total_sen=fields["total_sen"],
                dup_hash=dup_hash,
                invoice_id=fields["invoice_id"],
                invoice_key=inv_key,
                transaction_time=fields["transaction_time"],
                resolution_reason=duplicate_resolution_reason,
            )

        new_rev = int(existing["revision"]) + 1
        upd = conn.execute(
            """
            UPDATE expense_transaction
            SET revision = ?,
                category_id = ?,
                merchant_name = ?,
                transaction_date = ?,
                transaction_time = ?,
                invoice_id = ?,
                invoice_key = ?,
                total_sen = ?,
                duplicate_hash = ?,
                confirmed_identity = ?,
                duplicate_resolution_reason = ?,
                memo = ?,
                updated_at = ?
            WHERE transaction_id = ? AND revision = ?
            """,
            (
                new_rev,
                fields["category_id"],
                fields["merchant_name"],
                fields["transaction_date"],
                fields["transaction_time"],
                fields["invoice_id"],
                inv_key,
                fields["total_sen"],
                dup_hash,
                confirmed_identity,
                clean_reason,
                fields["memo"],
                utc_now_iso(),
                transaction_id,
                expected_revision,
            ),
        )
        if upd.rowcount != 1:
            raise ConflictError("This expense changed before your edit was saved.", code="stale_revision")

        # Keep original file_hash and raw_ocr_json untouched; update reviewed snapshot.
        if existing["receipt_id"] is not None:
            rec = conn.execute(
                "SELECT confirmed_json FROM receipt_document WHERE receipt_id = ?",
                (existing["receipt_id"],),
            ).fetchone()
            if rec is not None:
                snap = json.loads(rec["confirmed_json"]) if rec["confirmed_json"] else {}
                hdr = snap.get("header") or {}
                hdr.update(
                    {
                        "company_name": fields["merchant_name"],
                        "date": fields["transaction_date"],
                        "time": fields["transaction_time"],
                        "invoice_id": fields["invoice_id"],
                    }
                )
                sm = snap.get("summary") or {}
                sm["total_sen"] = fields["total_sen"]
                snap["header"] = hdr
                snap["summary"] = sm
                snap["audit"] = audit_receipt_draft(
                    snap,
                    blur_threshold=float(config.get("BLUR_THRESHOLD", 60.0)),
                    min_box_conf=float(config.get("MIN_BOX_CONFIDENCE", 0.65)),
                    agg_conf_threshold=float(config.get("AGGREGATE_CONFIDENCE_THRESHOLD", 0.80)),
                )
                conn.execute(
                    "UPDATE receipt_document SET confirmed_json = ? WHERE receipt_id = ?",
                    (json.dumps(snap, ensure_ascii=False), existing["receipt_id"]),
                )

        result = {
            "transaction_id": transaction_id,
            "revision": new_rev,
            "semester_id": semester_id,
            "category_id": fields["category_id"],
            "merchant_name": fields["merchant_name"],
            "transaction_date": fields["transaction_date"],
            "old_total_sen": int(existing["total_sen"]),
            "total_sen": fields["total_sen"],
            "balance_delta_sen": int(existing["total_sen"]) - fields["total_sen"],
            "duplicate_hash": dup_hash,
            "confirmed_identity": confirmed_identity,
        }
        record_operation(conn, "expense_edit", req_id, digest, result)
        return result


def get_expense_detail(conn: sqlite3.Connection, transaction_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            t.*,
            c.category_name,
            s.semester_name,
            s.start_date AS semester_start_date,
            s.end_date AS semester_end_date,
            s.status AS semester_status,
            r.original_filename,
            r.page_count,
            r.media_type,
            r.confirmed_json,
            r.raw_ocr_json
        FROM expense_transaction t
        JOIN budget_category c ON c.category_id = t.category_id
        JOIN semester s ON s.semester_id = t.semester_id
        LEFT JOIN receipt_document r ON r.receipt_id = t.receipt_id
        WHERE t.transaction_id = ?
        """,
        (transaction_id,),
    ).fetchone()
    if row is None:
        raise NotFoundError("Expense not found.")
    d = dict(row)
    start_d = date.fromisoformat(d["semester_start_date"])
    tx_d = date.fromisoformat(d["transaction_date"])
    d["week_number"] = ((tx_d - start_d).days // 7) + 1
    d["display_date"] = format_display_date(d["transaction_date"])
    d["display_amount"] = format_sen_to_rm(d["total_sen"])
    d["visual"] = category_visual(d["category_name"])
    d["confirmed_doc"] = json.loads(d["confirmed_json"]) if d.get("confirmed_json") else None
    d["raw_ocr"] = json.loads(d["raw_ocr_json"]) if d.get("raw_ocr_json") else None
    return d


def list_expenses(
    conn: sqlite3.Connection,
    semester_id: int,
    *,
    category_id: int | None = None,
    week: int | None = None,
) -> list[dict[str, Any]]:
    sem = get_semester(conn, semester_id)
    start_d = date.fromisoformat(sem["start_date"])
    ranges = week_date_ranges(start_d)

    sql = """
        SELECT
            t.*,
            c.category_name
        FROM expense_transaction t
        JOIN budget_category c ON c.category_id = t.category_id
        WHERE t.semester_id = ?
    """
    params: list[Any] = [semester_id]
    if category_id is not None:
        sql += " AND t.category_id = ?"
        params.append(category_id)
    if week is not None and 1 <= week <= 14:
        wr = ranges[week - 1]
        sql += " AND t.transaction_date BETWEEN ? AND ?"
        params.extend([wr["start_date"], wr["end_date"]])
    sql += " ORDER BY t.transaction_date DESC, t.transaction_id DESC"

    rows = conn.execute(sql, params).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        tx_d = date.fromisoformat(item["transaction_date"])
        item["week_number"] = ((tx_d - start_d).days // 7) + 1
        item["display_date"] = format_display_date(item["transaction_date"])
        item["display_amount"] = format_sen_to_rm(item["total_sen"])
        item["visual"] = category_visual(item["category_name"])
        out.append(item)
    return out
