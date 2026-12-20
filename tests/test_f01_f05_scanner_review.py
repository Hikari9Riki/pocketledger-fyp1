"""Acceptance tests F1-F5: offline scanning, PDFs, validation, blur handling, and confirmed review."""
from __future__ import annotations

import io

from db.connection import connect_db
from services.budget import get_semester_dashboard
from services.deduplication import transaction_hash
from tests.conftest import make_jpeg_bytes, make_multipage_pdf_bytes, make_png_bytes, receipt_boxes


def _json_headers():
    return {"Accept": "application/json"}


def test_f1_jpg_and_png_create_drafts_without_changing_spending(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]

    jpg_resp = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_jpeg_bytes(text="JPG")), "sample.jpg")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    assert jpg_resp.status_code == 201
    assert jpg_resp.get_json()["status"] == "new_draft"

    png_resp = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_png_bytes(text="PNG")), "sample.png")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    assert png_resp.status_code == 201
    assert png_resp.get_json()["status"] == "new_draft"

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["actual_expenses_sen"] == 35000
    assert dash["available_funds_sen"] == 95000
    assert len(dash["drafts"]) == 2


def test_f2_multipage_pdf_creates_single_draft_with_ordered_pages(app_factory, tmp_path):
    pdf_bytes = make_multipage_pdf_bytes(
        [
            "KEDAI BUKU IIUM\nINV-PDF-02\nDate: 28/10/2026\nNOTEBOOK 10.00",
            "PEN SET 18.50\nSubtotal 28.50\nTOTAL 28.50",
        ]
    )

    def pdf_runner(imgs):
        assert len(imgs) == 2
        return [
            receipt_boxes(["KEDAI BUKU IIUM", "INV-PDF-02", "Date: 28/10/2026", "NOTEBOOK 10.00"]),
            receipt_boxes(["PEN SET 18.50", "Subtotal 28.50", "TOTAL 28.50"]),
        ]

    flask_app = app_factory(instance_dir=tmp_path / "pdf_inst", ocr_runner=pdf_runner)
    client = flask_app.test_client()
    resp = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(pdf_bytes), "two_pages.pdf")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["page_count"] == 2
    assert data["draft"]["summary"]["total_sen"] == 2850
    assert len(data["draft"]["items"]) == 2

    # Both page previews must stream safely.
    for page in (1, 2):
        pv = client.get(f"/receipts/{data['receipt_id']}/preview?variant=original&page={page}")
        assert pv.status_code == 200
        assert pv.mimetype == "image/png"


def test_f3_corrupt_and_oversized_files_rejected_cleanly(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]

    bad_resp = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(b"not-an-image-or-pdf"), "broken.jpg")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    assert bad_resp.status_code == 422

    # Corrupt PNG magic bytes
    bad_png = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"garbage"), "bad.png")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    assert bad_png.status_code == 422

    # Over 16 MiB cap triggers 413
    oversize = b"\xff\xd8\xff" + (b"\x00" * (16 * 1024 * 1024 + 1024))
    big_resp = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(oversize), "huge.jpg")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    assert big_resp.status_code == 413

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
        doc_count = conn.execute("SELECT COUNT(*) FROM receipt_document").fetchone()[0]
    finally:
        conn.close()
    assert doc_count == 0
    assert dash["actual_expenses_sen"] == 35000


def test_f4_blurred_missing_total_leaves_total_blank_and_allows_correction(app_factory, tmp_path):
    from PIL import Image, ImageFilter

    img = Image.new("RGB", (300, 200), (240, 240, 240)).filter(ImageFilter.GaussianBlur(radius=6))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    blur_png = buf.getvalue()
    runner = lambda imgs: [receipt_boxes(["WARUNGblur"], score=0.45)]

    flask_app = app_factory(instance_dir=tmp_path / "blur_inst", ocr_runner=runner)
    client = flask_app.test_client()
    scan = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(blur_png), "blur.png")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    assert scan.status_code == 201
    payload = scan.get_json()
    assert payload["draft"]["summary"]["total_sen"] is None
    assert "blur" in payload["draft"]["audit"]["flags"]
    assert "missing_total" in payload["draft"]["audit"]["flags"]
    assert (
        payload["draft"]["audit"]["field_warnings"]["total_rm"]
        == "Enter the total printed on the receipt."
    )

    # HTML review page must show empty total input and warning text.
    html = client.get(f"/receipts/{payload['receipt_id']}/review").get_data(as_text=True)
    assert "Enter the total printed on the receipt." in html
    assert 'name="total_rm" type="text" inputmode="decimal" placeholder="Enter printed total" required value=""' in html


def test_f5_confirm_corrected_receipt_updates_balance_and_hash(seeded_env):
    client = seeded_env["client"]
    app = seeded_env["app"]
    sid = seeded_env["semester_id"]
    food_id = seeded_env["cats"]["Food"]

    scan = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(make_png_bytes(text="F5")), "lunch.png")},
        headers=_json_headers(),
        content_type="multipart/form-data",
    )
    rid = scan.get_json()["receipt_id"]
    rev = scan.get_json()["draft_revision"]

    cfm = client.post(
        f"/receipts/{rid}/confirm",
        json={
            "request_id": "f5-confirm-001",
            "draft_revision": rev,
            "semester_id": sid,
            "category_id": food_id,
            "merchant_name": "Campus Café",
            "transaction_date": "2026-10-28",
            "total_rm": "28.50",
            "total_only_confirmed": True,
        },
        headers=_json_headers(),
    )
    assert cfm.status_code == 201
    saved = cfm.get_json()
    expected_hash = transaction_hash("Campus Café", "2026-10-28", 2850, "MYR")
    assert saved["duplicate_hash"] == expected_hash

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        dash = get_semester_dashboard(conn, sid, as_of_date=seeded_env["as_of"])
    finally:
        conn.close()
    assert dash["available_funds_sen"] == 92150
    assert dash["actual_expenses_sen"] == 37850
    assert dash["budget_remaining_sen"] == 102150
    food = next(c for c in dash["categories"] if c["category_name"] == "Food")
    assert food["remaining_sen"] == 47150
