"""Student funding aid tracker supporting pending, received, and partial disbursements."""
from __future__ import annotations

import sqlite3
from typing import Any

from db.connection import (
    immediate_transaction,
    lookup_operation,
    payload_digest,
    record_operation,
)
from services.errors import ConflictError, NotFoundError, ValidationError
from services.money_dates import (
    format_display_date,
    format_sen_to_rm,
    parse_iso_date,
    parse_non_blank,
    parse_rm_to_sen,
    utc_now_iso,
)
from services.semesters import get_semester

ALLOWED_SOURCE_TYPES = (
    "PTPTN",
    "Scholarship",
    "Zakat",
    "Family Allowance",
    "Part-Time Wages",
    "Other",
)


def list_funding_entries(conn: sqlite3.Connection, semester_id: int) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT *
        FROM funding_aid
        WHERE semester_id = ?
        ORDER BY
            CASE status WHEN 'pending' THEN 0 ELSE 1 END,
            COALESCE(received_date, expected_date, '9999-12-31') ASC,
            funding_id DESC
        """,
        (semester_id,),
    ).fetchall()

    pending: list[dict[str, Any]] = []
    received: list[dict[str, Any]] = []
    pending_total_sen = 0
    received_total_sen = 0

    for row in rows:
        item = dict(row)
        item["display_amount"] = format_sen_to_rm(item["amount_sen"])
        item["display_expected_date"] = format_display_date(item["expected_date"])
        item["display_received_date"] = format_display_date(item["received_date"])
        if item["status"] == "pending":
            pending.append(item)
            pending_total_sen += int(item["amount_sen"])
        else:
            received.append(item)
            received_total_sen += int(item["amount_sen"])

    return {
        "pending": pending,
        "received": received,
        "pending_total_sen": pending_total_sen,
        "received_total_sen": received_total_sen,
    }


def create_funding(
    conn: sqlite3.Connection,
    *,
    semester_id: int,
    source_type: str,
    source_name: str,
    amount_rm: Any = None,
    amount_sen: int | None = None,
    status: str = "pending",
    expected_date: str | None = None,
    received_date: str | None = None,
    memo: str | None = None,
    request_id: str,
) -> dict[str, Any]:
    """Create a pending or received funding aid entry idempotently."""
    errors: dict[str, str] = {}
    req_id = parse_non_blank(request_id, field="request_id", label="request ID", max_len=120)

    stype = str(source_type or "").strip()
    if stype not in ALLOWED_SOURCE_TYPES:
        errors["source_type"] = "Select a valid funding source type."

    try:
        sname = parse_non_blank(source_name, field="source_name", label="funding source name", max_len=120)
    except ValidationError as exc:
        sname = ""
        errors.update(exc.field_errors)

    amt_sen: int | None = None
    if amount_sen is not None:
        try:
            amt_sen = int(amount_sen)
            if amt_sen <= 0:
                errors["amount_rm"] = "Amount must be greater than RM0.00."
        except (TypeError, ValueError):
            errors["amount_rm"] = "Enter a valid RM amount."
    else:
        try:
            amt_sen = parse_rm_to_sen(amount_rm, field="amount_rm", allow_zero=False)
        except ValidationError as exc:
            errors.update(exc.field_errors)

    clean_status = str(status or "pending").strip().lower()
    if clean_status not in ("pending", "received"):
        errors["status"] = "Status must be pending or received."

    exp_iso: str | None = None
    if expected_date and str(expected_date).strip():
        try:
            exp_iso = parse_iso_date(expected_date, field="expected_date").isoformat()
        except ValidationError as exc:
            errors.update(exc.field_errors)

    rec_iso: str | None = None
    if clean_status == "received":
        if not received_date or not str(received_date).strip():
            errors["received_date"] = "Enter the date the funds were actually received."
        else:
            try:
                rec_iso = parse_iso_date(received_date, field="received_date").isoformat()
            except ValidationError as exc:
                errors.update(exc.field_errors)
    else:
        rec_iso = None

    clean_memo = " ".join(str(memo or "").split())[:300] or None

    if errors or amt_sen is None:
        raise ValidationError("Please correct the funding entry details.", field_errors=errors)

    digest = payload_digest(
        {
            "semester_id": semester_id,
            "source_type": stype,
            "source_name": sname,
            "amount_sen": amt_sen,
            "status": clean_status,
            "expected_date": exp_iso,
            "received_date": rec_iso,
            "memo": clean_memo,
        }
    )

    with immediate_transaction(conn):
        existing_op = lookup_operation(conn, "funding_create", req_id)
        if existing_op is not None:
            saved_hash, saved_result = existing_op
            if saved_hash != digest:
                raise ConflictError(
                    "This request ID was already used for a different funding entry.",
                    code="request_id_conflict",
                )
            return saved_result

        sem = get_semester(conn, semester_id)
        if sem["status"] != "open":
            raise ConflictError("Closed semesters are read-only.", code="semester_closed")

        cur = conn.execute(
            """
            INSERT INTO funding_aid (
                semester_id, parent_funding_id, source_type, source_name,
                amount_sen, status, expected_date, received_date, request_id, memo, created_at
            )
            VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                semester_id,
                stype,
                sname,
                amt_sen,
                clean_status,
                exp_iso,
                rec_iso,
                req_id,
                clean_memo,
                utc_now_iso(),
            ),
        )
        result = {
            "funding_id": int(cur.lastrowid),
            "semester_id": semester_id,
            "source_type": stype,
            "source_name": sname,
            "amount_sen": amt_sen,
            "status": clean_status,
            "expected_date": exp_iso,
            "received_date": rec_iso,
        }
        record_operation(conn, "funding_create", req_id, digest, result)
        return result


