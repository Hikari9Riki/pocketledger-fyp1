"""Semester dashboard and 14-week budget calculations using independent SQL aggregates."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any

from services.money_dates import (
    SEMESTER_WEEKS,
    format_display_date,
    format_sen_to_rm,
    format_shortfall_label,
    parse_iso_date,
    today_malaysia,
    week_date_ranges,
    weekly_plan,
)
from services.semesters import get_categories, get_semester
from services.visuals import build_spending_donut, category_visual


def get_semester_dashboard(
    conn: sqlite3.Connection,
    semester_id: int,
    *,
    as_of_date: date | str | None = None,
    selected_week: int | None = None,
) -> dict[str, Any]:
    """Compute available funds, aid totals, category breakdown, and 14-week series cleanly."""
    sem = get_semester(conn, semester_id)
    start_d = parse_iso_date(sem["start_date"], field="start_date")
    end_d = parse_iso_date(sem["end_date"], field="end_date")

    if as_of_date is None:
        today = today_malaysia()
        if today < start_d:
            ref_d = end_d if sem["status"] == "closed" else start_d
            period_state = "upcoming"
        elif today > end_d:
            ref_d = end_d
            period_state = "ended"
        else:
            ref_d = today
            period_state = "active"
    else:
        ref_d = as_of_date if isinstance(as_of_date, date) else parse_iso_date(as_of_date)
        if ref_d < start_d:
            period_state = "upcoming"
        elif ref_d > end_d:
            period_state = "ended"
        else:
            period_state = "active"

    ref_iso = ref_d.isoformat()

    # Independent aggregates prevent row multiplication across one-to-many tables.
    received_aid_sen = int(
        conn.execute(
            """
            SELECT COALESCE(SUM(amount_sen), 0) AS total
            FROM funding_aid
            WHERE semester_id = ? AND status = 'received' AND received_date <= ?
            """,
            (semester_id, ref_iso),
        ).fetchone()["total"]
    )
    pending_aid_sen = int(
        conn.execute(
            """
            SELECT COALESCE(SUM(amount_sen), 0) AS total
            FROM funding_aid
            WHERE semester_id = ? AND status = 'pending'
            """,
            (semester_id,),
        ).fetchone()["total"]
    )
    actual_expenses_sen = int(
        conn.execute(
            """
            SELECT COALESCE(SUM(total_sen), 0) AS total
            FROM expense_transaction
            WHERE semester_id = ? AND transaction_date <= ?
            """,
            (semester_id, ref_iso),
        ).fetchone()["total"]
    )
    all_term_expenses_sen = int(
        conn.execute(
            """
            SELECT COALESCE(SUM(total_sen), 0) AS total
            FROM expense_transaction
            WHERE semester_id = ?
            """,
            (semester_id,),
        ).fetchone()["total"]
    )

    rollover_sen = int(sem["rollover_sen"])
    available_funds_sen = rollover_sen + received_aid_sen - actual_expenses_sen

    categories_raw = get_categories(conn, semester_id)
    cat_spend_rows = conn.execute(
        """
        SELECT category_id, COALESCE(SUM(total_sen), 0) AS spent_sen
        FROM expense_transaction
        WHERE semester_id = ? AND transaction_date <= ?
        GROUP BY category_id
        """,
        (semester_id, ref_iso),
    ).fetchall()
    cat_spend_map = {int(r["category_id"]): int(r["spent_sen"]) for r in cat_spend_rows}

    tx_date_rows = conn.execute(
        """
        SELECT transaction_date, total_sen
        FROM expense_transaction
        WHERE semester_id = ?
        """,
        (semester_id,),
    ).fetchall()
    week_actual_map = {w: 0 for w in range(1, SEMESTER_WEEKS + 1)}
    for row in tx_date_rows:
        tx_d = date.fromisoformat(row["transaction_date"])
        days = (tx_d - start_d).days
        if 0 <= days <= 97:
            w_num = (days // 7) + 1
            week_actual_map[w_num] += int(row["total_sen"])

    total_planned_sen = sum(int(c["planned_sen"]) for c in categories_raw)
    budget_remaining_sen = total_planned_sen - actual_expenses_sen

    # Distribute total plan across 14 weeks using exact integer division.
    combined_weekly_plan = [0] * SEMESTER_WEEKS
    categories: list[dict[str, Any]] = []
    for idx, cat in enumerate(categories_raw):
        cid = int(cat["category_id"])
        planned_sen = int(cat["planned_sen"])
        spent_sen = cat_spend_map.get(cid, 0)
        remaining_sen = planned_sen - spent_sen
        dist = weekly_plan(planned_sen, SEMESTER_WEEKS)
        for i in range(SEMESTER_WEEKS):
            combined_weekly_plan[i] += dist[i]
        pct = min(100, round((spent_sen / planned_sen) * 100)) if planned_sen > 0 else (100 if spent_sen > 0 else 0)
        categories.append(
            {
                "category_id": cid,
                "category_name": cat["category_name"],
                "planned_sen": planned_sen,
                "spent_sen": spent_sen,
                "remaining_sen": remaining_sen,
                "is_over_plan": remaining_sen < 0,
                "display_planned": format_sen_to_rm(planned_sen),
                "display_spent": format_sen_to_rm(spent_sen),
                "display_remaining": format_sen_to_rm(remaining_sen),
                "status_label": format_shortfall_label(remaining_sen, "plan"),
                "weekly_plan_sen": dist,
                "weekly_average_sen": dist[0] if dist else 0,
                "pct": pct,
                "visual": category_visual(cat["category_name"], idx),
            }
        )

    week_ranges = week_date_ranges(start_d)
    weeks: list[dict[str, Any]] = []
    max_week_bar = max([100] + combined_weekly_plan + list(week_actual_map.values()))
    for wr in week_ranges:
        w = wr["week"]
        planned_w = combined_weekly_plan[w - 1]
        actual_w = week_actual_map[w]
        rem_w = planned_w - actual_w
        weeks.append(
            {
                **wr,
                "planned_sen": planned_w,
                "actual_sen": actual_w,
                "remaining_sen": rem_w,
                "is_over_plan": rem_w < 0,
                "planned_pct": round((planned_w / max_week_bar) * 100, 1),
                "actual_pct": round((actual_w / max_week_bar) * 100, 1),
                "status_label": format_shortfall_label(rem_w, "plan"),
            }
        )

    if selected_week and 1 <= selected_week <= SEMESTER_WEEKS:
        current_week = selected_week
    elif period_state == "active":
        current_week = ((ref_d - start_d).days // 7) + 1
    elif period_state == "ended":
        current_week = SEMESTER_WEEKS
    else:
        current_week = 1

    recent_rows = conn.execute(
        """
        SELECT
            t.transaction_id,
            t.merchant_name,
            t.transaction_date,
            t.transaction_time,
            t.total_sen,
            t.entry_source,
            t.receipt_id,
            t.category_id,
            c.category_name
        FROM expense_transaction t
        JOIN budget_category c ON c.category_id = t.category_id
        WHERE t.semester_id = ?
        ORDER BY t.transaction_date DESC, t.transaction_id DESC
        LIMIT 8
        """,
        (semester_id,),
    ).fetchall()
    recent_expenses = [
        {
            **dict(r),
            "display_date": format_display_date(r["transaction_date"]),
            "display_amount": format_sen_to_rm(r["total_sen"]),
            "visual": category_visual(r["category_name"]),
        }
        for r in recent_rows
    ]

    draft_rows = conn.execute(
        """
        SELECT receipt_id, original_filename, uploaded_at, draft_json
        FROM receipt_document
        WHERE status = 'draft'
        ORDER BY receipt_id DESC
        """
    ).fetchall()
    drafts: list[dict[str, Any]] = []
    for dr in draft_rows:
        parsed_draft = json.loads(dr["draft_json"]) if dr["draft_json"] else {}
        hdr = parsed_draft.get("header") or {}
        sm = parsed_draft.get("summary") or {}
        drafts.append(
            {
                "receipt_id": int(dr["receipt_id"]),
                "original_filename": dr["original_filename"],
                "uploaded_at": dr["uploaded_at"],
                "merchant_name": hdr.get("company_name") or "Unreviewed receipt",
                "total_sen": sm.get("total_sen"),
                "display_total": format_sen_to_rm(sm["total_sen"]) if sm.get("total_sen") is not None else "Total needed",
            }
        )

    plan_exceeds_received = total_planned_sen > (rollover_sen + received_aid_sen)
    return {
        "semester": sem,
        "period_state": period_state,
        "as_of_date": ref_iso,
        "display_as_of_date": format_display_date(ref_iso),
        "current_week": current_week,
        "current_week_info": weeks[current_week - 1],
        "rollover_sen": rollover_sen,
        "received_aid_sen": received_aid_sen,
        "pending_aid_sen": pending_aid_sen,
        "actual_expenses_sen": actual_expenses_sen,
        "all_term_expenses_sen": all_term_expenses_sen,
        "available_funds_sen": available_funds_sen,
        "is_cash_shortfall": available_funds_sen < 0,
        "cash_status_label": format_shortfall_label(available_funds_sen, "cash"),
        "planned_total_sen": total_planned_sen,
        "budget_remaining_sen": budget_remaining_sen,
        "is_over_budget": budget_remaining_sen < 0,
        "budget_status_label": format_shortfall_label(budget_remaining_sen, "plan"),
        "plan_exceeds_received": plan_exceeds_received,
        "categories": categories,
        "donut": build_spending_donut(categories, actual_expenses_sen),
        "weeks": weeks,
        "recent_expenses": recent_expenses,
        "drafts": drafts,
    }
