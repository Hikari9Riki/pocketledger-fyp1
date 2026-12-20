"""Expense ledger, manual entry, detail view, and revision-checked edit routes."""
from __future__ import annotations

from datetime import date

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for

from db.connection import get_db
from routes.helpers import (
    get_request_data,
    json_error,
    new_request_id,
    parse_optional_int,
    resolve_active_semester,
    wants_json,
)
from services.budget import get_semester_dashboard
from services.errors import DuplicateConflictError, PocketLedgerError, ValidationError
from services.expenses import (
    create_manual_expense,
    edit_confirmed_expense,
    get_expense_detail,
    list_expenses,
)
from services.money_dates import sen_to_input_str, week_date_ranges
from services.semesters import get_categories

bp = Blueprint("expenses", __name__)


@bp.route("/expenses", methods=["GET"])
def list_expenses_view():
    conn = get_db()
    semesters, active = resolve_active_semester(conn, request.args.get("semester_id"))
    if active is None:
        return redirect(url_for("semesters.manage_semesters"))

    sid = int(active["semester_id"])
    category_id = parse_optional_int(request.args.get("category_id"))
    week = parse_optional_int(request.args.get("week"))
    if week is not None and not (1 <= week <= 14):
        week = None

    categories = get_categories(conn, sid)
    all_items = list_expenses(conn, sid)
    items = [
        e
        for e in all_items
        if (category_id is None or int(e["category_id"]) == category_id)
        and (week is None or int(e["week_number"]) == week)
    ]
    dash = get_semester_dashboard(conn, sid)
    weeks = week_date_ranges(date.fromisoformat(active["start_date"]))

    if wants_json():
        return jsonify({"semester": active, "expenses": items, "drafts": dash["drafts"]})

    expenses_client_data = [
        {
            "id": int(e["transaction_id"]),
            "category_id": int(e["category_id"]),
            "week": int(e["week_number"]),
            "merchant": e["merchant_name"],
            "date": e["display_date"],
            "source": "Receipt" if e["entry_source"] == "scan" else "Manual",
            "amount": e["display_amount"],
            "total_sen": int(e["total_sen"]),
            "href": url_for("expenses.expense_detail", transaction_id=e["transaction_id"]),
            "tint": e["visual"]["tint"],
            "color": e["visual"]["color"],
            "icon_svg": e["visual"]["icon_svg"],
        }
        for e in all_items
    ]

    return render_template(
        "expenses.html",
        semesters=semesters,
        active_semester=active,
        categories=categories,
        weeks=weeks,
        expenses=items,
        expenses_client_data=expenses_client_data,
        drafts=dash["drafts"],
        filter_category_id=category_id,
        filter_week=week,
        filtered_total_sen=sum(int(e["total_sen"]) for e in items),
        active_nav="expenses",
    )


@bp.route("/expenses/manual", methods=["GET", "POST"])
def manual_entry():
    conn = get_db()
    semesters, active = resolve_active_semester(conn, request.values.get("semester_id"))
    if active is None:
        if wants_json():
            return json_error({"code": "no_semester", "message": "Create a semester first."}, 422)
        flash("Set up a semester before adding expenses.", "info")
        return redirect(url_for("semesters.manage_semesters"))

    sid = int(active["semester_id"])
    categories = get_categories(conn, sid)

    if request.method == "POST":
        data = get_request_data()
        req_id = data.get("request_id") or new_request_id("man")
        target_sid = parse_optional_int(data.get("semester_id")) or sid
        target_cid = parse_optional_int(data.get("category_id"))
        allow_dup = str(data.get("allow_duplicate_resolution", "")).lower() in (
            "1",
            "true",
            "on",
            "yes",
        )
        try:
            if not target_cid:
                raise ValidationError("Select a budget category.", field="category_id")
            result = create_manual_expense(
                conn,
                semester_id=target_sid,
                category_id=target_cid,
                merchant_name=data.get("merchant_name", ""),
                transaction_date=data.get("transaction_date", ""),
                total_rm=data.get("total_rm") if "total_rm" in data else None,
                total_sen=parse_optional_int(data.get("total_sen")) if "total_sen" in data else None,
                request_id=req_id,
                transaction_time=data.get("transaction_time", ""),
                invoice_id=data.get("invoice_id", ""),
                memo=data.get("memo", ""),
                allow_duplicate_resolution=allow_dup,
                duplicate_resolution_reason=data.get("duplicate_resolution_reason", ""),
            )
        except PocketLedgerError as exc:
            if wants_json():
                return json_error(exc.to_dict(), exc.status_code)
            candidates = exc.candidates if isinstance(exc, DuplicateConflictError) else []
            return (
                render_template(
                    "manual.html",
                    semesters=semesters,
                    active_semester=active,
                    categories=categories,
                    form_values=data,
                    form_error=exc.message,
                    field_errors=getattr(exc, "field_errors", {}),
                    duplicate_candidates=candidates,
                    request_id=req_id,
                    active_nav="add",
                ),
                exc.status_code,
            )

        if wants_json():
            return jsonify(result), 201
        flash(f"Added manual expense: {result['merchant_name']}.", "success")
        return redirect(url_for("expenses.expense_detail", transaction_id=result["transaction_id"]))

    default_date = active["start_date"]
    return render_template(
        "manual.html",
        semesters=semesters,
        active_semester=active,
        categories=categories,
        form_values={"transaction_date": default_date},
        form_error=None,
        field_errors={},
        duplicate_candidates=[],
        request_id=new_request_id("man"),
        active_nav="add",
    )


