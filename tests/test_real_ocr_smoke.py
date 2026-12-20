"""Real offline RapidOCR + PyMuPDF smoke test on synthesized receipt and 2-page PDF."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from tests.conftest import make_multipage_pdf_bytes


def _synthesize_clean_receipt_png() -> bytes:
    img = Image.new("RGB", (520, 420), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in (
        "arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            font = ImageFont.truetype(candidate, 22)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default(size=22)
    lines = [
        "CAMPUS CAFE SDN BHD",
        "INVOICE NO: INV-991",
        "DATE: 28/10/2026",
        "----------------------------",
        "NASI LEMAK             12.50",
        "AYAM GORENG            16.00",
        "----------------------------",
        "SUBTOTAL               28.50",
        "TOTAL                  28.50",
    ]
    y = 30
    for line in lines:
        draw.text((32, y), line, fill=(0, 0, 0), font=font)
        y += 38
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_real_offline_rapidocr_png_and_pdf(app_factory, tmp_path: Path):
    # ocr_runner=None forces real local RapidOCR + ONNX Runtime CPU engine!
    flask_app = app_factory(instance_dir=tmp_path / "real_ocr_inst", ocr_runner=None)
    client = flask_app.test_client()

    png_bytes = _synthesize_clean_receipt_png()
    resp_png = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(png_bytes), "clean_receipt.png")},
        headers={"Accept": "application/json"},
        content_type="multipart/form-data",
    )
    assert resp_png.status_code == 201
    data_png = resp_png.get_json()
    assert data_png["draft"]["ocr_stats"]["box_count"] >= 4
    joined_png = " ".join(data_png["draft"]["raw_rows"]).upper()
    assert "28.50" in joined_png or data_png["draft"]["summary"]["total_sen"] == 2850

    pdf_bytes = make_multipage_pdf_bytes(
        [
            "KEDAI BUKU TEST\nINV-PDF-77\nDATE: 28/10/2026\nNOTEBOOK 10.00",
            "PEN SET 18.50\nSUBTOTAL 28.50\nTOTAL 28.50",
        ]
    )
    resp_pdf = client.post(
        "/receipts/scan",
        data={"receipt": (io.BytesIO(pdf_bytes), "multi.pdf")},
        headers={"Accept": "application/json"},
        content_type="multipart/form-data",
    )
    assert resp_pdf.status_code == 201
    data_pdf = resp_pdf.get_json()
    assert data_pdf["page_count"] == 2
    assert data_pdf["draft"]["ocr_stats"]["box_count"] >= 4
    joined_pdf = " ".join(data_pdf["draft"]["raw_rows"]).upper()
    assert "28.50" in joined_pdf
