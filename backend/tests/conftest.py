from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.repository import Repository  # noqa: E402

TZ = ZoneInfo("Asia/Jerusalem")
# Fixed clock: a summer (DST, UTC+3) Monday at noon local time.
NOW = datetime(2026, 6, 15, 12, 0, tzinfo=TZ)


def local(hour: int, minute: int = 0, day: date | None = None) -> datetime:
    return datetime.combine(day or NOW.date(), datetime.min.time().replace(hour=hour, minute=minute), tzinfo=TZ)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(database_path=str(tmp_path / "test.db"), timezone="Asia/Jerusalem")


@pytest.fixture
def repo(settings) -> Repository:
    conn = connect(settings.database_path)
    init_db(conn)
    yield Repository(conn)
    conn.close()


@pytest.fixture
def make_dog(repo):
    def _make(name="Rex", *, birth=date(2020, 1, 1), created=NOW - timedelta(days=30), threshold=5.0, schedules=()):
        dog_id = repo.create_dog(name=name, birth_date=birth, created_at=created, walk_threshold_hours=threshold)
        for label, hhmm, grace in schedules:
            repo.add_feeding_schedule(dog_id, label, hhmm, grace)
        return repo.get_dog(dog_id)

    return _make
