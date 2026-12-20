"""Three-tier duplicate detection and distinct-purchase resolution."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import unicodedata
from typing import Any

from services.errors import DuplicateConflictError
from services.money_dates import (
    format_display_date,
    format_sen_to_rm,
    normalize_time_for_compare,
    parse_optional_time,
)


def compute_file_hash(raw_bytes: bytes) -> str:
    """SHA-256 of the exact original uploaded document bytes."""
    return hashlib.sha256(raw_bytes).hexdigest()


def normalize_text(value: str) -> str:
    """Unicode NFKC, case-folded, whitespace-collapsed normalization."""
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def transaction_hash(
    merchant: str, date_iso: str, amount_sen: int, currency: str = "MYR"
) -> str:
    """Canonical transaction fingerprint matching the FYP1 technical specification."""
    normalized = normalize_text(merchant)
    payload = ["v1", normalized, date_iso, int(amount_sen), currency]
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def compute_invoice_key(merchant: str, invoice_id: str | None) -> str | None:
    """Merchant-scoped normalized invoice key, or None if invoice_id is absent."""
    inv = normalize_text(invoice_id or "")
    if not inv:
        return None
    norm_merchant = normalize_text(merchant)
    payload = ["inv-v1", norm_merchant, inv]
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def compute_confirmed_identity(
    dup_hash: str,
    *,
    distinct_invoice_id: str | None = None,
    distinct_time: str | None = None,
) -> str:
    """Return confirmed_identity: plain dup_hash for normal saves, or salted with verified distinction."""
    norm_inv = normalize_text(distinct_invoice_id or "")
    norm_time = normalize_time_for_compare(distinct_time)
    if not norm_inv and not norm_time:
        return dup_hash
    payload = ["resolved-v1", dup_hash, norm_inv, norm_time or ""]
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def find_duplicate_candidates(
    conn: sqlite3.Connection,
    duplicate_hash: str,
    invoice_key: str | None,
    *,
    exclude_transaction_id: int | None = None,
) -> list[dict[str, Any]]:
    """Query matching transactions by canonical transaction hash or merchant-scoped invoice key."""
    params: list[Any] = [duplicate_hash]
    where = "(t.duplicate_hash = ?"
    if invoice_key:
        where += " OR t.invoice_key = ?"
        params.append(invoice_key)
    where += ")"
    if exclude_transaction_id is not None:
        where += " AND t.transaction_id != ?"
        params.append(exclude_transaction_id)

    rows = conn.execute(
        f"""
        SELECT
            t.transaction_id,
            t.semester_id,
            t.category_id,
            c.category_name,
            t.merchant_name,
            t.transaction_date,
            t.transaction_time,
            t.invoice_id,
            t.invoice_key,
            t.total_sen,
            t.entry_source,
            t.duplicate_hash,
            t.confirmed_identity,
            t.receipt_id,
            t.memo
        FROM expense_transaction t
        JOIN budget_category c ON c.category_id = t.category_id
        WHERE {where}
        ORDER BY t.transaction_id DESC
        """,
        params,
    ).fetchall()

    candidates: list[dict[str, Any]] = []
    for row in rows:
        match_reasons: list[str] = []
        if invoice_key and row["invoice_key"] == invoice_key:
            match_reasons.append("invoice_id")
        if row["duplicate_hash"] == duplicate_hash:
            match_reasons.append("merchant_date_amount")
        candidates.append(
            {
                "transaction_id": row["transaction_id"],
                "semester_id": row["semester_id"],
                "category_id": row["category_id"],
                "category_name": row["category_name"],
                "merchant_name": row["merchant_name"],
                "transaction_date": row["transaction_date"],
                "display_date": format_display_date(row["transaction_date"]),
                "transaction_time": row["transaction_time"],
                "invoice_id": row["invoice_id"],
                "invoice_key": row["invoice_key"],
                "total_sen": row["total_sen"],
                "display_amount": format_sen_to_rm(row["total_sen"]),
                "entry_source": row["entry_source"],
                "receipt_id": row["receipt_id"],
                "match_reasons": match_reasons,
            }
        )
    return candidates


def format_duplicate_message(
    merchant: str, date_iso: str, total_sen: int, candidates: list[dict[str, Any]]
) -> str:
    if any("invoice_id" in c["match_reasons"] for c in candidates):
        return (
            f"A purchase from {merchant} with the same invoice reference is already saved."
        )
    return (
        f"A {format_sen_to_rm(total_sen)} purchase at {merchant} is already recorded for "
        f"{format_display_date(date_iso)}."
    )


def validate_distinct_resolution(
    candidates: list[dict[str, Any]],
    *,
    merchant: str,
    date_iso: str,
    total_sen: int,
    dup_hash: str,
    invoice_id: str | None,
    invoice_key: str | None,
    transaction_time: str | None,
    resolution_reason: str | None,
) -> tuple[str, str]:
    """Validate deliberate distinct-purchase override and return (confirmed_identity, clean_reason)."""
    reason = " ".join((resolution_reason or "").split())
    if not reason:
        raise DuplicateConflictError(
            "Provide a reason to save this as a separate purchase.",
            candidates=candidates,
            field_errors={
                "duplicate_resolution_reason": "Explain why this is a separate purchase."
            },
        )

    # Identical non-null invoice reference under the same merchant cannot be overridden.
    if invoice_key and any(c["invoice_key"] == invoice_key for c in candidates):
        raise DuplicateConflictError(
            f"Invoice reference '{invoice_id}' is already recorded for {merchant}. Open the saved expense instead.",
            candidates=candidates,
            match_type="invoice_id",
            field_errors={
                "invoice_id": "Enter a distinct printed invoice reference to verify a separate purchase."
            },
        )

    norm_inv = normalize_text(invoice_id or "")
    norm_time = None
    if transaction_time and str(transaction_time).strip():
        norm_time = normalize_time_for_compare(
            parse_optional_time(transaction_time, field="transaction_time")
        )

    existing_invs = {normalize_text(c["invoice_id"] or "") for c in candidates if c["invoice_id"]}
    existing_times = {
        normalize_time_for_compare(c["transaction_time"])
        for c in candidates
        if c["transaction_time"]
    }

    has_distinct_inv = bool(norm_inv) and norm_inv not in existing_invs
    has_distinct_time = bool(norm_time) and norm_time not in existing_times

    if not (has_distinct_inv or has_distinct_time):
        raise DuplicateConflictError(
            format_duplicate_message(merchant, date_iso, total_sen, candidates)
            + " To save a separate purchase, enter a distinct reference number or purchase time.",
            candidates=candidates,
            field_errors={
                "transaction_time": "Provide a distinct purchase time (HH:MM) or distinct reference number."
            },
        )

    identity = compute_confirmed_identity(
        dup_hash,
        distinct_invoice_id=invoice_id if has_distinct_inv else None,
        distinct_time=norm_time if has_distinct_time else None,
    )
    return identity, reason
