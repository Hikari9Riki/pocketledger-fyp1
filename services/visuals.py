"""Category visual tokens, inline outline SVG icons, and SVG spending donut builder (v3)."""
from __future__ import annotations

import math
from typing import Any

from services.money_dates import format_sen_to_rm

ICON_SVGS: dict[str, str] = {
    "food": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 3v7a2 2 0 0 0 2 2h0a2 2 0 0 0 2-2V3"/><path d="M6 12v9"/>'
        '<path d="M18 3v18"/><path d="M18 3c-2.5 0-4 3-4 6 0 2 1.5 3.5 4 3.5"/></svg>'
    ),
    "transport": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<rect x="4" y="4" width="16" height="13" rx="3"/><path d="M4 11h16"/>'
        '<circle cx="8" cy="14" r="1"/><circle cx="16" cy="14" r="1"/>'
        '<path d="M6 17v2M18 17v2"/></svg>'
    ),
    "academic": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H12v18H6.5A2.5 2.5 0 0 1 4 18.5z"/>'
        '<path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H12v18h5.5a2.5 2.5 0 0 0 2.5-2.5z"/></svg>'
    ),
    "mobile": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<rect x="7" y="2.5" width="10" height="19" rx="2.2"/><path d="M11 18h2"/></svg>'
    ),
    "personal": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M6 8h12l1 12H5z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/></svg>'
    ),
    "other": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/>'
        '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/></svg>'
    ),
}

CATEGORY_RULES: list[tuple[tuple[str, ...], str, str, str]] = [
    (("food", "meal", "dining", "cafe", "café", "makan", "lunch", "dinner", "grocer"), "food", "#006858", "#E5F6ED"),
    (("transport", "ride", "bus", "fuel", "grab", "mrt", "lrt", "train", "petrol", "travel"), "transport", "#1D5FBF", "#EAF1FC"),
    (("academic", "book", "print", "tuition", "study", "stationery", "lab", "class"), "academic", "#6B3FA0", "#F2ECFA"),
    (("mobile", "data", "internet", "phone", "telco", "wifi", "prepaid"), "mobile", "#0E7490", "#E6F6F9"),
    (("personal", "shop", "cloth", "care", "laundry", "health", "gift"), "personal", "#B45309", "#FEF3C7"),
]

FALLBACK_PALETTE: list[tuple[str, str]] = [
    ("#B45309", "#FEF3C7"),
    ("#526675", "#EDF1F4"),
    ("#1D5FBF", "#EAF1FC"),
    ("#6B3FA0", "#F2ECFA"),
    ("#0E7490", "#E6F6F9"),
]

SHORT_LABELS: dict[str, str] = {
    "academic materials": "Books",
    "mobile & data": "Data",
    "personal & other": "Personal",
    "transportation": "Transport",
}

DONUT_RADIUS = 78.0
DONUT_CIRCUMFERENCE = 2.0 * math.pi * DONUT_RADIUS


def category_visual(category_name: str, fallback_index: int = 0) -> dict[str, str]:
    """Return consistent colour, tint, inline outline SVG, and short label for a category."""
    low = (category_name or "").casefold().strip()
    short = SHORT_LABELS.get(low, (category_name or "Other").strip())
    for keywords, key, color, tint in CATEGORY_RULES:
        if any(kw in low for kw in keywords):
            return {
                "key": key,
                "color": color,
                "tint": tint,
                "icon_svg": ICON_SVGS[key],
                "short_name": short,
            }
    if "other" in low:
        return {
            "key": "other",
            "color": "#526675",
            "tint": "#EDF1F4",
            "icon_svg": ICON_SVGS["other"],
            "short_name": short,
        }
    fb_color, fb_tint = FALLBACK_PALETTE[fallback_index % len(FALLBACK_PALETTE)]
    return {
        "key": "other",
        "color": fb_color,
        "tint": fb_tint,
        "icon_svg": ICON_SVGS["other"],
        "short_name": short,
    }


def build_spending_donut(categories: list[dict[str, Any]], total_spent_sen: int) -> dict[str, Any]:
    """Build accessible SVG donut segments capped at 5 categories + grouped 'Other'."""
    circ = round(DONUT_CIRCUMFERENCE, 2)
    if total_spent_sen <= 0:
        return {
            "is_empty": True,
            "total_spent_sen": 0,
            "display_total": "RM0.00",
            "circumference": circ,
            "slices": [],
        }

    non_zero = [c for c in categories if int(c.get("spent_sen") or 0) > 0]
    if not non_zero:
        return {
            "is_empty": True,
            "total_spent_sen": 0,
            "display_total": "RM0.00",
            "circumference": circ,
            "slices": [],
        }

    non_zero.sort(key=lambda c: (-int(c["spent_sen"]), str(c.get("category_name", ""))))
    grouped: list[dict[str, Any]] = []
    if len(non_zero) > 5:
        top = non_zero[:5]
        rest = non_zero[5:]
        for idx, cat in enumerate(top):
            vis = cat.get("visual") or category_visual(cat["category_name"], idx)
            grouped.append(
                {
                    "category_id": cat["category_id"],
                    "category_name": cat["category_name"],
                    "short_name": vis["short_name"],
                    "spent_sen": int(cat["spent_sen"]),
                    "color": vis["color"],
                    "tint": vis["tint"],
                    "icon_svg": vis["icon_svg"],
                }
            )
        rest_sen = sum(int(c["spent_sen"]) for c in rest)
        other_vis = {
            "key": "other",
            "color": "#526675",
            "tint": "#EDF1F4",
            "icon_svg": ICON_SVGS["other"],
            "short_name": "Other",
        }
        grouped.append(
            {
                "category_id": None,
                "category_name": "Other",
                "short_name": "Other",
                "spent_sen": rest_sen,
                "color": other_vis["color"],
                "tint": other_vis["tint"],
                "icon_svg": other_vis["icon_svg"],
            }
        )
    else:
        for idx, cat in enumerate(non_zero):
            vis = cat.get("visual") or category_visual(cat["category_name"], idx)
            grouped.append(
                {
                    "category_id": cat["category_id"],
                    "category_name": cat["category_name"],
                    "short_name": vis["short_name"],
                    "spent_sen": int(cat["spent_sen"]),
                    "color": vis["color"],
                    "tint": vis["tint"],
                    "icon_svg": vis["icon_svg"],
                }
            )

    gap = 3.5 if len(grouped) > 1 else 0.0
    denom = float(sum(s["spent_sen"] for s in grouped))
    cumulative = 0.0
    slices: list[dict[str, Any]] = []
    for idx, sl in enumerate(grouped):
        fraction = sl["spent_sen"] / denom
        raw_len = fraction * DONUT_CIRCUMFERENCE
        dash_len = max(2.0, raw_len - gap)
        pct_num = round(fraction * 100)
        pct_label = f"{max(1, pct_num)}%"
        slices.append(
            {
                **sl,
                "index": idx,
                "display_spent": format_sen_to_rm(sl["spent_sen"]),
                "pct": max(1, pct_num),
                "pct_label": pct_label,
                "dash_array": f"{dash_len:.2f} {DONUT_CIRCUMFERENCE:.2f}",
                "dash_offset": f"{-cumulative:.2f}",
                "delay_ms": idx * 55,
            }
        )
        cumulative += raw_len

    return {
        "is_empty": False,
        "total_spent_sen": int(denom),
        "display_total": format_sen_to_rm(int(denom)),
        "circumference": circ,
        "slices": slices,
    }
