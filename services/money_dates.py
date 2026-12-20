"""Integer-sen money helpers and 14-week continuous academic calendar rules."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from services.errors import ValidationError

MONTH_ABBR = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

SEMESTER_WEEKS = 14
SEMESTER_LAST_DAY_OFFSET = 97  # 98 calendar days inclusive: day 0..day 97
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")
MALAYSIA_TZ = timezone(timedelta(hours=8))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_malaysia() -> date:
    return datetime.now(MALAYSIA_TZ).date()


def parse_rm_to_sen(
    value: Any,
    *,
    field: str = "amount",
    allow_negative: bool = False,
    allow_zero: bool = False,
) -> int:
    """Parse RM decimal text (e.g. 'RM 1,421.50' or '28.5') strictly into integer sen."""
    if value is None:
        raise ValidationError("Enter a valid RM amount.", field=field)
    if isinstance(value, bool):
        raise ValidationError("Enter a valid RM amount.", field=field)

    raw = str(value).strip()
    if not raw:
        raise ValidationError("Enter a valid RM amount.", field=field)

    cleaned = re.sub(r"^(?:MYR|RM)\s*", "", raw, flags=re.I)
    cleaned = cleaned.replace(",", "").strip()

    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        raise ValidationError("Enter a valid RM amount (e.g. 28.50).", field=field) from None

    if not dec.is_finite():
        raise ValidationError("Enter a finite RM amount.", field=field)

    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValidationError("Use at most two decimal places (e.g. 28.50).", field=field)

    sen = int((dec * 100).to_integral_exact())
    if not allow_negative and sen < 0:
        raise ValidationError("Amount cannot be negative.", field=field)
    if not allow_zero and sen == 0:
        raise ValidationError("Amount must be greater than RM0.00.", field=field)
    return sen


def sen_to_input_str(sen: int | None) -> str:
    """Format integer sen for form inputs without currency prefix or commas."""
    if sen is None:
        return ""
    sign = "-" if sen < 0 else ""
    abs_sen = abs(sen)
    return f"{sign}{abs_sen // 100}.{abs_sen % 100:02d}"


def format_sen_to_rm(sen: int | None, *, signed: bool = False) -> str:
    """Format integer sen as 'RM1,421.50' or '-RM50.00'."""
    if sen is None:
        return "—"
    abs_sen = abs(sen)
    rm_part = f"{abs_sen // 100:,}.{abs_sen % 100:02d}"
    if sen < 0:
        return f"-RM{rm_part}"
    if signed and sen > 0:
        return f"+RM{rm_part}"
    return f"RM{rm_part}"


def format_shortfall_label(sen: int, kind: str = "plan") -> str:
    """Return explicit accessible text for negative cash or over-plan amounts."""
    abs_rm = format_sen_to_rm(abs(sen))
    if kind == "cash":
        return f"{abs_rm} cash shortfall" if sen < 0 else f"{abs_rm} available"
    return f"{abs_rm} over plan" if sen < 0 else f"{abs_rm} remaining"


def parse_iso_date(value: Any, *, field: str = "date") -> date:
    """Strictly parse YYYY-MM-DD calendar date."""
    raw = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise ValidationError("Enter a date in YYYY-MM-DD format.", field=field)
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError("Enter a valid calendar date.", field=field) from None


def parse_optional_time(value: Any, *, field: str = "transaction_time") -> str | None:
    """Normalize optional HH:MM or HH:MM:SS time string to HH:MM (or HH:MM:SS)."""
    raw = str(value or "").strip()
    if not raw:
        return None
    match = TIME_RE.fullmatch(raw)
    if not match:
        raise ValidationError("Enter time as HH:MM (24-hour clock, e.g. 18:40).", field=field)
    hh, mm, ss = match.group(1), match.group(2), match.group(3)
    return f"{hh}:{mm}:{ss}" if ss else f"{hh}:{mm}"


def normalize_time_for_compare(value: str | None) -> str | None:
    """Return canonical HH:MM(:SS) stripping trailing ':00' seconds for fair comparison."""
    if not value:
        return None
    match = TIME_RE.fullmatch(value.strip())
    if not match:
        return value.strip()
    hh, mm, ss = match.group(1), match.group(2), match.group(3)
    if ss and ss != "00":
        return f"{hh}:{mm}:{ss}"
    return f"{hh}:{mm}"


def format_display_date(value: date | str | None) -> str:
    """Format date unambiguously as '28 Oct 2026'."""
    if not value:
        return "—"
    if isinstance(value, str):
        raw = value[:10]
        try:
            d = date.fromisoformat(raw)
        except ValueError:
            return value
    else:
        d = value
    return f"{d.day} {MONTH_ABBR[d.month]} {d.year}"


def format_short_range(start: date, end: date) -> str:
    """Format a week date range concisely, e.g. '26 Oct – 1 Nov'."""
    if start.year == end.year and start.month == end.month:
        return f"{start.day} – {end.day} {MONTH_ABBR[end.month]}"
    if start.year == end.year:
        return f"{start.day} {MONTH_ABBR[start.month]} – {end.day} {MONTH_ABBR[end.month]}"
    return (
        f"{start.day} {MONTH_ABBR[start.month]} {start.year} – "
        f"{end.day} {MONTH_ABBR[end.month]} {end.year}"
    )


def compute_semester_end_date(start_date: date) -> date:
    """Inclusive end date for 14 continuous weeks (98 calendar days)."""
    return start_date + timedelta(days=SEMESTER_LAST_DAY_OFFSET)


def budget_week_for_date(tx_date: date, start_date: date) -> int:
    """Return continuous budget week 1..14 (holidays included) or raise ValidationError."""
    delta_days = (tx_date - start_date).days
    end_date = compute_semester_end_date(start_date)
    if delta_days < 0 or delta_days > SEMESTER_LAST_DAY_OFFSET:
        raise ValidationError(
            f"Date must fall inside this semester ({format_display_date(start_date)} to {format_display_date(end_date)}).",
            field="transaction_date",
        )
    return (delta_days // 7) + 1


def week_date_ranges(start_date: date) -> list[dict[str, Any]]:
    """Build all 14 continuous calendar week descriptors."""
    ranges: list[dict[str, Any]] = []
    for week in range(1, SEMESTER_WEEKS + 1):
        w_start = start_date + timedelta(days=(week - 1) * 7)
        w_end = w_start + timedelta(days=6)
        ranges.append(
            {
                "week": week,
                "start_date": w_start.isoformat(),
                "end_date": w_end.isoformat(),
                "label": format_short_range(w_start, w_end),
                "heading": f"Week {week} of {SEMESTER_WEEKS}",
            }
        )
    return ranges


def weekly_plan(planned_sen: int, weeks: int = SEMESTER_WEEKS) -> list[int]:
    """Divide integer sen across weeks, distributing remainder 1 sen at a time from week 1."""
    if planned_sen < 0:
        raise ValueError("planned_sen must be non-negative")
    quotient, remainder = divmod(planned_sen, weeks)
    return [quotient + (1 if index < remainder else 0) for index in range(weeks)]


def parse_non_blank(value: Any, *, field: str, label: str, max_len: int = 200) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        raise ValidationError(f"Enter a {label}.", field=field)
    if len(text) > max_len:
        raise ValidationError(f"{label.capitalize()} must be {max_len} characters or fewer.", field=field)
    return text
