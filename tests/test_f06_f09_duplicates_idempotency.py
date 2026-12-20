"""Acceptance tests F6-F9: exact file dedup, cross-method detection, distinct refs, idempotency."""
from __future__ import annotations

import io
from pathlib import Path

from db.connection import connect_db
from services.budget import get_semester_dashboard
from tests.conftest import make_png_bytes

EXISTING_DUP_10 = Path(r"E:\Project\antigravity\Pocket Ledger - AI\Pocket Ledger - AI\images\input(10) invalid.jpg")
EXISTING_DUP_12 = Path(r"E:\Project\antigravity\Pocket Ledger - AI\Pocket Ledger - AI\images\input(12) invalid.jpg")


def _hdr():
    return {"Accept": "application/json"}


def test_f6_identical_file_reopens_existing_expense(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    if EXISTING_DUP_10.exists() and EXISTING_DUP_12.exists():
        first_bytes = EXISTING_DUP_10.read_bytes()
        second_bytes = EXISTING_DUP_12.read_bytes()
    else:
        first_bytes = make_png_bytes(text="DUP-FILE")
        second_bytes = first_bytes

    s1 = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(first_bytes), "first.jpg")},
        headers=_hdr(),
        content_type="multipart/form-data",
    )
    rid = s1.get_json()["receipt_id"]
    rev = s1.get_json()["draft_revision"]

    c1 = client.post(
        f"/receipts/{rid}/confirm",
        json={
            "request_id": "f6-confirm-1",
            "draft_revision": rev,
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "total_rm": "28.50",
            "total_only_confirmed": True,
        },
        headers=_hdr(),
    )
    assert c1.status_code == 201
    tx_id = c1.get_json()["transaction_id"]

    s2 = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(second_bytes), "second.jpg")},
        headers=_hdr(),
        content_type="multipart/form-data",
    )
    assert s2.status_code == 200
    body = s2.get_json()
    assert body["status"] == "already_confirmed"
    assert body["expense"]["transaction_id"] == tx_id

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        assert conn.execute("SELECT COUNT(*) FROM receipt_document").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM expense_transaction WHERE receipt_id IS NOT NULL").fetchone()[0] == 1
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 92150


def test_f7_cross_method_duplicate_flagged(seeded_env):
    client = seeded_env["client"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    s1 = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_png_bytes(text="ORIG-PHOTO")), "a.png")},
        headers=_hdr(),
        content_type="multipart/form-data",
    )
    rid = s1.get_json()["receipt_id"]
    assert client.post(
        f"/receipts/{rid}/confirm",
        json={
            "request_id": "f7-scan-1",
            "draft_revision": 1,
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "total_rm": "28.50",
            "total_only_confirmed": True,
        },
        headers=_hdr(),
    ).status_code == 201

    # Different image bytes OR manual entry matching canonical merchant/date/amount -> 409
    manual_dup = client.post(
        "/expenses/manual",
        json={
            "request_id": "f7-manual-dup",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "  campus   café ".replace("é", "é"),  # NFKC normalized
            "transaction_date": "2026-10-28",
            "total_sen": 2850,
        },
        headers=_hdr(),
    )
    assert manual_dup.status_code == 409
    assert manual_dup.get_json()["code"] == "possible_duplicate"


def test_f8_distinct_references_allow_two_same_amount_meals(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    first = client.post(
        "/expenses/manual",
        json={
            "request_id": "f8-meal-1",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Mahallah Stall",
            "transaction_date": "2026-10-28",
            "total_sen": 750,
            "invoice_id": "REF-101",
        },
        headers=_hdr(),
    )
    assert first.status_code == 201

    blocked = client.post(
        "/expenses/manual",
        json={
            "request_id": "f8-meal-2-block",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Mahallah Stall",
            "transaction_date": "2026-10-28",
            "total_sen": 750,
            "invoice_id": "REF-202",
        },
        headers=_hdr(),
    )
    assert blocked.status_code == 409

    # Same invoice reference cannot be overridden even with a reason.
    same_inv = client.post(
        "/expenses/manual",
        json={
            "request_id": "f8-meal-2-same-inv",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Mahallah Stall",
            "transaction_date": "2026-10-28",
            "total_sen": 750,
            "invoice_id": "REF-101",
            "allow_duplicate_resolution": True,
            "duplicate_resolution_reason": "Trying same invoice",
        },
        headers=_hdr(),
    )
    assert same_inv.status_code == 409

    allowed = client.post(
        "/expenses/manual",
        json={
            "request_id": "f8-meal-2-ok",
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Mahallah Stall",
            "transaction_date": "2026-10-28",
            "total_sen": 750,
            "invoice_id": "REF-202",
            "allow_duplicate_resolution": True,
            "duplicate_resolution_reason": "Second separate meal with different receipt ref",
        },
        headers=_hdr(),
    )
    assert allowed.status_code == 201

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 95000 - 1500


def test_f9_idempotent_retry_produces_single_debit(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    payload = {
        "request_id": "f9-same-req-id",
        "semester_id": sid,
        "category_id": food_id,
        "merchant_name": "Retry Bistro",
        "transaction_date": "2026-10-28",
        "total_sen": 1200,
    }
    r1 = client.post("/expenses/manual", json=payload, headers=_hdr())
    r2 = client.post("/expenses/manual", json=payload, headers=_hdr())
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.get_json()["transaction_id"] == r2.get_json()["transaction_id"]

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 95000 - 1200
