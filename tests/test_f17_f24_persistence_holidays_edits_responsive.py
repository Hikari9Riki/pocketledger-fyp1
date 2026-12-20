"""Acceptance tests F17-F22, F24, plus rollback, cross-semester FK, and backup/restore checks."""
from __future__ import annotations

import io
import re
from pathlib import Path

from db.connection import backup_instance, connect_db, restore_instance
from services.budget import get_semester_dashboard
from tests.conftest import make_png_bytes


def _hdr():
    return {"Accept": "application/json"}


def test_f17_persistence_across_restart_and_backup_restore(app_factory, tmp_path):
    inst = tmp_path / "inst_persist"
    app1 = app_factory(instance_dir=inst, ocr_runner=lambda imgs: [[] for _ in imgs])
    c1 = app1.test_client()

    sem = c1.post(
        "/semesters",
        json={"semester_name": "Persist Term", "start_date": "2026-10-05", "rollover_rm": "100.00"},
        headers=_hdr(),
    ).get_json()
    sid = sem["semester_id"]
    cat_id = c1.get(f"/semesters/{sid}/categories", headers=_hdr()).get_json()["categories"][0]["category_id"]

    c1.post(
        "/expenses/manual",
        json={
            "request_id": "f17-exp-1",
            "semester_id": sid,
            "category_id": cat_id,
            "merchant_name": "Saved Cafe",
            "transaction_date": "2026-10-28",
            "total_sen": 1500,
        },
        headers=_hdr(),
    )
    scan = c1.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_png_bytes(text="PERSIST")), "keep.png")},
        headers=_hdr(),
        content_type="multipart/form-data",
    )
    rid = scan.get_json()["receipt_id"]

    # Restart with a brand-new Flask app instance pointing to the same folder
    app2 = app_factory(instance_dir=inst)
    c2 = app2.test_client()
    dash = c2.get(f"/dashboard?semester_id={sid}&as_of_date=2026-10-28", headers=_hdr()).get_json()
    assert dash["actual_expenses_sen"] == 1500
    assert dash["available_funds_sen"] == 8500
    assert len(dash["drafts"]) == 1
    assert c2.get(f"/receipts/{rid}/preview?variant=original&page=1").status_code == 200

    # Backup and restore into an empty directory
    backup_dir = tmp_path / "backup_copy"
    restored_dir = tmp_path / "restored_inst"
    backup_instance(inst, backup_dir)
    restore_instance(backup_dir, restored_dir)

    app3 = app_factory(instance_dir=restored_dir)
    c3 = app3.test_client()
    restored_dash = c3.get(f"/dashboard?semester_id={sid}&as_of_date=2026-10-28", headers=_hdr()).get_json()
    assert restored_dash["actual_expenses_sen"] == 1500
    assert c3.get(f"/receipts/{rid}/preview?variant=original&page=1").status_code == 200


def test_f18_offline_assets_have_zero_external_cdns(seeded_env):
    client = seeded_env["client"]
    sid = seeded_env["semester_id"]

    for route in (
        f"/dashboard?semester_id={sid}",
        f"/budget?semester_id={sid}",
        f"/expenses?semester_id={sid}",
        f"/funding?semester_id={sid}",
        f"/receipts/new?semester_id={sid}",
        f"/expenses/manual?semester_id={sid}",
        f"/semesters?semester_id={sid}",
    ):
        resp = client.get(route)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        # No external stylesheet/script/img URLs
        assert not re.search(r'(?:src|href)=["\']https?://', html, re.I), f"External asset found on {route}"

    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200


def test_f19_holiday_expense_stays_in_continuous_week7(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    resp = client.post(
        "/expenses/manual",
        json={
            "request_id": "f19-holiday-meal",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Hometown Cafe",
            "transaction_date": "2026-11-16",
            "total_sen": 750,
        },
        headers=_hdr(),
    )
    assert resp.status_code == 201

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date="2026-11-30")
    finally:
        conn.close()
    assert dash["semester"]["end_date"] == "2027-01-10"
    assert dash["weeks"][6]["week"] == 7
    assert dash["weeks"][6]["actual_sen"] == 750
    assert dash["weeks"][7]["week"] == 8
    assert dash["weeks"][7]["start_date"] == "2026-11-23"


