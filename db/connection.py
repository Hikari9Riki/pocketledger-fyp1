"""SQLite connection management, transactions, migrations, and backup/restore."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from flask import current_app, g

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def connect_db(db_path: Path | str) -> sqlite3.Connection:
    """Open a SQLite connection configured for explicit BEGIN IMMEDIATE transactions."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def immediate_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run a block inside an explicit SQLite BEGIN IMMEDIATE transaction."""
    if conn.in_transaction:
        # Support nested composition safely using a savepoint.
        sp_name = "sp_pl_nested"
        conn.execute(f"SAVEPOINT {sp_name};")
        try:
            yield conn
        except Exception:
            conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
            conn.execute(f"RELEASE SAVEPOINT {sp_name};")
            raise
        else:
            conn.execute(f"RELEASE SAVEPOINT {sp_name};")
        return

    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK;")
        raise
    else:
        conn.execute("COMMIT;")


def payload_digest(payload: dict[str, Any]) -> str:
    """Produce a deterministic SHA-256 hash of a request payload dict."""
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_operation(
    conn: sqlite3.Connection, operation_scope: str, request_id: str
) -> tuple[str, dict[str, Any]] | None:
    """Return (payload_hash, result_dict) if this request_id was already recorded."""
    row = conn.execute(
        "SELECT payload_hash, result_json FROM operation_log WHERE operation_scope = ? AND request_id = ?",
        (operation_scope, request_id),
    ).fetchone()
    if row is None:
        return None
    return row["payload_hash"], json.loads(row["result_json"])


def record_operation(
    conn: sqlite3.Connection,
    operation_scope: str,
    request_id: str,
    payload_hash: str,
    result: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO operation_log (operation_scope, request_id, payload_hash, result_json)
        VALUES (?, ?, ?, ?)
        """,
        (
            operation_scope,
            request_id,
            payload_hash,
            json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        ),
    )


def apply_migrations(db_path: Path | str) -> list[str]:
    """Apply ordered SQL migration files idempotently."""
    conn = connect_db(db_path)
    applied_now: list[str] = []
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                filename TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        existing = {
            row["filename"]
            for row in conn.execute("SELECT filename FROM schema_migrations").fetchall()
        }
        for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if sql_file.name in existing:
                continue
            sql_text = sql_file.read_text(encoding="utf-8")
            with immediate_transaction(conn):
                for statement in _split_sql_statements(sql_text):
                    conn.execute(statement)
                conn.execute(
                    "INSERT INTO schema_migrations (filename) VALUES (?)",
                    (sql_file.name,),
                )
            applied_now.append(sql_file.name)
    finally:
        conn.close()
    return applied_now


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split SQL text into individual statements while ignoring comments/blanks."""
    statements: list[str] = []
    buf: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        buf.append(line)
        joined = "\n".join(buf)
        if sqlite3.complete_statement(joined):
            cleaned = joined.strip()
            if cleaned and cleaned != ";":
                statements.append(cleaned)
            buf = []
    leftover = "\n".join(buf).strip()
    if leftover:
        statements.append(leftover)
    return statements


def init_db(config_map: dict[str, Any]) -> None:
    """Ensure instance directories exist and schema migrations are applied."""
    Path(config_map["INSTANCE_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(config_map["RECEIPTS_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(config_map["PREVIEWS_DIR"]).mkdir(parents=True, exist_ok=True)
    apply_migrations(config_map["DATABASE_PATH"])


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect_db(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc: BaseException | None = None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def backup_instance(instance_dir: Path | str, backup_dir: Path | str) -> Path:
    """Create a consistent SQLite backup plus receipt and preview files."""
    src = Path(instance_dir).resolve()
    dst = Path(backup_dir).resolve()
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)

    src_db = src / "pocketledger.sqlite3"
    dst_db = dst / "pocketledger.sqlite3"
    if src_db.exists():
        src_conn = connect_db(src_db)
        dst_conn = connect_db(dst_db)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

    for folder in ("receipts", "previews"):
        src_sub = src / folder
        if src_sub.exists():
            shutil.copytree(src_sub, dst / folder)
    return dst


def restore_instance(backup_dir: Path | str, target_instance_dir: Path | str) -> Path:
    """Restore a backup into target_instance_dir."""
    src = Path(backup_dir).resolve()
    dst = Path(target_instance_dir).resolve()
    dst.mkdir(parents=True, exist_ok=True)

    src_db = src / "pocketledger.sqlite3"
    dst_db = dst / "pocketledger.sqlite3"
    if not src_db.exists():
        raise FileNotFoundError(f"Backup database missing at {src_db}")

    src_conn = connect_db(src_db)
    dst_conn = connect_db(dst_db)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    for folder in ("receipts", "previews"):
        src_sub = src / folder
        dst_sub = dst / folder
        if dst_sub.exists():
            shutil.rmtree(dst_sub)
        if src_sub.exists():
            shutil.copytree(src_sub, dst_sub)
        else:
            dst_sub.mkdir(parents=True, exist_ok=True)
    return dst
