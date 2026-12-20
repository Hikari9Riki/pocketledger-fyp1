"""Receipt scanning, preview streaming, draft review/edit, confirm, and discard routes."""
from __future__ import annotations

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from db.connection import get_db
from routes.helpers import (
    get_request_data,
    json_error,
    new_request_id,
    parse_optional_int,
    resolve_active_semester,
    wants_json,
)
from services.errors import DuplicateConflictError, PocketLedgerError
from services.expenses import confirm_receipt_draft, get_expense_detail
from services.money_dates import sen_to_input_str
from services.receipt_audit import parse_item_rows_from_input
from services.receipts import (
    discard_draft,
    get_receipt_record,
    resolve_preview_path,
    save_draft_edits,
    scan_and_stage_receipt,
)
from services.semesters import get_categories

bp = Blueprint("receipts", __name__)


def _extract_review_payload(data: dict, is_json: bool) -> dict:
    """Parse form or JSON receipt review fields consistently."""
    if is_json:
        raw_items = data.get("items") or []
        items = parse_item_rows_from_input(raw_items) if isinstance(raw_items, list) else []
        summary_adj = data.get("summary") or {}
    else:
        descs = request.form.getlist("item_description[]")
        qtys = request.form.getlist("item_quantity[]")
        units = request.form.getlist("item_unit_price_rm[]")
        lines = request.form.getlist("item_line_total_rm[]")
        raw_rows = []
        for idx in range(max(len(descs), len(lines))):
            raw_rows.append(
                {
                    "description": descs[idx] if idx < len(descs) else "",
                    "quantity": qtys[idx] if idx < len(qtys) else "1",
                    "unit_price_rm": units[idx] if idx < len(units) else "",
                    "line_total_rm": lines[idx] if idx < len(lines) else "",
                }
            )
        items = parse_item_rows_from_input(raw_rows)
        summary_adj = {
            "discount_rm": data.get("discount_rm", "0"),
            "tax_rm": data.get("tax_rm", "0"),
            "service_rm": data.get("service_rm", "0"),
            "rounding_rm": data.get("rounding_rm", "0"),
            "tax_inclusive": str(data.get("tax_inclusive", "")).lower() in ("1", "true", "on", "yes"),
        }

    from services.money_dates import parse_rm_to_sen

    def _adj_sen(key_sen: str, key_rm: str, allow_neg: bool = False) -> int:
        if key_sen in summary_adj and summary_adj[key_sen] not in (None, ""):
            return int(summary_adj[key_sen])
        val = summary_adj.get(key_rm)
        if val is None or str(val).strip() == "":
            return 0
        return parse_rm_to_sen(val, field=key_rm, allow_negative=allow_neg, allow_zero=True)

    return {
        "merchant_name": data.get("merchant_name", ""),
        "transaction_date": data.get("transaction_date", ""),
        "transaction_time": data.get("transaction_time", ""),
        "invoice_id": data.get("invoice_id", ""),
        "total_rm": data.get("total_rm") if "total_rm" in data else None,
        "total_sen": int(data["total_sen"]) if ("total_sen" in data and data["total_sen"] not in (None, "")) else None,
        "items": items,
        "summary_adjustments": {
            "discount_sen": _adj_sen("discount_sen", "discount_rm", allow_neg=True),
            "tax_sen": _adj_sen("tax_sen", "tax_rm", allow_neg=False),
            "service_sen": _adj_sen("service_sen", "service_rm", allow_neg=False),
            "rounding_sen": _adj_sen("rounding_sen", "rounding_rm", allow_neg=True),
            "tax_inclusive": bool(summary_adj.get("tax_inclusive", False)),
        },
        "total_only_confirmed": str(data.get("total_only_confirmed", "")).lower() in ("1", "true", "on", "yes"),
        "discrepancy_reason": data.get("discrepancy_reason", ""),
        "memo": data.get("memo", ""),
        "allow_duplicate_resolution": str(data.get("allow_duplicate_resolution", "")).lower() in ("1", "true", "on", "yes"),
        "duplicate_resolution_reason": data.get("duplicate_resolution_reason", ""),
    }