def test_f20_edit_saved_expense_recalculates_balance_and_keeps_evidence(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    scan = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_png_bytes(text="F20")), "f20.png")},
        headers=_hdr(),
        content_type="multipart/form-data",
    )
    rid = scan.get_json()["receipt_id"]
    saved = client.post(
        f"/receipts/{rid}/confirm",
        json={
            "request_id": "f20-create",
            "draft_revision": 1,
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Edit Bistro",
            "transaction_date": "2026-10-28",
            "total_rm": "28.50",
            "total_only_confirmed": True,
        },
        headers=_hdr(),
    ).get_json()
    tx_id = saved["transaction_id"]

    edit_body = {
        "request_id": "f20-edit-1",
        "expected_revision": 1,
        "category_id": food_id,
        "merchant_name": "Edit Bistro",
        "transaction_date": "2026-10-28",
        "total_rm": "26.50",
    }
    e1 = client.post(f"/expenses/{tx_id}/edit", json=edit_body, headers=_hdr())
    e2 = client.post(f"/expenses/{tx_id}/edit", json=edit_body, headers=_hdr())
    assert e1.status_code == 200
    assert e2.status_code == 200
    assert e1.get_json() == e2.get_json()

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
        rec = conn.execute("SELECT file_hash, status FROM receipt_document WHERE receipt_id = ?", (rid,)).fetchone()
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 92350
    assert rec["status"] == "confirmed"
    assert len(rec["file_hash"]) == 64


def test_f21_move_category_week_reject_stale_closed_and_cross_semester(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]
    transport_id = seeded_env["cats"]["Transportation"]

    tx = client.post(
        "/expenses/manual",
        json={
            "request_id": "f21-create",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Moveable Item",
            "transaction_date": "2026-10-28",
            "total_sen": 1000,
        },
        headers=_hdr(),
    ).get_json()
    tx_id = tx["transaction_id"]

    # Move RM10 from Food (Week 4) to Transport (Week 7)
    moved = client.post(
        f"/expenses/{tx_id}/edit",
        json={
            "request_id": "f21-move",
            "expected_revision": 1,
            "category_id": transport_id,
            "merchant_name": "Moveable Item",
            "transaction_date": "2026-11-16",
            "total_sen": 1000,
        },
        headers=_hdr(),
    )
    assert moved.status_code == 200

    # Stale revision rejected
    stale = client.post(
        f"/expenses/{tx_id}/edit",
        json={
            "request_id": "f21-stale",
            "expected_revision": 1,
            "category_id": food_id,
            "merchant_name": "Moveable Item",
            "transaction_date": "2026-10-28",
            "total_sen": 900,
        },
        headers=_hdr(),
    )
    assert stale.status_code == 409
    assert stale.get_json()["code"] == "stale_revision"

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date="2026-11-30")
    finally:
        conn.close()
    assert dash["actual_expenses_sen"] == 36000
    assert dash["weeks"][6]["actual_sen"] == 1000
    assert next(c for c in dash["categories"] if c["category_name"] == "Food")["spent_sen"] == 20000
    assert next(c for c in dash["categories"] if c["category_name"] == "Transportation")["spent_sen"] == 6000

    # Close semester and verify successor category cannot be used on old term & closed edit rejected
    close_res = client.post(
        f"/semesters/{sid}/close",
        json={
            "request_id": "f21-close",
            "successor_name": "Semester 2 2026/2027",
            "successor_start_date": "2027-01-11",
        },
        headers=_hdr(),
    )
    assert close_res.status_code == 200
    closed_edit = client.post(
        f"/expenses/{tx_id}/edit",
        json={
            "request_id": "f21-closed-edit",
            "expected_revision": 2,
            "category_id": food_id,
            "merchant_name": "Illegal Edit",
            "transaction_date": "2026-10-28",
            "total_sen": 500,
        },
        headers=_hdr(),
    )
    assert closed_edit.status_code == 409
    assert closed_edit.get_json()["code"] == "semester_closed"

    # Cross-semester category rejected on successor semester
    next_sid = close_res.get_json()["successor_semester_id"]
    cross_cat = client.post(
        "/expenses/manual",
        json={
            "request_id": "f21-cross-cat",
            "semester_id": next_sid,
            "category_id": food_id,  # belongs to old semester!
            "merchant_name": "Wrong Term Cat",
            "transaction_date": "2027-01-12",
            "total_sen": 500,
        },
        headers=_hdr(),
    )
    assert cross_cat.status_code == 422


