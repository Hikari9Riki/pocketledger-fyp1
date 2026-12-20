"""Application configuration for PocketLedger AI FYP1 Flask prototype."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_or_create_secret_key(instance_dir: Path) -> str:
    env_key = os.environ.get("POCKETLEDGER_SECRET_KEY")
    if env_key:
        return env_key
    instance_dir.mkdir(parents=True, exist_ok=True)
    key_path = instance_dir / ".secret_key"
    if key_path.exists():
        stored = key_path.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_hex(32)
    key_path.write_text(generated, encoding="utf-8")
    return generated


class Config:
    """Default local configuration with offline-safe limits."""

    INSTANCE_DIR: Path = Path(
        os.environ.get("POCKETLEDGER_INSTANCE_DIR", str(BASE_DIR / "instance"))
    )
    DATABASE_PATH: Path | None = None
    RECEIPTS_DIR: Path | None = None
    PREVIEWS_DIR: Path | None = None
    SECRET_KEY: str | None = None

    CSRF_ENABLED: bool = True
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"

    MAX_CONTENT_LENGTH: int = 16 * 1024 * 1024  # 16 MiB
    MAX_IMAGE_PIXELS: int = 25_000_000  # 25 MP
    MAX_PDF_PAGES: int = 5
    PDF_RENDER_DPI: int = 200

    BLUR_THRESHOLD: float = 60.0
    MIN_BOX_CONFIDENCE: float = 0.65
    AGGREGATE_CONFIDENCE_THRESHOLD: float = 0.80

    OCR_RUNNER = None  # Optional test hook: callable(list[np.ndarray]) -> list[list[tuple]]

    @classmethod
    def resolve_paths(cls, config_map: dict) -> None:
        instance_dir = Path(config_map["INSTANCE_DIR"]).resolve()
        config_map["INSTANCE_DIR"] = instance_dir
        config_map["DATABASE_PATH"] = Path(
            config_map.get("DATABASE_PATH") or (instance_dir / "pocketledger.sqlite3")
        ).resolve()
        config_map["RECEIPTS_DIR"] = Path(
            config_map.get("RECEIPTS_DIR") or (instance_dir / "receipts")
        ).resolve()
        config_map["PREVIEWS_DIR"] = Path(
            config_map.get("PREVIEWS_DIR") or (instance_dir / "previews")
        ).resolve()
        if not config_map.get("SECRET_KEY"):
            config_map["SECRET_KEY"] = _load_or_create_secret_key(instance_dir)
