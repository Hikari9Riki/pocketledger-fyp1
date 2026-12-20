"""Local image and PDF decoding, validation, OpenCV preprocessing, and preview encoding."""
from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from services.errors import DocumentError

PNG_SIG = b"\x89PNG\r\n\x1a\n"
JPEG_SIG = b"\xff\xd8\xff"
PDF_SIG = b"%PDF-"


@dataclass
class PreparedPage:
    page_number: int
    original_bgr: np.ndarray
    enhanced_gray: np.ndarray
    dewarped_bgr: np.ndarray | None
    blur_score: float
    warped: bool
    original_png: bytes
    enhanced_png: bytes


@dataclass
class PreparedDocument:
    media_type: str
    extension: str
    pages: list[PreparedPage]

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def min_blur_score(self) -> float:
        return min((p.blur_score for p in self.pages), default=0.0)

    @property
    def any_warped(self) -> bool:
        return any(p.warped for p in self.pages)


def detect_media_type(raw_bytes: bytes) -> tuple[str, str]:
    """Identify supported document type from content magic bytes."""
    if raw_bytes.startswith(PDF_SIG):
        return "application/pdf", ".pdf"
    if raw_bytes.startswith(PNG_SIG):
        return "image/png", ".png"
    if raw_bytes.startswith(JPEG_SIG):
        return "image/jpeg", ".jpg"
    raise DocumentError(
        "Unsupported file type. Upload a JPG, PNG, or PDF receipt.",
        code="unsupported_type",
        status_code=422,
    )


def prepare_with_stages(image: np.ndarray) -> dict[str, Any]:
    """Assess blur, optionally perspective-dewarp, and apply soft 50:50 CLAHE blend."""
    original = image
    h, w = image.shape[:2]
    scale = min(1.0, 1200.0 / max(h, w))
    small = cv2.resize(
        cv2.cvtColor(image, cv2.COLOR_BGR2GRAY),
        None,
        fx=scale,
        fy=scale,
        interpolation=cv2.INTER_AREA,
    )
    blur = float(cv2.Laplacian(small, cv2.CV_64F).var())
    edges = cv2.Canny(cv2.GaussianBlur(small, (5, 5), 0), 35, 100)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    warped = False
    dewarped = None
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:1]:
        quad = cv2.approxPolyDP(c, 0.015 * cv2.arcLength(c, True), True)
        if len(quad) != 4 or not cv2.isContourConvex(quad):
            continue
        area = cv2.contourArea(quad)
        if area < 0.64 * small.size or abs(cv2.contourArea(c) / area - 1) > 0.015:
            continue
        pts = quad[:, 0].astype("float32") / scale
        if np.any(pts < 4) or np.any(pts[:, 0] > w - 5) or np.any(pts[:, 1] > h - 5):
            continue
        sums, diffs = pts.sum(axis=1), pts[:, 0] - pts[:, 1]
        ids = [sums.argmin(), diffs.argmax(), sums.argmax(), diffs.argmin()]
        if len(set(ids)) != 4:
            continue
        pts = pts[ids]
        widths = np.linalg.norm(pts[[0, 3]] - pts[[1, 2]], axis=1)
        heights = np.linalg.norm(pts[[0, 1]] - pts[[3, 2]], axis=1)
        if min(widths) / max(widths) < 0.8 or min(heights) / max(heights) < 0.8:
            continue
        a, b = int(max(widths)), int(max(heights))
        dst = np.float32([[0, 0], [a - 1, 0], [a - 1, b - 1], [0, b - 1]])
        image = cv2.warpPerspective(image, cv2.getPerspectiveTransform(pts, dst), (a, b))
        dewarped = image
        warped = True
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    enhanced = cv2.createCLAHE(1.5, (8, 8)).apply(gray)
    blended = cv2.addWeighted(gray, 0.5, enhanced, 0.5, 0)
    return {
        "original": original,
        "dewarped": dewarped,
        "enhanced": blended,
        "blur": blur,
        "warped": warped,
    }


