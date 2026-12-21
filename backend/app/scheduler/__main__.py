"""CLI for the reminder checker.

    python -m app.scheduler                 # run one check and exit (cron-friendly)
    python -m app.scheduler --dry-run       # show what would be sent, send nothing
    python -m app.scheduler --loop 300      # keep running, check every 5 minutes
"""

from __future__ import annotations

import argparse
import json
import logging
import time

from ..config import get_settings
from ..db import open_db
from ..repository import Repository
from .checker import run_check


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.scheduler", description="PawTrack reminder checker")
    parser.add_argument("--dry-run", action="store_true", help="evaluate only; do not send or log")
    parser.add_argument("--loop", type=int, metavar="SECONDS", help="repeat every SECONDS")
    parser.add_argument("--db", help="override PAWTRACK_DB_PATH")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    db_path = args.db or settings.database_path

    while True:
        with open_db(db_path) as conn:
            report = run_check(Repository(conn), settings, dry_run=args.dry_run)
        print(json.dumps(report.summary(), ensure_ascii=False, indent=2))
        if not args.loop:
            return 0
        time.sleep(max(30, args.loop))


if __name__ == "__main__":
    raise SystemExit(main())
