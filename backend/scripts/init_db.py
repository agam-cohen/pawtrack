"""Create the SQLite database and tables (idempotent).

    python scripts/init_db.py [--db PATH]
"""

import argparse

import _bootstrap  # noqa: F401

from app.config import get_settings
from app.db import connect, init_db


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", help="override PAWTRACK_DB_PATH")
    args = parser.parse_args()
    path = args.db or get_settings().database_path
    conn = connect(path)
    version = init_db(conn)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    conn.close()
    print(f"Database ready at {path} (schema v{version}): {', '.join(tables)}")


if __name__ == "__main__":
    main()
