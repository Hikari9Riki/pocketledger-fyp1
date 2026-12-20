"""Shared typed domain exceptions mapped cleanly to HTTP responses."""
from __future__ import annotations

from typing import Any


class PocketLedgerError(Exception):
    """Base domain exception."""

    status_code: int = 400
    code: str = "error"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message}


class ValidationError(PocketLedgerError):
    status_code = 422
    code = "validation_error"

    def __init__(
        self,
        message: str = "Please correct the highlighted fields.",
        *,
        field_errors: dict[str, str] | None = None,
        field: str | None = None,
    ):
        super().__init__(message)
        errors = dict(field_errors or {})
        if field and field not in errors:
            errors[field] = message
        self.field_errors = errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "field_errors": self.field_errors,
        }


class ConflictError(PocketLedgerError):
    status_code = 409
    code = "conflict"

    def __init__(
        self,
        message: str,
        *,
        code: str = "conflict",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message, code=code, status_code=409)
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        out = {"code": self.code, "message": self.message}
        out.update(self.details)
        return out


class DuplicateConflictError(ConflictError):
    def __init__(
        self,
        message: str,
        *,
        candidates: list[dict[str, Any]],
        match_type: str = "merchant_date_amount",
        field_errors: dict[str, str] | None = None,
    ):
        details: dict[str, Any] = {
            "match": match_type,
            "candidates": candidates,
        }
        if candidates:
            details["existing_transaction_id"] = candidates[0]["transaction_id"]
        if field_errors:
            details["field_errors"] = field_errors
        super().__init__(message, code="possible_duplicate", details=details)
        self.candidates = candidates
        self.match_type = match_type
        self.field_errors = field_errors or {}


class DocumentError(PocketLedgerError):
    def __init__(self, message: str, *, code: str = "invalid_document", status_code: int = 422):
        super().__init__(message, code=code, status_code=status_code)


class OcrUnavailableError(PocketLedgerError):
    status_code = 503
    code = "ocr_unavailable"


class NotFoundError(PocketLedgerError):
    status_code = 404
    code = "not_found"
