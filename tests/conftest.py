"""Shared pytest fixtures for PocketLedger AI F1-F22 & F24 tests."""
from __future__ import annotations

import io
from pathlib import Path

import fitz  # PyMuPDF
import pytest
from PIL import Image, ImageDraw

from app import create_app
from db.connection import connect_db
from services.demo_seed import DEMO_AS_OF_DATE, seed_week4_demo
from services.semesters import get_categories


def make_png_bytes(width: int = 360, height: int = 240, text: str = "RECEIPT", color=(255, 255, 255)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, width - 12, height - 12], outline=(30, 30, 30), width=2)
    draw.text((28, 36), text, fill=(10, 10, 10))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_jpeg_bytes(width: int = 360, height: int = 240, text: str = "RECEIPT", quality: int = 92) -> bytes:
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, width - 12, height - 12], outline=(20, 20, 20), width=2)
    draw.text((28, 36), text, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def make_multipage_pdf_bytes(page_texts: list[str]) -> bytes:
    doc = fitz.open()
    for text in page_texts:
        page = doc.new_page(width=420, height=320)
        y = 48
        for line in text.splitlines():
            page.insert_text((36, y), line, fontsize=13)
            y += 22
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def receipt_boxes(lines: list[str], *, score: float = 0.96, start_y: int = 30, line_h: int = 28):
    """Build synthetic RapidOCR-style (quad, text, score) tuples in reading order."""
    out = []
    for idx, line in enumerate(lines):
        y0 = start_y + idx * line_h
        y1 = y0 + 20
        quad = [[20, y0], [380, y0], [380, y1], [20, y1]]
        out.append((quad, line, score))
    return out


@pytest.fixture()
def app_factory(tmp_path: Path):
    """Create isolated Flask app instances sharing a configurable instance directory."""
    def _make(instance_dir: Path | None = None, ocr_runner=None, csrf_enabled: bool = False):
        target_dir = instance_dir or (tmp_path / "instance")
        cfg = {
            "TESTING": True,
            "INSTANCE_DIR": target_dir,
            "DATABASE_PATH": target_dir / "pocketledger.sqlite3",
            "RECEIPTS_DIR": target_dir / "receipts",
            "PREVIEWS_DIR": target_dir / "previews",
            "CSRF_ENABLED": csrf_enabled,
            "OCR_RUNNER": ocr_runner,
        }
        return create_app(cfg)
    return _make


@pytest.fixture()
def seeded_env(app_factory):
    """Provide an isolated app + client + seeded Week 4 IIUM fixture."""
    default_runner = lambda imgs: [
        receipt_boxes(
            [
                "CAMPUS CAFE SDN BHD",
                "INV-2026-88",
                "Date: 28/10/2026",
                "1x Nasi Lemak 12.50",
                "1x Ayam Goreng 16.00",
                "Subtotal 28.50",
                "TOTAL 28.50",
            ]
        )
        for _ in imgs
    ]
    flask_app = app_factory(ocr_runner=default_runner)
    conn = connect_db(flask_app.config["DATABASE_PATH"])
    try:
        info = seed_week4_demo(conn)
        cats = {c["category_name"]: c["category_id"] for c in get_categories(conn, info["semester_id"])}
    finally:
        conn.close()
    return {
        "app": flask_app,
        "client": flask_app.test_client(),
        "semester_id": info["semester_id"],
        "cats": cats,
        "as_of": DEMO_AS_OF_DATE,
    }
