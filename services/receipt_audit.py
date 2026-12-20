"""Receipt draft builder and integer-sen monetary audit engine."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from services.layout_parser import parse_receipt_rows
from services.money_dates import parse_iso_date, parse_rm_to_sen


def _money_token_for_parser(token: str, allow_negative: bool = False, strict_decimal: bool = True) -> float | None:
    cleaned = re.sub(r"^(?:MYR|RM)", "", str(token or ""), flags=re.I).replace(",", ".")
    pattern = r"-?\d+\.\d{2}" if strict_decimal else r"-?\d+(?:\.\d{2})?"
    if re.fullmatch(pattern, cleaned):
        if allow_negative or not cleaned.startswith("-"):
            return float(cleaned)
    return None


def _float_to_sen_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        dec = Decimal(str(value))
        if not dec.is_finite():
            return None
        return int((dec * 100).quantize(Decimal("1")))
    except (InvalidOperation, ValueError):
        return None


def build_draft_from_ocr(
    ocr_result: dict[str, Any],
    *,
    blur_score: float,
    warped: bool,
    blur_threshold: float = 60.0,
    min_box_conf: float = 0.65,
    agg_conf_threshold: float = 0.80,
) -> dict[str, Any]:
    """Convert raw OCR rows/boxes into the versioned schema_version=1 draft JSON contract."""
    rows = ocr_result.get("rows") or []
    scores = [float(s) for s in (ocr_result.get("scores") or [])]

    parsed = parse_receipt_rows(rows, _money_token_for_parser) if rows else {
        "header": {"company_name": None, "address": None, "ssm_no": None, "invoice_id": None, "date": None},
        "items": [],
        "summary": {},
    }

    raw_header = parsed.get("header") or {}
    raw_summary = parsed.get("summary") or {}
    raw_items = parsed.get("items") or []

    date_full = raw_header.get("date")
    date_iso: str | None = None
    time_str: str | None = None
    if date_full and isinstance(date_full, str):
        date_iso = date_full[:10]
        if "T" in date_full and len(date_full) >= 16:
            hhmm = date_full[11:16]
            if hhmm != "00:00":
                time_str = hhmm

    items: list[dict[str, Any]] = []
    for item in raw_items:
        desc = item.get("raw_text") or item.get("description") or ""
        qty = item.get("quantity")
        qty_str = str(qty) if qty is not None else "1"
        unit_sen = _float_to_sen_or_none(item.get("unit_price"))
        line_sen = _float_to_sen_or_none(item.get("total_price"))
        items.append(
            {
                "description": str(desc).strip(),
                "quantity": qty_str,
                "unit_price_sen": unit_sen,
                "line_total_sen": line_sen,
            }
        )

    # Keep missing printed total strictly None (never coerce to 0).
    summary = {
        "subtotal_sen": _float_to_sen_or_none(raw_summary.get("subtotal")),
        "discount_sen": _float_to_sen_or_none(raw_summary.get("discount")) or 0,
        "tax_sen": _float_to_sen_or_none(raw_summary.get("tax")) or 0,
        "service_sen": _float_to_sen_or_none(raw_summary.get("service")) or 0,
        "rounding_sen": _float_to_sen_or_none(raw_summary.get("rounding")) or 0,
        "total_sen": _float_to_sen_or_none(raw_summary.get("total")),
        "cash_paid_sen": _float_to_sen_or_none(raw_summary.get("cash_paid")),
        "change_sen": _float_to_sen_or_none(raw_summary.get("change")),
        "tax_inclusive": False,
    }

    mean_score = (sum(scores) / len(scores)) if scores else 0.0
    min_score = min(scores) if scores else 0.0

    draft: dict[str, Any] = {
        "schema_version": 1,
        "status": "draft",
        "currency": "MYR",
        "page_count": int(ocr_result.get("page_count", 1)),
        "header": {
            "company_name": raw_header.get("company_name") or None,
            "invoice_id": raw_header.get("invoice_id") or None,
            "date": date_iso,
            "time": time_str,
            "address": raw_header.get("address") or None,
        },
        "items": items,
        "summary": summary,
        "total_only_confirmed": False,
        "discrepancy_reason": None,
        "blur_score": round(float(blur_score), 2),
        "dewarped": bool(warped),
        "raw_rows": [r.get("text", "") for r in rows],
        "ocr_stats": {
            "box_count": len(scores),
            "mean_confidence": round(mean_score, 4),
            "min_confidence": round(min_score, 4),
        },
        "field_evidence": _build_field_evidence(ocr_result.get("boxes") or [], raw_header, summary),
    }

    audit = audit_receipt_draft(
        draft,
        blur_threshold=blur_threshold,
        min_box_conf=min_box_conf,
        agg_conf_threshold=agg_conf_threshold,
    )
    draft["audit"] = audit
    return draft


def _build_field_evidence(
    boxes: list[dict[str, Any]], header: dict[str, Any], summary: dict[str, Any]
) -> dict[str, Any]:
    evidence: dict[str, Any] = {}
    merchant = header.get("company_name")
    if merchant:
        for b in boxes:
            if merchant.casefold()[:10] in b["text"].casefold():
                evidence["merchant_name"] = {
                    "page": b["page"],
                    "text": b["text"],
                    "confidence": b["confidence"],
                }
                break
    total_sen = summary.get("total_sen")
    if total_sen is not None:
        needle = f"{abs(total_sen) // 100}.{abs(total_sen) % 100:02d}"
        for b in reversed(boxes):
            if needle in b["text"].replace(",", "."):
                evidence["total_sen"] = {
                    "page": b["page"],
                    "text": b["text"],
                    "confidence": b["confidence"],
                }
                break
    return evidence


def audit_receipt_draft(
    draft: dict[str, Any],
    *,
    blur_threshold: float = 60.0,
    min_box_conf: float = 0.65,
    agg_conf_threshold: float = 0.80,
) -> dict[str, Any]:
    """Run integer-sen monetary audit and generate specific field-level warnings."""
    header = draft.get("header") or {}
    items = draft.get("items") or []
    summary = draft.get("summary") or {}
    ocr_stats = draft.get("ocr_stats") or {}

    flags: list[str] = []
    field_warnings: dict[str, str] = {}

    if not (header.get("company_name") or "").strip():
        flags.append("company_name")
        field_warnings["merchant_name"] = "Enter the merchant or stall name printed on the receipt."

    date_val = header.get("date")
    if not date_val:
        flags.append("date")
        field_warnings["transaction_date"] = "Enter the purchase date printed on the receipt."
    else:
        try:
            parse_iso_date(date_val, field="transaction_date")
        except Exception:
            flags.append("date")
            field_warnings["transaction_date"] = "Use a valid YYYY-MM-DD purchase date."

    total_sen = summary.get("total_sen")
    if total_sen is None:
        flags.append("missing_total")
        field_warnings["total_rm"] = "Enter the total printed on the receipt."
    elif int(total_sen) <= 0:
        flags.append("invalid_total")
        field_warnings["total_rm"] = "Total must be greater than RM0.00."

    valid_items = [i for i in items if i.get("line_total_sen") is not None]
    items_sum_sen = sum(int(i["line_total_sen"]) for i in valid_items)
    discount_sen = int(summary.get("discount_sen") or 0)
    service_sen = int(summary.get("service_sen") or 0)
    rounding_sen = int(summary.get("rounding_sen") or 0)
    tax_sen = int(summary.get("tax_sen") or 0)
    tax_inclusive = bool(summary.get("tax_inclusive", False))
    applied_tax_sen = 0 if tax_inclusive else tax_sen

    expected_total_sen = items_sum_sen + discount_sen + service_sen + applied_tax_sen + rounding_sen

    subtotal_sen = summary.get("subtotal_sen")
    subtotal_mismatch = bool(valid_items and subtotal_sen is not None and int(subtotal_sen) != items_sum_sen)
    if subtotal_mismatch:
        flags.append("subtotal")

    if valid_items and total_sen is not None:
        math_passed = expected_total_sen == int(total_sen)
    else:
        math_passed = False

    if not math_passed:
        flags.append("math")
        if valid_items and total_sen is not None:
            diff_sen = int(total_sen) - expected_total_sen
            field_warnings["items"] = (
                f"Items + adjustments total RM{expected_total_sen / 100:,.2f}, "
                f"but receipt total is RM{int(total_sen) / 100:,.2f} "
                f"(difference RM{abs(diff_sen) / 100:,.2f}). Adjust rows or confirm a discrepancy reason."
            )
        elif not valid_items:
            field_warnings["items"] = (
                "No itemized lines were read. Add item rows or confirm the total-only entry checkbox."
            )

    cash_paid = summary.get("cash_paid_sen")
    change = summary.get("change_sen")
    cash_check: bool | None = None
    if cash_paid is not None and change is not None and total_sen is not None:
        cash_check = (int(cash_paid) - abs(int(change))) == int(total_sen)
        if not cash_check:
            flags.append("cash_mismatch")

    blur_score = float(draft.get("blur_score") if draft.get("blur_score") is not None else 100.0)
    if blur_score < blur_threshold:
        flags.append("blur")
        field_warnings.setdefault(
            "general",
            f"Image appears blurred (sharpness {blur_score:.1f}). You can retake the photo, compare with the original, or enter values manually.",
        )

    box_count = int(ocr_stats.get("box_count", 0))
    mean_conf = float(ocr_stats.get("mean_confidence", 0.0))
    min_conf = float(ocr_stats.get("min_confidence", 0.0))
    if box_count == 0 or min_conf < min_box_conf:
        flags.append("ocr")
        field_warnings.setdefault(
            "general",
            "Some text had low recognition confidence. Check merchant, date, and total against the original image.",
        )

    confidence = round(mean_conf * (1.0 if math_passed else 0.5), 3)
    review_required = True  # Every receipt requires explicit student confirmation.
    low_confidence_flag = int(
        confidence < agg_conf_threshold
        or any(f in flags for f in ("math", "blur", "ocr", "company_name", "date", "missing_total", "subtotal"))
    )

    return {
        "math_passed": math_passed,
        "subtotal_mismatch": subtotal_mismatch,
        "cash_check": cash_check,
        "items_sum_sen": items_sum_sen,
        "expected_total_sen": expected_total_sen,
        "difference_sen": (int(total_sen) - expected_total_sen) if (valid_items and total_sen is not None) else None,
        "confidence": confidence,
        "flags": flags,
        "field_warnings": field_warnings,
        "review_required": review_required,
        "low_confidence_flag": low_confidence_flag,
    }


def parse_item_rows_from_input(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse editable line item rows from HTML form arrays or JSON payload."""
    parsed: list[dict[str, Any]] = []
    for idx, row in enumerate(raw_items):
        desc = str(row.get("description") or "").strip()
        qty_raw = str(row.get("quantity") or "1").strip()
        unit_raw = row.get("unit_price_rm") if "unit_price_rm" in row else row.get("unit_price_sen")
        line_raw = row.get("line_total_rm") if "line_total_rm" in row else row.get("line_total_sen")
        if not desc and (line_raw is None or str(line_raw).strip() == ""):
            continue
        if "line_total_sen" in row and "line_total_rm" not in row:
            line_sen = int(row["line_total_sen"]) if row["line_total_sen"] not in (None, "") else None
        else:
            line_sen = (
                parse_rm_to_sen(line_raw, field=f"items_{idx}", allow_negative=True, allow_zero=True)
                if line_raw is not None and str(line_raw).strip() != ""
                else None
            )
        if "unit_price_sen" in row and "unit_price_rm" not in row:
            unit_sen = int(row["unit_price_sen"]) if row["unit_price_sen"] not in (None, "") else None
        else:
            unit_sen = (
                parse_rm_to_sen(unit_raw, field=f"items_{idx}", allow_negative=True, allow_zero=True)
                if unit_raw is not None and str(unit_raw).strip() != ""
                else None
            )
        parsed.append(
            {
                "description": desc,
                "quantity": qty_raw or "1",
                "unit_price_sen": unit_sen,
                "line_total_sen": line_sen,
            }
        )
    return parsed