@bp.route("/expenses/<int:transaction_id>", methods=["GET"])
def expense_detail(transaction_id: int):
    conn = get_db()
    try:
        tx = get_expense_detail(conn, transaction_id)
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        flash(exc.message, "error")
        return redirect(url_for("expenses.list_expenses_view"))

    semesters, active = resolve_active_semester(conn, tx["semester_id"])
    categories = get_categories(conn, tx["semester_id"])
    if wants_json():
        return jsonify(tx)

    form_values = {
        "merchant_name": tx["merchant_name"],
        "transaction_date": tx["transaction_date"],
        "transaction_time": tx["transaction_time"] or "",
        "invoice_id": tx["invoice_id"] or "",
        "category_id": str(tx["category_id"]),
        "total_rm": sen_to_input_str(tx["total_sen"]),
        "memo": tx["memo"] or "",
    }
    return render_template(
        "expense_detail.html",
        expense=tx,
        semesters=semesters,
        active_semester=active,
        categories=categories,
        form_values=form_values,
        form_error=None,
        field_errors={},
        duplicate_candidates=[],
        request_id=new_request_id("edt"),
        active_nav="expenses",
    )


@bp.route("/expenses/<int:transaction_id>/edit", methods=["POST"])
def edit_expense(transaction_id: int):
    conn = get_db()
    data = get_request_data()
    req_id = data.get("request_id") or new_request_id("edt")
    expected_rev = parse_optional_int(data.get("expected_revision"))
    category_id = parse_optional_int(data.get("category_id"))
    allow_dup = str(data.get("allow_duplicate_resolution", "")).lower() in (
        "1",
        "true",
        "on",
        "yes",
    )

    try:
        if expected_rev is None:
            raise ValidationError("Missing expense revision.", field="expected_revision")
        if not category_id:
            raise ValidationError("Select a budget category.", field="category_id")
        result = edit_confirmed_expense(
            conn,
            current_app.config,
            transaction_id=transaction_id,
            expected_revision=expected_rev,
            category_id=category_id,
            merchant_name=data.get("merchant_name", ""),
            transaction_date=data.get("transaction_date", ""),
            total_rm=data.get("total_rm") if "total_rm" in data else None,
            total_sen=parse_optional_int(data.get("total_sen")) if "total_sen" in data else None,
            request_id=req_id,
            transaction_time=data.get("transaction_time", ""),
            invoice_id=data.get("invoice_id", ""),
            memo=data.get("memo", ""),
            allow_duplicate_resolution=allow_dup,
            duplicate_resolution_reason=data.get("duplicate_resolution_reason", ""),
        )
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        tx = get_expense_detail(conn, transaction_id)
        semesters, active = resolve_active_semester(conn, tx["semester_id"])
        categories = get_categories(conn, tx["semester_id"])
        candidates = exc.candidates if isinstance(exc, DuplicateConflictError) else []
        return (
            render_template(
                "expense_detail.html",
                expense=tx,
                semesters=semesters,
                active_semester=active,
                categories=categories,
                form_values={**data},
                form_error=exc.message,
                field_errors=getattr(exc, "field_errors", {}),
                duplicate_candidates=candidates,
                request_id=req_id,
                active_nav="expenses",
            ),
            exc.status_code,
        )

    if wants_json():
        return jsonify(result), 200
    flash("Updated saved expense and recalculated semester totals.", "success")
    return redirect(url_for("expenses.expense_detail", transaction_id=transaction_id))
