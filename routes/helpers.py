"""Shared route helpers for CSRF, JSON vs HTML negotiation, and active semester selection."""
from __future__ import annotations

import hmac
import secrets
import sqlite3
from typing import Any

from flask import current_app, jsonify, request, session

from services.semesters import list_semesters


def wants_json() -> bool:
    if request.is_json:
        return True
    accept = request.headers.get("Accept", "")
    if "application/json" in accept and "text/html" not in accept:
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return best == "application/json" and (
        request.accept_mimetypes["application/json"] > request.accept_mimetypes["text/html"]
    )


def get_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(24)
        session["_csrf_token"] = token
    return token


def verify_csrf() -> bool:
    if not current_app.config.get("CSRF_ENABLED", True):
        return True
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    expected = session.get("_csrf_token")
    supplied = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token")
    if not expected or not supplied:
        return False
    return hmac.compare_digest(expected, supplied)


def get_request_data() -> dict[str, Any]:
    if request.is_json:
        data = request.get_json(silent=True)
        return dict(data) if isinstance(data, dict) else {}
    return dict(request.form)


def resolve_active_semester(
    conn: sqlite3.Connection, requested_id: Any = None
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    semesters = list_semesters(conn)
    if not semesters:
        return [], None
    if requested_id not in (None, ""):
        try:
            target_id = int(requested_id)
            for s in semesters:
                if int(s["semester_id"]) == target_id:
                    return semesters, s
        except (TypeError, ValueError):
            pass
    # Prefer most recent open semester, else latest semester.
    for s in semesters:
        if s["status"] == "open":
            return semesters, s
    return semesters, semesters[0]


def new_request_id(prefix: str = "req") -> str:
    return f"{prefix}-{secrets.token_hex(8)}"


def json_error(err_dict: dict[str, Any], status_code: int):
    return jsonify(err_dict), status_code


def parse_optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
