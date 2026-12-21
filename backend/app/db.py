"""SQLite connection handling and schema initialization / migration."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parent / "models" / "schema.sql"
SCHEMA_VERSION = 1

# Future migrations: {target_version: callable(conn)}. Each runs once, in order,
# when the database's PRAGMA user_version is below the target.
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {}


def connect(database_path: str) -> sqlite3.Connection:
    if database_path != ":memory:":
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if database_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> int:
    """Create tables (idempotent) and apply pending migrations. Returns the schema version."""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current == 0:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        current = 1
    for version in sorted(v for v in MIGRATIONS if v > current):
        MIGRATIONS[version](conn)
        current = version
    conn.execute(f"PRAGMA user_version = {int(max(current, SCHEMA_VERSION))}")
    conn.commit()
    return current


@contextmanager
def open_db(database_path: str) -> Iterator[sqlite3.Connection]:
    conn = connect(database_path)
    try:
        init_db(conn)
        yield conn
    finally:
        conn.close()
