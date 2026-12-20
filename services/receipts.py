"""Receipt document ingestion, atomic file storage, draft persistence, and cleanup."""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from db.connection import immediate_transaction
from services.deduplication import compute_file_hash
from services.errors import ConflictError, DocumentError, NotFoundError
from services.money_dates import format_display_date, format_sen_to_rm, utc_now_iso
from services.ocr import run_ocr_on_document
from services.preprocessing import decode_and_prepare_document
from services.receipt_audit import audit_receipt_draft, build_draft_from_ocr


@dataclass
class ScanOutcome:
    kind: str  # "new_draft" | "existing_draft" | "already_confirmed"
    receipt: dict[str, Any]
    expense: dict[str, Any] | None = None


def _atomic_write_bytes(target_path: Path, data: bytes) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, target_path)


def _safe_unlink(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


def get_receipt_record(conn: sqlite3.Connection, receipt_id: int) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM receipt_document WHERE receipt_id = ?", (receipt_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError("Receipt document not found.")
    return _hydrate_receipt(row)


def _hydrate_receipt(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["raw_ocr"] = json.loads(d["raw_ocr_json"]) if d.get("raw_ocr_json") else None
    d["draft"] = json.loads(d["draft_json"]) if d.get("draft_json") else None
    d["confirmed"] = json.loads(d["confirmed_json"]) if d.get("confirmed_json") else None
    return d


def _get_linked_expense(conn: sqlite3.Connection, receipt_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT t.*, c.category_name
        FROM expense_transaction t
        JOIN budget_category c ON c.category_id = t.category_id
        WHERE t.receipt_id = ?
        """,
        (receipt_id,),
    ).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["display_date"] = format_display_date(d["transaction_date"])
    d["display_amount"] = format_sen_to_rm(d["total_sen"])
    return d


def scan_and_stage_receipt(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    *,
    raw_bytes: bytes,
    original_filename: str,
    ocr_runner: Callable | None = None,
) -> ScanOutcome:
    """Validate file, check exact SHA-256 hash, run offline OCR outside DB lock, and stage draft."""
    if not raw_bytes:
        raise DocumentError("Select a JPG, PNG, or PDF receipt file.", code="empty_file", status_code=422)

    max_bytes = int(config.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024))
    if len(raw_bytes) > max_bytes:
        raise DocumentError(
            f"File exceeds the {max_bytes // (1024 * 1024)} MiB upload limit.",
            code="file_too_large",
            status_code=413,
        )

    file_hash = compute_file_hash(raw_bytes)

    # Fast exact-file check avoids re-running OCR and blocks second debit on confirmed files.
    existing = conn.execute(
        "SELECT * FROM receipt_document WHERE file_hash = ?", (file_hash,)
    ).fetchone()
    if existing is not None:
        hydrated = _hydrate_receipt(existing)
        if hydrated["status"] == "confirmed":
            linked = _get_linked_expense(conn, hydrated["receipt_id"])
            return ScanOutcome(kind="already_confirmed", receipt=hydrated, expense=linked)
        if hydrated["status"] == "draft":
            return ScanOutcome(kind="existing_draft", receipt=hydrated)

    # Decode, preprocess, and run OCR strictly outside any database write transaction.
    prepared = decode_and_prepare_document(raw_bytes, config)
    ocr_result = run_ocr_on_document(
        prepared,
        ocr_runner=ocr_runner if ocr_runner is not None else config.get("OCR_RUNNER"),
    )
    draft = build_draft_from_ocr(
        ocr_result,
        blur_score=prepared.min_blur_score,
        warped=prepared.any_warped,
        blur_threshold=float(config.get("BLUR_THRESHOLD", 60.0)),
        min_box_conf=float(config.get("MIN_BOX_CONFIDENCE", 0.65)),
        agg_conf_threshold=float(config.get("AGGREGATE_CONFIDENCE_THRESHOLD", 0.80)),
    )

    public_id = uuid.uuid4().hex
    rel_file = f"{public_id}{prepared.extension}"
    receipts_dir = Path(config["RECEIPTS_DIR"])
    previews_dir = Path(config["PREVIEWS_DIR"])
    written_files: list[Path] = []

    try:
        orig_target = receipts_dir / rel_file
        _atomic_write_bytes(orig_target, raw_bytes)
        written_files.append(orig_target)

        for page in prepared.pages:
            p_orig = previews_dir / f"{public_id}_p{page.page_number}_orig.png"
            p_enh = previews_dir / f"{public_id}_p{page.page_number}_enh.png"
            _atomic_write_bytes(p_orig, page.original_png)
            written_files.append(p_orig)
            _atomic_write_bytes(p_enh, page.enhanced_png)
            written_files.append(p_enh)

        safe_name = os.path.basename(original_filename or f"receipt{prepared.extension}")[:180]
        raw_ocr_payload = {
            "page_count": prepared.page_count,
            "boxes": ocr_result["boxes"],
            "rows": [r.get("text", "") for r in ocr_result["rows"]],
            "ocr_stats": draft["ocr_stats"],
            "blur_score": draft["blur_score"],
            "dewarped": draft["dewarped"],
        }

        with immediate_transaction(conn):
            # Re-check inside write lock to handle concurrent identical uploads safely.
            dup = conn.execute(
                "SELECT * FROM receipt_document WHERE file_hash = ?", (file_hash,)
            ).fetchone()
            if dup is not None:
                for p in written_files:
                    _safe_unlink(p)
                hydrated = _hydrate_receipt(dup)
                if hydrated["status"] == "confirmed":
                    return ScanOutcome(
                        kind="already_confirmed",
                        receipt=hydrated,
                        expense=_get_linked_expense(conn, hydrated["receipt_id"]),
                    )
                return ScanOutcome(kind="existing_draft", receipt=hydrated)

            cur = conn.execute(
                """
                INSERT INTO receipt_document (
                    public_id, file_path, original_filename, media_type, page_count,
                    file_hash, raw_ocr_json, draft_json, confirmed_json,
                    draft_revision, confidence_flag, status, uploaded_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 1, ?, 'draft', ?)
                """,
                (
                    public_id,
                    rel_file,
                    safe_name,
                    prepared.media_type,
                    prepared.page_count,
                    file_hash,
                    json.dumps(raw_ocr_payload, ensure_ascii=False),
                    json.dumps(draft, ensure_ascii=False),
                    int(draft["audit"]["low_confidence_flag"]),
                    utc_now_iso(),
                ),
            )
            receipt_id = int(cur.lastrowid)
            row = conn.execute(
                "SELECT * FROM receipt_document WHERE receipt_id = ?", (receipt_id,)
            ).fetchone()
        return ScanOutcome(kind="new_draft", receipt=_hydrate_receipt(row))
    except Exception:
        for p in written_files:
            _safe_unlink(p)
        raise


def save_draft_edits(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    *,
    receipt_id: int,
    draft_updates: dict[str, Any],
    expected_draft_revision: int,
) -> dict[str, Any]:
    """Persist student edits to an unconfirmed draft with optimistic revision checking."""
    with immediate_transaction(conn):
        row = conn.execute(
            "SELECT * FROM receipt_document WHERE receipt_id = ?", (receipt_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError("Receipt draft not found.")
        if row["status"] != "draft":
            raise ConflictError(
                "This receipt has already been confirmed and can no longer be saved as a draft.",
                code="already_confirmed",
            )
        if int(row["draft_revision"]) != int(expected_draft_revision):
            raise ConflictError(
                "This draft was updated in another tab. Reload to review the latest saved edits.",
                code="stale_draft_revision",
                details={"current_draft_revision": int(row["draft_revision"])},
            )

        current = json.loads(row["draft_json"]) if row["draft_json"] else {}
        current["header"] = draft_updates.get("header", current.get("header", {}))
        current["items"] = draft_updates.get("items", current.get("items", []))
        current["summary"] = draft_updates.get("summary", current.get("summary", {}))
        if "selected_semester_id" in draft_updates:
            current["selected_semester_id"] = draft_updates["selected_semester_id"]
        if "selected_category_id" in draft_updates:
            current["selected_category_id"] = draft_updates["selected_category_id"]
        if "total_only_confirmed" in draft_updates:
            current["total_only_confirmed"] = bool(draft_updates["total_only_confirmed"])
        if "discrepancy_reason" in draft_updates:
            current["discrepancy_reason"] = draft_updates["discrepancy_reason"]
        if "memo" in draft_updates:
            current["memo"] = draft_updates["memo"]

        current["audit"] = audit_receipt_draft(
            current,
            blur_threshold=float(config.get("BLUR_THRESHOLD", 60.0)),
            min_box_conf=float(config.get("MIN_BOX_CONFIDENCE", 0.65)),
            agg_conf_threshold=float(config.get("AGGREGATE_CONFIDENCE_THRESHOLD", 0.80)),
        )

        new_rev = int(row["draft_revision"]) + 1
        conn.execute(
            """
            UPDATE receipt_document
            SET draft_json = ?, draft_revision = ?, confidence_flag = ?
            WHERE receipt_id = ? AND status = 'draft' AND draft_revision = ?
            """,
            (
                json.dumps(current, ensure_ascii=False),
                new_rev,
                int(current["audit"]["low_confidence_flag"]),
                receipt_id,
                expected_draft_revision,
            ),
        )
        updated = conn.execute(
            "SELECT * FROM receipt_document WHERE receipt_id = ?", (receipt_id,)
        ).fetchone()
    return _hydrate_receipt(updated)


def discard_draft(conn: sqlite3.Connection, config: dict[str, Any], *, receipt_id: int) -> None:
    """Delete an unconfirmed draft and its unreferenced files."""
    files_to_remove: list[Path] = []
    with immediate_transaction(conn):
        row = conn.execute(
            "SELECT * FROM receipt_document WHERE receipt_id = ?", (receipt_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError("Receipt draft not found.")
        if row["status"] != "draft":
            raise ConflictError(
                "Confirmed receipts cannot be discarded.",
                code="already_confirmed",
            )
        linked = conn.execute(
            "SELECT 1 FROM expense_transaction WHERE receipt_id = ? LIMIT 1", (receipt_id,)
        ).fetchone()
        if linked is not None:
            raise ConflictError("Receipt is attached to a confirmed expense.", code="receipt_in_use")

        public_id = row["public_id"]
        rel_file = row["file_path"]
        page_count = int(row["page_count"])
        conn.execute("DELETE FROM receipt_document WHERE receipt_id = ?", (receipt_id,))

        receipts_dir = Path(config["RECEIPTS_DIR"])
        previews_dir = Path(config["PREVIEWS_DIR"])
        files_to_remove.append(receipts_dir / rel_file)
        for p_num in range(1, page_count + 1):
            files_to_remove.append(previews_dir / f"{public_id}_p{p_num}_orig.png")
            files_to_remove.append(previews_dir / f"{public_id}_p{p_num}_enh.png")

    for path in files_to_remove:
        _safe_unlink(path)


def resolve_preview_path(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    *,
    receipt_id: int,
    variant: str = "original",
    page: int = 1,
) -> Path:
    """Return a validated, confined local preview PNG path from the DB record."""
    rec = get_receipt_record(conn, receipt_id)
    if page < 1 or page > int(rec["page_count"]):
        raise NotFoundError("Requested receipt page does not exist.")
    suffix = "enh" if variant == "enhanced" else "orig"
    previews_dir = Path(config["PREVIEWS_DIR"]).resolve()
    target = (previews_dir / f"{rec['public_id']}_p{page}_{suffix}.png").resolve()
    if not target.is_relative_to(previews_dir) or not target.exists():
        raise NotFoundError("Preview image is unavailable.")
    return target