def receive_funding(
    conn: sqlite3.Connection,
    *,
    funding_id: int,
    received_amount_rm: Any = None,
    received_amount_sen: int | None = None,
    received_date: str,
    request_id: str,
    memo: str | None = None,
) -> dict[str, Any]:
    """Record a full or partial payment against a pending funding entry atomically."""
    errors: dict[str, str] = {}
    req_id = parse_non_blank(request_id, field="request_id", label="request ID", max_len=120)

    rec_sen: int | None = None
    if received_amount_sen is not None:
        try:
            rec_sen = int(received_amount_sen)
            if rec_sen <= 0:
                errors["received_amount_rm"] = "Received amount must be greater than RM0.00."
        except (TypeError, ValueError):
            errors["received_amount_rm"] = "Enter a valid RM amount."
    else:
        try:
            rec_sen = parse_rm_to_sen(received_amount_rm, field="received_amount_rm", allow_zero=False)
        except ValidationError as exc:
            errors.update(exc.field_errors)

    rec_iso: str | None = None
    try:
        rec_iso = parse_iso_date(received_date, field="received_date").isoformat()
    except ValidationError as exc:
        errors.update(exc.field_errors)

    if errors or rec_sen is None or rec_iso is None:
        raise ValidationError("Please correct the payment details.", field_errors=errors)

    clean_memo = " ".join(str(memo or "").split())[:300] or None

    digest = payload_digest(
        {
            "funding_id": funding_id,
            "received_amount_sen": rec_sen,
            "received_date": rec_iso,
            "memo": clean_memo,
        }
    )

    with immediate_transaction(conn):
        existing_op = lookup_operation(conn, "funding_receive", req_id)
        if existing_op is not None:
            saved_hash, saved_result = existing_op
            if saved_hash != digest:
                raise ConflictError(
                    "This request ID was already used for a different payment confirmation.",
                    code="request_id_conflict",
                )
            return saved_result

        row = conn.execute(
            "SELECT * FROM funding_aid WHERE funding_id = ?", (funding_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError("Funding entry not found.")

        sem = get_semester(conn, int(row["semester_id"]))
        if sem["status"] != "open":
            raise ConflictError("Closed semesters are read-only.", code="semester_closed")

        if row["status"] != "pending":
            raise ConflictError(
                "This funding entry has already been marked as received.",
                code="already_received",
                details={"outstanding_sen": 0},
            )

        outstanding_sen = int(row["amount_sen"])
        if rec_sen > outstanding_sen:
            raise ConflictError(
                f"Cannot record {format_sen_to_rm(rec_sen)} because only "
                f"{format_sen_to_rm(outstanding_sen)} remains pending.",
                code="exceeds_pending",
                details={"outstanding_sen": outstanding_sen},
            )

        if rec_sen == outstanding_sen:
            cur = conn.execute(
                """
                UPDATE funding_aid
                SET status = 'received',
                    received_date = ?,
                    memo = COALESCE(?, memo)
                WHERE funding_id = ? AND status = 'pending'
                """,
                (rec_iso, clean_memo, funding_id),
            )
            if cur.rowcount != 1:
                raise ConflictError(
                    "This funding entry changed before your payment was saved.",
                    code="stale_funding",
                )
            result = {
                "funding_id": funding_id,
                "received_funding_id": funding_id,
                "semester_id": int(row["semester_id"]),
                "received_amount_sen": rec_sen,
                "remaining_pending_sen": 0,
                "received_date": rec_iso,
                "partial": False,
            }
        else:
            remaining_sen = outstanding_sen - rec_sen
            cur = conn.execute(
                """
                UPDATE funding_aid
                SET amount_sen = ?
                WHERE funding_id = ? AND status = 'pending' AND amount_sen = ?
                """,
                (remaining_sen, funding_id, outstanding_sen),
            )
            if cur.rowcount != 1:
                raise ConflictError(
                    "This funding entry changed before your payment was saved.",
                    code="stale_funding",
                )
            ins = conn.execute(
                """
                INSERT INTO funding_aid (
                    semester_id, parent_funding_id, source_type, source_name,
                    amount_sen, status, expected_date, received_date, request_id, memo, created_at
                )
                VALUES (?, ?, ?, ?, ?, 'received', ?, ?, ?, ?, ?)
                """,
                (
                    row["semester_id"],
                    funding_id,
                    row["source_type"],
                    row["source_name"],
                    rec_sen,
                    row["expected_date"],
                    rec_iso,
                    f"rcv:{req_id}",
                    clean_memo or row["memo"],
                    utc_now_iso(),
                ),
            )
            result = {
                "funding_id": funding_id,
                "received_funding_id": int(ins.lastrowid),
                "semester_id": int(row["semester_id"]),
                "received_amount_sen": rec_sen,
                "remaining_pending_sen": remaining_sen,
                "received_date": rec_iso,
                "partial": True,
            }

        record_operation(conn, "funding_receive", req_id, digest, result)
        return result