def _encode_preview_png(image: np.ndarray, max_dim: int = 1600) -> bytes:
    """Encode an OpenCV BGR or grayscale image to a reasonably sized PNG preview."""
    h, w = image.shape[:2]
    if max(h, w) > max_dim:
        scale = max_dim / float(max(h, w))
        image = cv2.resize(
            image,
            (max(1, int(w * scale)), max(1, int(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise DocumentError("Failed to generate preview image.", code="preview_error", status_code=500)
    return encoded.tobytes()


def _decode_image_bytes(raw_bytes: bytes, max_pixels: int) -> np.ndarray:
    """Decode JPG/PNG bytes safely with EXIF orientation and pixel-limit check."""
    old_max = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            w, h = img.size
            if w <= 0 or h <= 0:
                raise DocumentError("Image dimensions are invalid.", code="corrupt_image")
            if w * h > max_pixels:
                raise DocumentError(
                    "Image resolution exceeds the local processing limit (25 megapixels).",
                    code="image_too_large",
                    status_code=413,
                )
            transposed = ImageOps.exif_transpose(img)
            rgb = transposed.convert("RGB")
            arr = np.asarray(rgb, dtype=np.uint8)
            return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    except Image.DecompressionBombError:
        raise DocumentError(
            "Image resolution exceeds the local processing limit (25 megapixels).",
            code="image_too_large",
            status_code=413,
        ) from None
    except (UnidentifiedImageError, OSError, ValueError):
        raise DocumentError(
            "The uploaded image could not be read. Try another photo or enter the expense manually.",
            code="corrupt_image",
            status_code=422,
        ) from None
    finally:
        Image.MAX_IMAGE_PIXELS = old_max


def _decode_pdf_bytes(raw_bytes: bytes, max_pages: int, max_pixels: int, target_dpi: int) -> list[np.ndarray]:
    """Rasterize validated PDF pages in order using PyMuPDF."""
    try:
        import fitz  # PyMuPDF
    except ImportError:
        raise DocumentError(
            "PDF rendering library is unavailable on this laptop.",
            code="pdf_unavailable",
            status_code=503,
        ) from None

    try:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception:
        raise DocumentError(
            "The PDF file is damaged or unreadable. Try another file or enter the expense manually.",
            code="corrupt_pdf",
            status_code=422,
        ) from None

    try:
        if doc.is_encrypted:
            raise DocumentError(
                "Password-protected PDFs cannot be scanned. Remove the password or upload a screenshot.",
                code="encrypted_pdf",
                status_code=422,
            )
        if doc.page_count < 1:
            raise DocumentError("The PDF has no pages.", code="empty_pdf", status_code=422)
        if doc.page_count > max_pages:
            raise DocumentError(
                f"This PDF has {doc.page_count} pages. Upload a receipt PDF with at most {max_pages} pages.",
                code="too_many_pages",
                status_code=422,
            )

        rendered: list[np.ndarray] = []
        for page in doc:
            rect = page.rect
            scale = target_dpi / 72.0
            est_w = max(1.0, rect.width * scale)
            est_h = max(1.0, rect.height * scale)
            if est_w * est_h > max_pixels:
                clamp = (max_pixels / (est_w * est_h)) ** 0.5
                scale *= clamp
            matrix = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            rendered.append(bgr)
        return rendered
    except DocumentError:
        raise
    except Exception:
        raise DocumentError(
            "The PDF could not be rasterized. Try another file or enter manually.",
            code="corrupt_pdf",
            status_code=422,
        ) from None
    finally:
        doc.close()


def decode_and_prepare_document(raw_bytes: bytes, config: dict[str, Any]) -> PreparedDocument:
    """Validate uploaded bytes, decode image/PDF pages, and generate preprocessed views."""
    if not raw_bytes:
        raise DocumentError("Select a receipt image or PDF before scanning.", code="empty_file", status_code=422)

    max_bytes = int(config.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024))
    if len(raw_bytes) > max_bytes:
        raise DocumentError(
            f"File exceeds the {max_bytes // (1024 * 1024)} MiB upload limit.",
            code="file_too_large",
            status_code=413,
        )

    max_pixels = int(config.get("MAX_IMAGE_PIXELS", 25_000_000))
    max_pages = int(config.get("MAX_PDF_PAGES", 5))
    target_dpi = int(config.get("PDF_RENDER_DPI", 200))

    media_type, ext = detect_media_type(raw_bytes)
    if media_type == "application/pdf":
        page_images = _decode_pdf_bytes(raw_bytes, max_pages, max_pixels, target_dpi)
    else:
        page_images = [_decode_image_bytes(raw_bytes, max_pixels)]

    pages: list[PreparedPage] = []
    for idx, bgr in enumerate(page_images, start=1):
        stages = prepare_with_stages(bgr)
        pages.append(
            PreparedPage(
                page_number=idx,
                original_bgr=stages["original"],
                enhanced_gray=stages["enhanced"],
                dewarped_bgr=stages["dewarped"],
                blur_score=round(float(stages["blur"]), 2),
                warped=bool(stages["warped"]),
                original_png=_encode_preview_png(stages["original"]),
                enhanced_png=_encode_preview_png(stages["enhanced"]),
            )
        )
    return PreparedDocument(media_type=media_type, extension=ext, pages=pages)
