"""v3 consumer visual UX tests: zero jargon, spending donut math, app shell & snap-scroll CSS."""
from __future__ import annotations

import io
from pathlib import Path

from services.visuals import build_spending_donut
from tests.conftest import make_png_bytes

ROOT_DIR = Path(__file__).resolve().parent.parent

FORBIDDEN_UI_TERMS = (
    "python app.py",
    "OpenCV",
    "PyMuPDF",
    "RapidOCR",
    "SQLite",
    "SHA-256",
    "3-tier",
    "FYP1 Flask prototype",
    "Sharpness:",
    "Revision ",
    "Codespaces",
)


def test_v3_zero_developer_jargon_in_flask_screens(seeded_env):
    client = seeded_env["client"]
    sid = seeded_env["semester_id"]

    scan = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_png_bytes(text="V3")), "v3.png")},
        headers={"Accept": "application/json"},
        content_type="multipart/form-data",
    )
    rid = scan.get_json()["receipt_id"]
    tx_id = client.get(f"/expenses?semester_id={sid}", headers={"Accept": "application/json"}).get_json()["expenses"][0]["transaction_id"]

    for route in (
        f"/dashboard?semester_id={sid}",
        f"/budget?semester_id={sid}",
        f"/expenses?semester_id={sid}",
        f"/expenses/{tx_id}",
        f"/funding?semester_id={sid}",
        f"/receipts/new?semester_id={sid}",
        f"/receipts/{rid}/review",
        f"/expenses/manual?semester_id={sid}",
        f"/semesters?semester_id={sid}",
    ):
        resp = client.get(route)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        for term in FORBIDDEN_UI_TERMS:
            assert term not in html, f"Developer term '{term}' leaked on {route}"


def test_v3_zero_developer_jargon_in_github_pages_app():
    index_html = (ROOT_DIR / "web_pages" / "index.html").read_text(encoding="utf-8")
    # Exclude the Web Crypto API algorithm identifier argument (not visible UI text).
    pages_js = (ROOT_DIR / "web_pages" / "pages_app.js").read_text(encoding="utf-8").replace(
        'crypto.subtle.digest("SHA-256"', 'crypto.subtle.digest("ALG"'
    )
    for label, content in (("web_pages/index.html", index_html), ("web_pages/pages_app.js", pages_js)):
        for term in FORBIDDEN_UI_TERMS:
            assert term not in content, f"Developer term '{term}' leaked in {label}"


def test_v3_donut_chart_reconciliation_cap_and_empty():
    # Week 4 fixture breakdown: 200 + 60 + 50 + 40 = 350 RM
    cats = [
        {"category_id": 1, "category_name": "Food", "spent_sen": 20000},
        {"category_id": 2, "category_name": "Transportation", "spent_sen": 5000},
        {"category_id": 3, "category_name": "Academic Materials", "spent_sen": 6000},
        {"category_id": 4, "category_name": "Mobile & Data", "spent_sen": 4000},
        {"category_id": 5, "category_name": "Personal & Other", "spent_sen": 0},
    ]
    donut = build_spending_donut(cats, 35000)
    assert donut["is_empty"] is False
    assert len(donut["slices"]) == 4
    assert sum(s["spent_sen"] for s in donut["slices"]) == 35000
    assert donut["slices"][0]["category_name"] == "Food"
    assert donut["slices"][0]["pct"] == 57

    # More than 5 non-zero categories collapse 6th+ into Other
    many = [{"category_id": i, "category_name": f"Cat {i}", "spent_sen": (10 - i) * 1000} for i in range(1, 8)]
    donut_many = build_spending_donut(many, sum(c["spent_sen"] for c in many))
    assert len(donut_many["slices"]) == 6
    assert donut_many["slices"][-1]["category_name"] == "Other"
    assert donut_many["slices"][-1]["category_id"] is None

    # Zero spend renders neutral empty ring safely
    empty = build_spending_donut(cats, 0)
    assert empty["is_empty"] is True
    assert empty["slices"] == []


def test_v3_dashboard_donut_snap_strips_and_motion_css(seeded_env):
    client = seeded_env["client"]
    sid = seeded_env["semester_id"]

    dash_html = client.get(f"/dashboard?semester_id={sid}&as_of_date=2026-10-28").get_data(as_text=True)
    assert 'class="donut-svg"' in dash_html
    assert 'class="cat-badge"' in dash_html
    assert "data-donut-idx=" in dash_html
    assert 'data-open-sheet="balance-sheet"' in dash_html

    exp_html = client.get(f"/expenses?semester_id={sid}").get_data(as_text=True)
    bud_html = client.get(f"/budget?semester_id={sid}").get_data(as_text=True)
    assert "snap-strip" in exp_html
    assert "snap-strip" in bud_html

    css = client.get("/static/css/app.css").get_data(as_text=True)
    for token in (
        "100dvh",
        "overscroll-behavior-y: contain",
        "scroll-snap-type: x proximity",
        "--ease-standard",
        "@media (prefers-reduced-motion: reduce)",
    ):
        assert token in css, f"Missing v3 CSS token: {token}"
