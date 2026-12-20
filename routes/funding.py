"""Student funding aid tracker routes (pending, received, and partial disbursements)."""
from __future__ import annotations

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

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
from services.errors import PocketLedgerError
from services.funding import (
    ALLOWED_SOURCE_TYPES,
    create_funding,
    list_funding_entries,
    receive_funding,
)
from services.money_dates import format_sen_to_rm, today_malaysia

bp = Blueprint("funding", __name__)


@bp.route("/funding", methods=["GET", "POST"])
def funding_view():
    conn = get_db()
    semesters, active = resolve_active_semester(conn, request.values.get("semester_id"))
    if active is None:
        if wants_json():
            return json_error({"code": "no_semester", "message": "Create a semester first."}, 422)
        return redirect(url_for("semesters.manage_semesters"))

    sid = int(active["semester_id"])

    if request.method == "POST":
        data = get_request_data()
        req_id = data.get("request_id") or new_request_id("fnd")
        target_sid = parse_optional_int(data.get("semester_id")) or sid
        try:
            result = create_funding(
                conn,
                semester_id=target_sid,
                source_type=data.get("source_type", "PTPTN"),
                source_name=data.get("source_name", ""),
                amount_rm=data.get("amount_rm") if "amount_rm" in data else None,
                amount_sen=parse_optional_int(data.get("amount_sen")) if "amount_sen" in data else None,
                status=data.get("status", "pending"),
                expected_date=data.get("expected_date"),
                received_date=data.get("received_date"),
                memo=data.get("memo"),
                request_id=req_id,
            )
        except PocketLedgerError as exc:
            if wants_json():
                return json_error(exc.to_dict(), exc.status_code)
            return _render_funding(
                conn,
                semesters=semesters,
                active=active,
                form_values=data,
                form_error=exc.message,
                field_errors=getattr(exc, "field_errors", {}),
                request_id=req_id,
                status_code=exc.status_code,
            )

        if wants_json():
            return jsonify(result), 201
        label = "received" if result["status"] == "received" else "pending"
        flash(
            f"Added {label} aid: {result['source_name']} ({format_sen_to_rm(result['amount_sen'])}).",
            "success",
        )
        return redirect(url_for("funding.funding_view", semester_id=target_sid))

    if wants_json():
        return jsonify(list_funding_entries(conn, sid))
    return _render_funding(
        conn,
        semesters=semesters,
        active=active,
        form_values={"status": "pending", "source_type": "PTPTN"},
        form_error=None,
        field_errors={},
        request_id=new_request_id("fnd"),
        status_code=200,
    )


@bp.route("/funding/<int:funding_id>/receive", methods=["POST"])
def receive_entry(funding_id: int):
    conn = get_db()
    data = get_request_data()
    req_id = data.get("request_id") or new_request_id("rcv")
    try:
        result = receive_funding(
            conn,
            funding_id=funding_id,
            received_amount_rm=data.get("received_amount_rm") if "received_amount_rm" in data else None,
            received_amount_sen=parse_optional_int(data.get("received_amount_sen")) if "received_amount_sen" in data else None,
            received_date=data.get("received_date", ""),
            request_id=req_id,
            memo=data.get("memo"),
        )
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        flash(exc.message, "error")
        return redirect(url_for("funding.funding_view"))

    if wants_json():
        return jsonify(result), 200
    if result["partial"]:
        flash(
            f"Recorded partial payment of {format_sen_to_rm(result['received_amount_sen'])}. "
            f"{format_sen_to_rm(result['remaining_pending_sen'])} remains pending.",
            "success",
        )
    else:
        flash(
            f"Marked {format_sen_to_rm(result['received_amount_sen'])} as received.",
            "success",
        )
    return redirect(url_for("funding.funding_view", semester_id=result["semester_id"]))


def _render_funding(
    conn,
    *,
    semesters: list[dict],
    active: dict,
    form_values: dict,
    form_error: str | None,
    field_errors: dict[str, str],
    request_id: str,
    status_code: int,
):
    sid = int(active["semester_id"])
    ledger = list_funding_entries(conn, sid)
    dash = get_semester_dashboard(conn, sid)
    receive_tokens = {item["funding_id"]: new_request_id("rcv") for item in ledger["pending"]}
    return (
        render_template(
            "funding.html",
            semesters=semesters,
            active_semester=active,
            dashboard=dash,
            funding=ledger,
            source_types=ALLOWED_SOURCE_TYPES,
            receive_tokens=receive_tokens,
            today_iso=today_malaysia().isoformat(),
            form_values=form_values,
            form_error=form_error,
            field_errors=field_errors,
            request_id=request_id,
            active_nav="funding",
        ),
        status_code,
    )