@bp.route("/receipts/new", methods=["GET"])
def new_scan():
    conn = get_db()
    semesters, active = resolve_active_semester(conn, request.args.get("semester_id"))
    return render_template(
        "scan.html",
        semesters=semesters,
        active_semester=active,
        scan_error=None,
        active_nav="add",
    )


@bp.route("/receipts/scan", methods=["POST"])
def scan_receipt():
    conn = get_db()
    uploaded = request.files.get("receipt") or request.files.get("file")
    if uploaded is None or not uploaded.filename:
        msg = "Choose a JPG, PNG, or PDF receipt file before scanning."
        if wants_json():
            return json_error({"code": "empty_file", "message": msg}, 422)
        semesters, active = resolve_active_semester(conn)
        return (
            render_template(
                "scan.html",
                semesters=semesters,
                active_semester=active,
                scan_error=msg,
                active_nav="add",
            ),
            422,
        )

    raw_bytes = uploaded.read()
    try:
        outcome = scan_and_stage_receipt(
            conn,
            current_app.config,
            raw_bytes=raw_bytes,
            original_filename=uploaded.filename,
        )
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        semesters, active = resolve_active_semester(conn)
        return (
            render_template(
                "scan.html",
                semesters=semesters,
                active_semester=active,
                scan_error=exc.message,
                active_nav="add",
            ),
            exc.status_code,
        )

    if outcome.kind == "already_confirmed":
        if wants_json():
            return (
                jsonify(
                    {
                        "status": "already_confirmed",
                        "receipt_id": outcome.receipt["receipt_id"],
                        "expense": outcome.expense,
                        "message": "This exact receipt file is already saved as an expense.",
                    }
                ),
                200,
            )
        flash("This exact file was already saved. Opened the existing expense instead.", "info")
        if outcome.expense:
            return redirect(url_for("expenses.expense_detail", transaction_id=outcome.expense["transaction_id"]))
        return redirect(url_for("expenses.list_expenses_view"))

    if wants_json():
        status_code = 201 if outcome.kind == "new_draft" else 200
        return (
            jsonify(
                {
                    "status": outcome.kind,
                    "receipt_id": outcome.receipt["receipt_id"],
                    "draft_revision": outcome.receipt["draft_revision"],
                    "page_count": outcome.receipt["page_count"],
                    "draft": outcome.receipt["draft"],
                }
            ),
            status_code,
        )

    if outcome.kind == "existing_draft":
        flash("Resumed your existing unconfirmed draft for this file.", "info")
    return redirect(url_for("receipts.review_receipt", receipt_id=outcome.receipt["receipt_id"]))


@bp.route("/receipts/<int:receipt_id>/review", methods=["GET"])
def review_receipt(receipt_id: int):
    conn = get_db()
    try:
        rec = get_receipt_record(conn, receipt_id)
    except PocketLedgerError as exc:
        flash(exc.message, "error")
        return redirect(url_for("expenses.list_expenses_view"))

    if rec["status"] == "confirmed":
        row = conn.execute(
            "SELECT transaction_id FROM expense_transaction WHERE receipt_id = ?", (receipt_id,)
        ).fetchone()
        if row:
            return redirect(url_for("expenses.expense_detail", transaction_id=row["transaction_id"]))

    draft = rec["draft"] or {}
    semesters, active = resolve_active_semester(
        conn, request.args.get("semester_id") or draft.get("selected_semester_id")
    )
    categories = get_categories(conn, active["semester_id"]) if active else []

    if wants_json():
        return jsonify(
            {
                "receipt_id": rec["receipt_id"],
                "status": rec["status"],
                "draft_revision": rec["draft_revision"],
                "page_count": rec["page_count"],
                "original_filename": rec["original_filename"],
                "draft": draft,
            }
        )

    return _render_review(
        rec=rec,
        draft=draft,
        semesters=semesters,
        active=active,
        categories=categories,
        form_values=_draft_to_form_values(draft),
        form_error=None,
        field_errors={},
        duplicate_candidates=[],
        request_id=new_request_id("cfm"),
    )


