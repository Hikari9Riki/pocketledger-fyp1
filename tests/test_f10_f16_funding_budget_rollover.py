"""Acceptance tests F10-F16: funding aid, partial receipt, dates, manual entry, over-budget, rollover."""
from __future__ import annotations

from db.connection import connect_db
from services.budget import get_semester_dashboard
from services.money_dates import weekly_plan


def _hdr():
    return {"Accept": "application/json"}


def test_f10_pending_aid_excluded_from_available_funds(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]

    resp = client.post(
        "/funding",
        json={
            "request_id": "f10-zakat-pending",
            "semester_id": sid,
            "source_type": "Zakat",
            "source_name": "Campus Zakat",
            "amount_sen": 50000,
            "status": "pending",
            "expected_date": "2026-11-05",
        },
        headers=_hdr(),
    )
    assert resp.status_code == 201

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["pending_aid_sen"] == 250000
    assert dash["available_funds_sen"] == 95000


def test_f11_full_aid_receipt_idempotent_on_retry(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]

    pending_id = client.get(f"/funding?semester_id={sid}", headers=_hdr()).get_json()["pending"][0]["funding_id"]
    body = {
        "request_id": "f11-ptptn-full",
        "received_amount_sen": 200000,
        "received_date": "2026-10-28",
    }
    r1 = client.post(f"/funding/{pending_id}/receive", json=body, headers=_hdr())
    r2 = client.post(f"/funding/{pending_id}/receive", json=body, headers=_hdr())
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.get_json() == r2.get_json()

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 295000
    assert dash["pending_aid_sen"] == 0


def test_f12_partial_aid_split_and_stale_excessive_rejection(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]

    pending_id = client.get(f"/funding?semester_id={sid}", headers=_hdr()).get_json()["pending"][0]["funding_id"]
    body = {
        "request_id": "f12-ptptn-500",
        "received_amount_sen": 50000,
        "received_date": "2026-10-28",
    }
    assert client.post(f"/funding/{pending_id}/receive", json=body, headers=_hdr()).status_code == 200
    assert client.post(f"/funding/{pending_id}/receive", json=body, headers=_hdr()).status_code == 200

    # Concurrency/stale check: new request_id trying RM1,600 against RM1,500 remaining must fail!
    excess = client.post(
        f"/funding/{pending_id}/receive",
        json={
            "request_id": "f12-ptptn-too-much",
            "received_amount_sen": 160000,
            "received_date": "2026-10-28",
        },
        headers=_hdr(),
    )
    assert excess.status_code == 409
    assert excess.get_json()["outstanding_sen"] == 150000

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 145000
    assert dash["pending_aid_sen"] == 150000


def test_f13_semester_date_boundaries_and_weekly_distribution(seeded_env):
    client = seeded_env["client"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    # Out of range rejected
    for bad_date in ("2026-10-04", "2027-01-11"):
        resp = client.post(
            "/expenses/manual",
            json={
                "request_id": f"f13-bad-{bad_date}",
                "semester_id": sid,
                "category_id": food_id,
                "merchant_name": "Boundary Cafe",
                "transaction_date": bad_date,
                "total_sen": 500,
            },
            headers=_hdr(),
        )
        assert resp.status_code == 422

    # First & last day accepted in weeks 1 and 14
    r_start = client.post(
        "/expenses/manual",
        json={
            "request_id": "f13-ok-start",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Day Zero",
            "transaction_date": "2026-10-05",
            "total_sen": 500,
        },
        headers=_hdr(),
    )
    r_end = client.post(
        "/expenses/manual",
        json={
            "request_id": "f13-ok-end",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Day 97",
            "transaction_date": "2027-01-10",
            "total_sen": 500,
        },
        headers=_hdr(),
    )
    assert r_start.status_code == 201
    assert r_end.status_code == 201
    assert client.get(f"/expenses/{r_start.get_json()['transaction_id']}", headers=_hdr()).get_json()["week_number"] == 1
    assert client.get(f"/expenses/{r_end.get_json()['transaction_id']}", headers=_hdr()).get_json()["week_number"] == 14

    # RM100.00 distributed evenly over 14 weeks: W1-W4 = 715, W5-W14 = 714
    plan = weekly_plan(10000, 14)
    assert plan == [715, 715, 715, 715] + [714] * 10
    assert sum(plan) == 10000


def test_f14_manual_lunch_updates_available_funds(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    resp = client.post(
        "/expenses/manual",
        json={
            "request_id": "f14-manual-lunch",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Nasi Campur Stall",
            "transaction_date": "2026-10-28",
            "total_rm": "7.50",
        },
        headers=_hdr(),
    )
    assert resp.status_code == 201
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 94250


def test_f15_overspend_shows_cash_shortfall_and_over_plan(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    resp = client.post(
        "/expenses/manual",
        json={
            "request_id": "f15-overspend",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Bulk Groceries",
            "transaction_date": "2026-10-28",
            "total_sen": 100000,
        },
        headers=_hdr(),
    )
    assert resp.status_code == 201
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == -5000
    assert dash["cash_status_label"] == "RM50.00 cash shortfall"
    food = next(c for c in dash["categories"] if c["category_name"] == "Food")
    assert food["remaining_sen"] == -50000
    assert food["status_label"] == "RM500.00 over plan"


def test_f16_close_semester_rolls_over_positive_balance_once(app_factory, tmp_path):
    flask_app = app_factory(instance_dir=tmp_path / "rollover_inst")
    client = flask_app.test_client()

    sem = client.post(
        "/semesters",
        json={
            "semester_name": "Term A",
            "start_date": "2026-10-05",
            "rollover_rm": "0.00",
        },
        headers=_hdr(),
    )
    assert sem.status_code == 201
    sid = sem.get_json()["semester_id"]

    # Add RM100.00 received aid
    client.post(
        "/funding",
        json={
            "request_id": "f16-aid",
            "semester_id": sid,
            "source_type": "Scholarship",
            "source_name": "Test Aid",
            "amount_sen": 10000,
            "status": "received",
            "received_date": "2026-10-05",
        },
        headers=_hdr(),
    )

    close_body = {
        "request_id": "f16-close-req",
        "successor_name": "Term B",
        "successor_start_date": "2027-01-11",
    }
    c1 = client.post(f"/semesters/{sid}/close", json=close_body, headers=_hdr())
    c2 = client.post(f"/semesters/{sid}/close", json=close_body, headers=_hdr())
    assert c1.status_code == 200
    assert c2.status_code == 200
    assert c1.get_json()["successor_semester_id"] == c2.get_json()["successor_semester_id"]
    assert c1.get_json()["rollover_sen"] == 10000

    # Different request_id attempting second close must return 409
    c3 = client.post(
        f"/semesters/{sid}/close",
        json={
            "request_id": "f16-close-req-2",
            "successor_name": "Term C",
            "successor_start_date": "2027-06-01",
        },
        headers=_hdr(),
    )
    assert c3.status_code == 409
