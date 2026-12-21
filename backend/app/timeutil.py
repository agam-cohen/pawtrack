"""Timezone helpers. Storage is always UTC; "today" is always in the configured local zone."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware(value: datetime, tz: ZoneInfo) -> datetime:
    """Treat naive datetimes as local wall-clock time in ``tz``."""
    if value.tzinfo is None:
        return value.replace(tzinfo=tz)
    return value


def to_utc(value: datetime, tz: ZoneInfo | None = None) -> datetime:
    if value.tzinfo is None:
        if tz is None:
            raise ValueError("naive datetime needs a timezone")
        value = value.replace(tzinfo=tz)
    return value.astimezone(timezone.utc)


def to_db(value: datetime) -> str:
    """Serialize an aware datetime as a sortable UTC ISO string."""
    if value.tzinfo is None:
        raise ValueError("refusing to store a naive datetime")
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def from_db(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def local_today(now: datetime, tz: ZoneInfo) -> date:
    return now.astimezone(tz).date()


def local_day_bounds_utc(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """UTC [start, end) of a local calendar day (DST-safe)."""
    start = datetime.combine(day, time.min, tzinfo=tz)
    next_day = date.fromordinal(day.toordinal() + 1)
    end = datetime.combine(next_day, time.min, tzinfo=tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def parse_hhmm(value: str) -> time:
    try:
        hours_str, minutes_str = value.strip().split(":")
        hours, minutes = int(hours_str), int(minutes_str)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"invalid time {value!r}, expected HH:MM") from exc
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError(f"invalid time {value!r}, expected HH:MM")
    return time(hours, minutes)


def format_hhmm(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"