def test_f22_distinct_time_repeat_and_colliding_edit_blocked(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    m1 = client.post(
        "/expenses/manual",
        json={
            "request_id": "f22-1215",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "transaction_time": "12:15",
            "total_sen": 750,
        },
        headers=_hdr(),
    )
    assert m1.status_code == 201

    # Unresolved duplicate blocked
    assert client.post(
        "/expenses/manual",
        json={
            "request_id": "f22-unres",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "transaction_time": "18:40",
            "total_sen": 750,
        },
        headers=_hdr(),
    ).status_code == 409

    # Verified distinct time + reason succeeds
    m2 = client.post(
        "/expenses/manual",
        json={
            "request_id": "f22-1840-ok",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "transaction_time": "18:40",
            "total_sen": 750,
            "allow_duplicate_resolution": True,
            "duplicate_resolution_reason": "Separate dinner",
        },
        headers=_hdr(),
    )
    assert m2.status_code == 201

    # Reusing the same 18:40 time collides!
    m3 = client.post(
        "/expenses/manual",
        json={
            "request_id": "f22-1840-reuse",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "transaction_time": "18:40",
            "total_sen": 750,
            "allow_duplicate_resolution": True,
            "duplicate_resolution_reason": "Trying duplicate time",
        },
        headers=_hdr(),
    )
    assert m3.status_code == 409

    # Editing another expense into colliding merchant/date/amount without resolution is blocked
    other = client.post(
        "/expenses/manual",
        json={
            "request_id": "f22-other",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Other Stall",
            "transaction_date": "2026-10-28",
            "total_sen": 900,
        },
        headers=_hdr(),
    ).get_json()
    collide_edit = client.post(
        f"/expenses/{other['transaction_id']}/edit",
        json={
            "request_id": "f22-collide-edit",
            "expected_revision": 1,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "total_sen": 750,
        },
        headers=_hdr(),
    )
    assert collide_edit.status_code == 409

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        total_cafe = conn.execute(
            "SELECT SUM(total_sen) FROM expense_transaction WHERE merchant_name = 'Campus Café'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert total_cafe == 1500


def test_f24_responsive_ui_structure_and_draft_save(seeded_env):
    client = seeded_env["client"]
    scan = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_png_bytes(text="RESP")), "resp.png")},
        headers=_hdr(),
        content_type="multipart/form-data",
    )
    rid = scan.get_json()["receipt_id"]

    # Draft save persists across reload (simulating resize / drawer toggle)
    upd = client.post(
        f"/receipts/{rid}/draft",
        json={
            "draft_revision": 1,
            "merchant_name": "Draft Saved Cafe",
            "transaction_date": "2026-10-28",
            "total_rm": "19.90",
            "category_id": seeded_env["cats"]["Food"],
        },
        headers=_hdr(),
    )
    assert upd.status_code == 200
    html = client.get(f"/receipts/{rid}/review").get_data(as_text=True)
    assert "Draft Saved Cafe" in html
    assert "data-open-viewer" in html
    assert "receipt-viewer-pane" in html
    assert "bottom-nav" in html
    assert "sidebar" in html
    assert "Enter manually" in html