@bp.route("/receipts/<int:receipt_id>/draft", methods=["POST"])
def save_draft(receipt_id: int):
    conn = get_db()
    data = get_request_data()
    expected_rev = parse_optional_int(data.get("draft_revision")) or 1
    try:
        parsed = _extract_review_payload(data, request.is_json)
        total_sen = parsed["total_sen"]
        if total_sen is None and parsed["total_rm"] not in (None, ""):
            from services.money_dates import parse_rm_to_sen

            total_sen = parse_rm_to_sen(parsed["total_rm"], field="total_rm", allow_zero=True)
        updates = {
            "header": {
                "company_name": parsed["merchant_name"] or None,
                "date": parsed["transaction_date"] or None,
                "time": parsed["transaction_time"] or None,
                "invoice_id": parsed["invoice_id"] or None,
            },
            "items": parsed["items"],
            "summary": {
                **parsed["summary_adjustments"],
                "total_sen": total_sen,
            },
            "selected_semester_id": parse_optional_int(data.get("semester_id")),
            "selected_category_id": parse_optional_int(data.get("category_id")),
            "total_only_confirmed": parsed["total_only_confirmed"],
            "discrepancy_reason": parsed["discrepancy_reason"] or None,
            "memo": parsed["memo"] or None,
        }
        updated = save_draft_edits(
            conn,
            current_app.config,
            receipt_id=receipt_id,
            draft_updates=updates,
            expected_draft_revision=expected_rev,
        )
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        flash(exc.message, "error")
        return redirect(url_for("receipts.review_receipt", receipt_id=receipt_id))

    if wants_json():
        return jsonify(
            {
                "receipt_id": updated["receipt_id"],
                "draft_revision": updated["draft_revision"],
                "draft": updated["draft"],
            }
        )
    flash("Draft saved. Spending has not changed.", "info")
    return redirect(url_for("receipts.review_receipt", receipt_id=receipt_id))


@bp.route("/receipts/<int:receipt_id>/confirm", methods=["POST"])
def confirm_receipt(receipt_id: int):
    conn = get_db()
    data = get_request_data()
    req_id = data.get("request_id") or new_request_id("cfm")
    expected_rev = parse_optional_int(data.get("draft_revision")) or 1
    semester_id = parse_optional_int(data.get("semester_id"))
    category_id = parse_optional_int(data.get("category_id"))

    try:
        if not semester_id:
            semesters, active = resolve_active_semester(conn)
            semester_id = int(active["semester_id"]) if active else 0
        if not category_id:
            from services.errors import ValidationError

            raise ValidationError("Choose a budget category.", field="category_id")

        parsed = _extract_review_payload(data, request.is_json)
        result = confirm_receipt_draft(
            conn,
            current_app.config,
            receipt_id=receipt_id,
            expected_draft_revision=expected_rev,
            semester_id=semester_id,
            category_id=category_id,
            merchant_name=parsed["merchant_name"],
            transaction_date=parsed["transaction_date"],
            total_rm=parsed["total_rm"],
            total_sen=parsed["total_sen"],
            request_id=req_id,
            transaction_time=parsed["transaction_time"],
            invoice_id=parsed["invoice_id"],
            items=parsed["items"] if ("items" in data or request.form.getlist("item_description[]") or request.form.getlist("item_line_total_rm[]")) else None,
            summary_adjustments=parsed["summary_adjustments"],
            total_only_confirmed=parsed["total_only_confirmed"],
            discrepancy_reason=parsed["discrepancy_reason"],
            memo=parsed["memo"],
            allow_duplicate_resolution=parsed["allow_duplicate_resolution"],
            duplicate_resolution_reason=parsed["duplicate_resolution_reason"],
        )
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        rec = get_receipt_record(conn, receipt_id)
        draft = rec["draft"] or {}
        semesters, active = resolve_active_semester(conn, semester_id)
        categories = get_categories(conn, active["semester_id"]) if active else []
        candidates = exc.candidates if isinstance(exc, DuplicateConflictError) else []
        return (
            _render_review(
                rec=rec,
                draft=draft,
                semesters=semesters,
                active=active,
                categories=categories,
                form_values={**data},
                form_error=exc.message,
                field_errors=getattr(exc, "field_errors", {}),
                duplicate_candidates=candidates,
                request_id=req_id,
            ),
            exc.status_code,
        )

    if wants_json():
        return jsonify(result), 201
    flash(f"Saved expense: {result['merchant_name']}.", "success")
    return redirect(url_for("expenses.expense_detail", transaction_id=result["transaction_id"]))


