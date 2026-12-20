"""Offline RapidOCR engine initialization and multi-page spatial box extraction."""
from __future__ import annotations

import re
import threading
from typing import Any, Callable

import numpy as np

from services.errors import OcrUnavailableError
from services.preprocessing import PreparedDocument

_ENGINE_LOCK = threading.Lock()
_INFER_LOCK = threading.Lock()
_ENGINE = None


def _get_engine():
    """Lazily initialize and reuse a single CPU RapidOCR engine per process."""
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is None:
            try:
                from rapidocr import RapidOCR

                _ENGINE = RapidOCR(
                    params={
                        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
                        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                    }
                )
            except Exception as exc:
                raise OcrUnavailableError(
                    f"Local RapidOCR engine could not be initialized: {exc}"
                ) from exc
    return _ENGINE


def rows_from_boxes(boxes: list[tuple[Any, str, float]]) -> list[dict[str, Any]]:
    """Group OCR polygons into horizontal rows preserving estimated token coordinates."""
    groups: list[tuple[float, float, list[dict[str, Any]]]] = []
    regions = []
    for quad, phrase, score in boxes:
        if not phrase or not str(phrase).strip():
            continue
        points = np.array(quad, dtype=float)
        x, y = points.min(axis=0)
        right, bottom = points.max(axis=0)
        regions.append(((y + bottom) / 2.0, x, y, right, bottom, str(phrase), float(score)))
    for mid, x, y, right, bottom, phrase, score in sorted(regions, key=lambda r: (r[0], r[1])):
        height = max(1.0, bottom - y)
        if not groups or abs(mid - groups[-1][0]) > 0.52 * min(height, groups[-1][1]):
            groups.append((mid, height, []))
        for m in re.finditer(r"\S+", phrase):
            start = x + (right - x) * m.start() / len(phrase)
            end = x + (right - x) * m.end() / len(phrase)
            groups[-1][2].append(
                {
                    "text": m[0],
                    "left": float(start),
                    "right": float(end),
                    "top": float(y),
                    "bottom": float(bottom),
                    "height": float(height),
                    "width": float(end - start),
                    "conf": 100.0 * score,
                }
            )
    rows: list[dict[str, Any]] = []
    for _, _, words in groups:
        words.sort(key=lambda word: word["left"])
        rows.append(
            {
                "words": words,
                "text": " ".join(w["text"] for w in words),
                "mean_conf": float(np.mean([w["conf"] for w in words])),
            }
        )
    return rows


def run_ocr_on_document(
    document: PreparedDocument,
    *,
    ocr_runner: Callable[[list[np.ndarray]], list[list[tuple[Any, str, float]]]] | None = None,
) -> dict[str, Any]:
    """Run OCR across prepared pages in reading order and return boxes + combined rows."""
    images = [page.enhanced_gray for page in document.pages]
    if ocr_runner is not None:
        per_page_boxes = ocr_runner(images)
    else:
        engine = _get_engine()
        per_page_boxes = []
        with _INFER_LOCK:
            for img in images:
                try:
                    result = engine(img)
                except Exception as exc:
                    raise OcrUnavailableError(
                        f"Local OCR processing failed: {exc}"
                    ) from exc
                if result.boxes is None:
                    per_page_boxes.append([])
                else:
                    per_page_boxes.append(
                        list(zip(result.boxes, result.txts, result.scores, strict=True))
                    )

    normalized_boxes: list[dict[str, Any]] = []
    combined_rows: list[dict[str, Any]] = []
    all_scores: list[float] = []

    for page_idx, boxes in enumerate(per_page_boxes, start=1):
        page_rows = rows_from_boxes(boxes)
        for row in page_rows:
            row["page"] = page_idx
            combined_rows.append(row)
        for quad, text, score in boxes:
            sc = float(score)
            all_scores.append(sc)
            poly = [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in np.array(quad)]
            normalized_boxes.append(
                {
                    "page": page_idx,
                    "text": str(text),
                    "polygon": poly,
                    "confidence": round(sc, 4),
                }
            )

    return {
        "boxes": normalized_boxes,
        "rows": combined_rows,
        "scores": all_scores,
        "page_count": len(document.pages),
    }
