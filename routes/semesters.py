"""Semester setup, category allocation, and rollover closing routes."""
from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from db.connection import get_db
from routes.helpers import get_request_data, json_error, new_request_id, resolve_active_semester, wants_json
from services.budget import get_semester_dashboard
from services.errors import PocketLedgerError
from services.money_dates import format_sen_to_rm, sen_to_input_str
from services.semesters import (
    DEFAULT_CATEGORIES,
    close_semester_with_rollover,
    compute_final_balance_sen,
    create_semester,
    get_categories,
    get_semester,
    save_categories,
)

bp = Blueprint("semesters", __name__)


@bp.route("/semesters", methods=["GET", "POST"])
def manage_semesters():
    conn = get_db()
    if request.method == "POST":
        data = get_request_data()
        try:
            sem = create_semester(
                conn,
                semester_name=data.get("semester_name", ""),
                start_date_str=data.get("start_date", ""),
                rollover_rm=data.get("rollover_rm", "0"),
                seed_default_categories=True,
                categories=data.get("categories") if isinstance(data.get("categories"), list) else None,
            )
        except PocketLedgerError as exc:
            if wants_json():
                return json_error(exc.to_dict(), exc.status_code)
            semesters, active = resolve_active_semester(conn)
            return (
                render_template(
                    "semester.html",
                    semesters=semesters,
                    active_semester=active,
                    dashboard=get_semester_dashboard(conn, active["semester_id"]) if active else None,
                    categories=get_categories(conn, active["semester_id"]) if active else [],
                    close_preview=compute_final_balance_sen(conn, active["semester_id"]) if active else None,
                    default_categories=DEFAULT_CATEGORIES,
                    form_values=data,
                    form_error=exc.message,
                    field_errors=getattr(exc, "field_errors", {}),
                    request_id=new_request_id("close"),
                    next_start_default=_default_next_start(active),
                    active_nav="budget",
                ),
                exc.status_code,
            )

        if wants_json():
            return jsonify(sem), 201
        flash(
            f"Created {sem['semester_name']} ({sem['display_start_date']} – {sem['display_end_date']}, 14 weeks).",
            "success",
        )
        return redirect(url_for("semesters.semester_categories", semester_id=sem["semester_id"]))

    semesters, active = resolve_active_semester(conn, request.args.get("semester_id"))
    if wants_json():
        return jsonify({"semesters": semesters})
    return render_template(
        "semester.html",
        semesters=semesters,
        active_semester=active,
        dashboard=get_semester_dashboard(conn, active["semester_id"]) if active else None,
        categories=get_categories(conn, active["semester_id"]) if active else [],
        close_preview=compute_final_balance_sen(conn, active["semester_id"]) if active else None,
        default_categories=DEFAULT_CATEGORIES,
        form_values={},
        form_error=None,
        field_errors={},
        request_id=new_request_id("close"),
        next_start_default=_default_next_start(active),
        active_nav="budget",
    )


@bp.route("/semesters/<int:semester_id>/categories", methods=["GET", "POST"])
def semester_categories(semester_id: int):
    conn = get_db()
    semesters, _ = resolve_active_semester(conn, semester_id)
    try:
        sem = get_semester(conn, semester_id)
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        flash(exc.message, "error")
        return redirect(url_for("semesters.manage_semesters"))

    if request.method == "POST":
        if request.is_json:
            payload = request.get_json(silent=True) or {}
            items = payload.get("categories") or []
        else:
            ids = request.form.getlist("category_id[]")
            names = request.form.getlist("category_name[]")
            amounts = request.form.getlist("planned_rm[]")
            items = []
            for idx in range(max(len(names), len(amounts))):
                items.append(
                    {
                        "category_id": ids[idx] if idx < len(ids) else "",
                        "category_name": names[idx] if idx < len(names) else "",
                        "planned_rm": amounts[idx] if idx < len(amounts) else "0",
                    }
                )
        try:
            updated = save_categories(conn, semester_id=semester_id, items=items)
        except PocketLedgerError as exc:
            if wants_json():
                return json_error(exc.to_dict(), exc.status_code)
            return (
                render_template(
                    "semester.html",
                    semesters=semesters,
                    active_semester=sem,
                    dashboard=get_semester_dashboard(conn, semester_id),
                    categories=[
                        {
                            "category_id": i.get("category_id") or "",
                            "category_name": i.get("category_name", ""),
                            "planned_sen": None,
                            "planned_rm_input": i.get("planned_rm", "0"),
                        }
                        for i in items
                    ],
                    close_preview=compute_final_balance_sen(conn, semester_id),
                    default_categories=DEFAULT_CATEGORIES,
                    form_values={},
                    form_error=exc.message,
                    field_errors=getattr(exc, "field_errors", {}),
                    request_id=new_request_id("close"),
                    next_start_default=_default_next_start(sem),
                    active_nav="budget",
                ),
                exc.status_code,
            )

        if wants_json():
            return jsonify({"semester_id": semester_id, "categories": updated})
        flash("Saved category allocations.", "success")
        return redirect(url_for("dashboard.budget_view", semester_id=semester_id))

    cats = get_categories(conn, semester_id)
    for c in cats:
        c["planned_rm_input"] = sen_to_input_str(c["planned_sen"])
    if wants_json():
        return jsonify({"semester": sem, "categories": cats})

    return render_template(
        "semester.html",
        semesters=semesters,
        active_semester=sem,
        dashboard=get_semester_dashboard(conn, semester_id),
        categories=cats,
        close_preview=compute_final_balance_sen(conn, semester_id),
        default_categories=DEFAULT_CATEGORIES,
        form_values={},
        form_error=None,
        field_errors={},
        request_id=new_request_id("close"),
        next_start_default=_default_next_start(sem),
        active_nav="budget",
    )


@bp.route("/semesters/<int:semester_id>/close", methods=["POST"])
def close_term(semester_id: int):
    conn = get_db()
    data = get_request_data()
    req_id = data.get("request_id") or new_request_id("close")
    try:
        result = close_semester_with_rollover(
            conn,
            semester_id=semester_id,
            successor_name=data.get("successor_name", ""),
            successor_start_date=data.get("successor_start_date", ""),
            request_id=req_id,
        )
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        flash(exc.message, "error")
        return redirect(url_for("semesters.manage_semesters", semester_id=semester_id))

    if wants_json():
        return jsonify(result), 200
    if result["shortfall_sen"] > 0:
        flash(
            f"Semester closed with a {format_sen_to_rm(result['shortfall_sen'])} cash shortfall (not carried over). "
            f"Created {result['successor_semester_name']} with RM0.00 opening balance.",
            "warning",
        )
    else:
        flash(
            f"Semester closed. Carried forward {format_sen_to_rm(result['rollover_sen'])} "
            f"into {result['successor_semester_name']}.",
            "success",
        )
    return redirect(url_for("dashboard.home", semester_id=result["successor_semester_id"]))


def _default_next_start(active: dict | None) -> str:
    if not active:
        return ""
    end_d = date.fromisoformat(active["end_date"])
    return (end_d + timedelta(days=1)).isoformat()
