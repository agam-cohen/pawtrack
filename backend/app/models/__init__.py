"""Domain entities (plain dataclasses) used by the services layer.

The repository maps SQLite rows into these objects, so the care/reminder logic
never touches SQL and stays trivially unit-testable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time


@dataclass(frozen=True)
class Dog:
    id: int
    name: str
    birth_date: date
    walk_threshold_hours: float
    created_at: datetime
    breed: str | None = None
    sex: str | None = None
    color: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class Weight:
    id: int
    dog_id: int
    weight_kg: float
    measured_at: datetime
    note: str | None = None


@dataclass(frozen=True)
class Walk:
    id: int
    dog_id: int
    walked_at: datetime
    duration_minutes: int | None = None
    note: str | None = None


@dataclass(frozen=True)
class FeedingSchedule:
    id: int
    dog_id: int
    label: str
    time_of_day: time
    grace_minutes: int = 60
    active: bool = True


@dataclass(frozen=True)
class Meal:
    id: int
    dog_id: int
    fed_at: datetime
    schedule_id: int | None = None
    amount_grams: int | None = None
    note: str | None = None


@dataclass(frozen=True)
class HealthRecord:
    id: int
    dog_id: int
    kind: str  # illness | vaccine | treatment | checkup
    title: str
    record_date: date
    created_at: datetime
    next_due_date: date | None = None
    status: str = "active"  # active | resolved
    notes: str | None = None


@dataclass(frozen=True)
class Appointment:
    id: int
    dog_id: int
    scheduled_at: datetime
    reason: str
    created_at: datetime
    vet_name: str | None = None
    location: str | None = None
    status: str = "scheduled"  # scheduled | done | cancelled
    notes: str | None = None


@dataclass(frozen=True)
class PushSubscription:
    id: int
    endpoint: str
    p256dh: str
    auth: str
    user_agent: str | None = None