@bp.route("/receipts/<int:receipt_id>/discard", methods=["POST"])
def discard_receipt(receipt_id: int):
    conn = get_db()
    try:
        discard_draft(conn, current_app.config, receipt_id=receipt_id)
    except PocketLedgerError as exc:
        if wants_json():
            return json_error(exc.to_dict(), exc.status_code)
        flash(exc.message, "error")
        return redirect(url_for("receipts.review_receipt", receipt_id=receipt_id))

    if wants_json():
        return jsonify({"discarded": True, "receipt_id": receipt_id})
    flash("Draft discarded.", "info")
    return redirect(url_for("expenses.list_expenses_view"))


@bp.route("/receipts/<int:receipt_id>/preview", methods=["GET"])
def preview_receipt(receipt_id: int):
    conn = get_db()
    variant = request.args.get("variant", "original")
    page = parse_optional_int(request.args.get("page")) or 1
    try:
        path = resolve_preview_path(
            conn,
            current_app.config,
            receipt_id=receipt_id,
            variant=variant,
            page=page,
        )
    except PocketLedgerError as exc:
        return json_error(exc.to_dict(), exc.status_code)
    return send_file(path, mimetype="image/png")


def _draft_to_form_values(draft: dict) -> dict:
    hdr = draft.get("header") or {}
    sm = draft.get("summary") or {}
    return {
        "merchant_name": hdr.get("company_name") or "",
        "transaction_date": hdr.get("date") or "",
        "transaction_time": hdr.get("time") or "",
        "invoice_id": hdr.get("invoice_id") or "",
        "total_rm": sen_to_input_str(sm.get("total_sen")),
        "discount_rm": sen_to_input_str(sm.get("discount_sen")) if sm.get("discount_sen") else "0.00",
        "tax_rm": sen_to_input_str(sm.get("tax_sen")) if sm.get("tax_sen") else "0.00",
        "service_rm": sen_to_input_str(sm.get("service_sen")) if sm.get("service_sen") else "0.00",
        "rounding_rm": sen_to_input_str(sm.get("rounding_sen")) if sm.get("rounding_sen") else "0.00",
        "tax_inclusive": "1" if sm.get("tax_inclusive") else "",
        "category_id": draft.get("selected_category_id") or "",
        "total_only_confirmed": "1" if draft.get("total_only_confirmed") else "",
        "discrepancy_reason": draft.get("discrepancy_reason") or "",
        "memo": draft.get("memo") or "",
    }


def _render_review(
    *,
    rec: dict,
    draft: dict,
    semesters: list[dict],
    active: dict | None,
    categories: list[dict],
    form_values: dict,
    form_error: str | None,
    field_errors: dict[str, str],
    duplicate_candidates: list[dict],
    request_id: str,
):
    items_for_ui = []
    for item in draft.get("items") or []:
        items_for_ui.append(
            {
                "description": item.get("description", ""),
                "quantity": item.get("quantity", "1"),
                "unit_price_rm": sen_to_input_str(item.get("unit_price_sen")),
                "line_total_rm": sen_to_input_str(item.get("line_total_sen")),
            }
        )
    audit = draft.get("audit") or {}
    return render_template(
        "review.html",
        receipt=rec,
        draft=draft,
        audit=audit,
        items_ui=items_for_ui,
        semesters=semesters,
        active_semester=active,
        categories=categories,
        form_values=form_values,
        form_error=form_error,
        field_errors=field_errors,
        duplicate_candidates=duplicate_candidates,
        request_id=request_id,
        active_nav="expenses",
    )
