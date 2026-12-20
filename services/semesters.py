"""Semester setup, category allocation, and one-time positive rollover."""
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
    compute_semester_end_date,
    format_display_date,
    parse_iso_date,
    parse_non_blank,
    parse_rm_to_sen,
    utc_now_iso,
)

DEFAULT_CATEGORIES: list[tuple[str, int]] = [
    ("Food", 70000),
    ("Transportation", 20000),
    ("Academic Materials", 20000),
    ("Mobile & Data", 10000),
    ("Personal & Other", 20000),
]


def list_semesters(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM semester ORDER BY start_date DESC, semester_id DESC"
    ).fetchall()
    return [_row_to_semester(r) for r in rows]


def get_semester(conn: sqlite3.Connection, semester_id: int) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM semester WHERE semester_id = ?", (semester_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError("Semester not found.")
    return _row_to_semester(row)


def get_categories(conn: sqlite3.Connection, semester_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT category_id, semester_id, category_name, planned_sen
        FROM budget_category
        WHERE semester_id = ?
        ORDER BY category_id ASC
        """,
        (semester_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def _row_to_semester(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["display_start_date"] = format_display_date(d["start_date"])
    d["display_end_date"] = format_display_date(d["end_date"])
    return d


def _check_no_overlap(
    conn: sqlite3.Connection, start_iso: str, end_iso: str, *, exclude_id: int | None = None
) -> None:
    sql = """
        SELECT semester_id, semester_name, start_date, end_date
        FROM semester
        WHERE start_date <= ? AND end_date >= ?
    """
    params: list[Any] = [end_iso, start_iso]
    if exclude_id is not None:
        sql += " AND semester_id != ?"
        params.append(exclude_id)
    conflict = conn.execute(sql, params).fetchone()
    if conflict is not None:
        raise ConflictError(
            f"Dates overlap with {conflict['semester_name']} "
            f"({format_display_date(conflict['start_date'])} – {format_display_date(conflict['end_date'])}).",
            code="overlapping_semester",
            details={"conflicting_semester_id": conflict["semester_id"]},
        )


def create_semester(
    conn: sqlite3.Connection,
    *,
    semester_name: str,
    start_date_str: str,
    rollover_rm: str | int = "0",
    seed_default_categories: bool = True,
    categories: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a 14-week (98-day) semester and optionally initialize categories."""
    errors: dict[str, str] = {}
    name = ""
    start_d = None
    rollover_sen = 0

    try:
        name = parse_non_blank(semester_name, field="semester_name", label="semester name", max_len=120)
    except ValidationError as exc:
        errors.update(exc.field_errors)

    try:
        start_d = parse_iso_date(start_date_str, field="start_date")
    except ValidationError as exc:
        errors.update(exc.field_errors)

    try:
        rollover_sen = parse_rm_to_sen(rollover_rm, field="rollover_rm", allow_zero=True)
    except ValidationError as exc:
        errors.update(exc.field_errors)

    if errors or start_d is None:
        raise ValidationError("Please fix the highlighted semester details.", field_errors=errors)

    end_d = compute_semester_end_date(start_d)
    start_iso = start_d.isoformat()
    end_iso = end_d.isoformat()

    with immediate_transaction(conn):
        _check_no_overlap(conn, start_iso, end_iso)
        cur = conn.execute(
            """
            INSERT INTO semester (semester_name, start_date, end_date, duration_weeks, rollover_sen, status, created_at)
            VALUES (?, ?, ?, 14, ?, 'open', ?)
            """,
            (name, start_iso, end_iso, rollover_sen, utc_now_iso()),
        )
        semester_id = int(cur.lastrowid)

        cats_to_insert: list[tuple[str, int]] = []
        if categories is not None:
            seen: set[str] = set()
            for item in categories:
                c_name = parse_non_blank(item.get("category_name"), field="categories", label="category name", max_len=80)
                if c_name.casefold() in seen:
                    raise ValidationError(f"Duplicate category name '{c_name}'.", field="categories")
                seen.add(c_name.casefold())
                if "planned_sen" in item and item["planned_sen"] is not None:
                    p_sen = int(item["planned_sen"])
                    if p_sen < 0:
                        raise ValidationError("Category allocation cannot be negative.", field="categories")
                else:
                    p_sen = parse_rm_to_sen(item.get("planned_rm", "0"), field="categories", allow_zero=True)
                cats_to_insert.append((c_name, p_sen))
        elif seed_default_categories:
            cats_to_insert = list(DEFAULT_CATEGORIES)

        for c_name, p_sen in cats_to_insert:
            conn.execute(
                """
                INSERT INTO budget_category (semester_id, category_name, planned_sen)
                VALUES (?, ?, ?)
                """,
                (semester_id, c_name, p_sen),
            )
        row = conn.execute("SELECT * FROM semester WHERE semester_id = ?", (semester_id,)).fetchone()
    return _row_to_semester(row)


def save_categories(
    conn: sqlite3.Connection,
    *,
    semester_id: int,
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Create/update category allocations for an open semester."""
    if not items:
        raise ValidationError("Keep at least one budget category.", field="categories")

    parsed: list[tuple[int | None, str, int]] = []
    seen_names: set[str] = set()
    for idx, item in enumerate(items):
        raw_name = item.get("category_name", "")
        if not str(raw_name).strip():
            continue
        name = parse_non_blank(raw_name, field=f"category_name_{idx}", label="category name", max_len=80)
        if name.casefold() in seen_names:
            raise ValidationError(f"Duplicate category name '{name}'.", field=f"category_name_{idx}")
        seen_names.add(name.casefold())

        if "planned_sen" in item and item["planned_sen"] is not None and item["planned_sen"] != "":
            try:
                planned_sen = int(item["planned_sen"])
            except (TypeError, ValueError):
                raise ValidationError("Enter a valid allocation.", field=f"planned_rm_{idx}") from None
            if planned_sen < 0:
                raise ValidationError("Allocation cannot be negative.", field=f"planned_rm_{idx}")
        else:
            planned_sen = parse_rm_to_sen(
                item.get("planned_rm", "0"), field=f"planned_rm_{idx}", allow_zero=True
            )
        cid_raw = item.get("category_id")
        cid = int(cid_raw) if cid_raw not in (None, "") else None
        parsed.append((cid, name, planned_sen))

    if not parsed:
        raise ValidationError("Keep at least one budget category.", field="categories")

    with immediate_transaction(conn):
        sem = get_semester(conn, semester_id)
        if sem["status"] != "open":
            raise ConflictError(
                "Closed semesters are read-only and category allocations cannot be changed.",
                code="semester_closed",
            )
        existing_rows = {
            r["category_id"]: r
            for r in conn.execute(
                "SELECT category_id, category_name FROM budget_category WHERE semester_id = ?",
                (semester_id,),
            ).fetchall()
        }
        kept_ids: set[int] = set()
        for cid, name, planned_sen in parsed:
            if cid is not None and cid in existing_rows:
                conn.execute(
                    """
                    UPDATE budget_category
                    SET category_name = ?, planned_sen = ?
                    WHERE category_id = ? AND semester_id = ?
                    """,
                    (name, planned_sen, cid, semester_id),
                )
                kept_ids.add(cid)
            else:
                cur = conn.execute(
                    """
                    INSERT INTO budget_category (semester_id, category_name, planned_sen)
                    VALUES (?, ?, ?)
                    """,
                    (semester_id, name, planned_sen),
                )
                kept_ids.add(int(cur.lastrowid))

        # Remove dropped categories only if no confirmed expenses reference them.
        for old_id, old_row in existing_rows.items():
            if old_id in kept_ids:
                continue
            used = conn.execute(
                "SELECT 1 FROM expense_transaction WHERE semester_id = ? AND category_id = ? LIMIT 1",
                (semester_id, old_id),
            ).fetchone()
            if used is not None:
                raise ConflictError(
                    f"Cannot remove '{old_row['category_name']}' because confirmed expenses use it.",
                    code="category_in_use",
                )
            conn.execute(
                "DELETE FROM budget_category WHERE category_id = ? AND semester_id = ?",
                (old_id, semester_id),
            )
        return get_categories(conn, semester_id)


def compute_final_balance_sen(conn: sqlite3.Connection, semester_id: int) -> dict[str, int]:
    """Compute final cash balance using separate aggregate queries (no join multiplication)."""
    sem = conn.execute(
        "SELECT rollover_sen FROM semester WHERE semester_id = ?", (semester_id,)
    ).fetchone()
    if sem is None:
        raise NotFoundError("Semester not found.")
    received_sen = int(
        conn.execute(
            """
            SELECT COALESCE(SUM(amount_sen), 0) AS total
            FROM funding_aid
            WHERE semester_id = ? AND status = 'received'
            """,
            (semester_id,),
        ).fetchone()["total"]
    )
    pending_sen = int(
        conn.execute(
            """
            SELECT COALESCE(SUM(amount_sen), 0) AS total
            FROM funding_aid
            WHERE semester_id = ? AND status = 'pending'
            """,
            (semester_id,),
        ).fetchone()["total"]
    )
    spent_sen = int(
        conn.execute(
            """
            SELECT COALESCE(SUM(total_sen), 0) AS total
            FROM expense_transaction
            WHERE semester_id = ?
            """,
            (semester_id,),
        ).fetchone()["total"]
    )
    rollover_in = int(sem["rollover_sen"])
    available_sen = rollover_in + received_sen - spent_sen
    return {
        "rollover_in_sen": rollover_in,
        "received_aid_sen": received_sen,
        "pending_aid_sen": pending_sen,
        "actual_expenses_sen": spent_sen,
        "final_available_sen": available_sen,
        "carry_forward_sen": max(0, available_sen),
        "shortfall_sen": abs(available_sen) if available_sen < 0 else 0,
    }


def close_semester_with_rollover(
    conn: sqlite3.Connection,
    *,
    semester_id: int,
    successor_name: str,
    successor_start_date: str,
    request_id: str,
) -> dict[str, Any]:
    """Close an open semester and create its successor transferring positive funds once."""
    req_id = parse_non_blank(request_id, field="request_id", label="request ID", max_len=120)
    next_name = parse_non_blank(
        successor_name, field="successor_name", label="next semester name", max_len=120
    )
    next_start_d = parse_iso_date(successor_start_date, field="successor_start_date")
    next_end_d = compute_semester_end_date(next_start_d)

    digest = payload_digest(
        {
            "semester_id": semester_id,
            "successor_name": next_name,
            "successor_start_date": next_start_d.isoformat(),
        }
    )

    with immediate_transaction(conn):
        existing_op = lookup_operation(conn, "semester_close", req_id)
        if existing_op is not None:
            saved_hash, saved_result = existing_op
            if saved_hash != digest:
                raise ConflictError(
                    "This request ID was already used for a different semester-close action.",
                    code="request_id_conflict",
                )
            return saved_result

        sem = get_semester(conn, semester_id)
        if sem["status"] == "closed":
            successor = conn.execute(
                "SELECT * FROM semester WHERE previous_semester_id = ?", (semester_id,)
            ).fetchone()
            raise ConflictError(
                "This semester is already closed.",
                code="semester_already_closed",
                details={
                    "successor_semester_id": successor["semester_id"] if successor else None
                },
            )

        if next_start_d.isoformat() <= sem["end_date"]:
            raise ValidationError(
                f"Next semester must start after {format_display_date(sem['end_date'])}.",
                field="successor_start_date",
            )
        _check_no_overlap(conn, next_start_d.isoformat(), next_end_d.isoformat())

        balances = compute_final_balance_sen(conn, semester_id)
        carry_forward_sen = balances["carry_forward_sen"]

        conn.execute(
            "UPDATE semester SET status = 'closed' WHERE semester_id = ? AND status = 'open'",
            (semester_id,),
        )
        cur = conn.execute(
            """
            INSERT INTO semester (
                semester_name, start_date, end_date, duration_weeks,
                rollover_sen, previous_semester_id, status, created_at
            )
            VALUES (?, ?, ?, 14, ?, ?, 'open', ?)
            """,
            (
                next_name,
                next_start_d.isoformat(),
                next_end_d.isoformat(),
                carry_forward_sen,
                semester_id,
                utc_now_iso(),
            ),
        )
        successor_id = int(cur.lastrowid)

        # Carry over category definitions to the successor semester.
        old_cats = get_categories(conn, semester_id)
        for cat in old_cats:
            conn.execute(
                """
                INSERT INTO budget_category (semester_id, category_name, planned_sen)
                VALUES (?, ?, ?)
                """,
                (successor_id, cat["category_name"], cat["planned_sen"]),
            )

        result = {
            "closed_semester_id": semester_id,
            "successor_semester_id": successor_id,
            "successor_semester_name": next_name,
            "successor_start_date": next_start_d.isoformat(),
            "successor_end_date": next_end_d.isoformat(),
            "rollover_sen": carry_forward_sen,
            "shortfall_sen": balances["shortfall_sen"],
            "pending_aid_not_transferred_sen": balances["pending_aid_sen"],
        }
        record_operation(conn, "semester_close", req_id, digest, result)
        return result
