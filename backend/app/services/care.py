"""Pure care-status logic: age, walks, meals, vaccines and appointments.

Every function receives ``now``/``today`` explicitly so results are deterministic
and easy to test. No I/O happens here.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..models import Appointment, FeedingSchedule, HealthRecord, Meal

# --------------------------------------------------------------------------
# Age
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Age:
    years: int
    months: int  # 0-11, months after the last full year
    total_months: int
    days_old: int


def compute_age(birth_date: date, today: date) -> Age:
    """Calendar age in whole years + months.

    A month counts only once its day-of-month has been reached (born on the 31st
    -> the month completes on the 31st, or on the 1st of the next month when the
    current month is shorter). A Feb-29 birthday completes a year on Mar 1 in
    non-leap years.
    """
    if birth_date > today:
        raise ValueError("birth date is in the future")
    total_months = (today.year - birth_date.year) * 12 + (today.month - birth_date.month)
    if today.day < birth_date.day:
        total_months -= 1
    return Age(
        years=total_months // 12,
        months=total_months % 12,
        total_months=total_months,
        days_old=(today - birth_date).days,
    )


# --------------------------------------------------------------------------
# Walks
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class WalkStatus:
    last_walk_at: datetime | None
    minutes_since: int | None
    threshold_hours: float
    overdue: bool


def walk_status(last_walk_at: datetime | None, now: datetime, threshold_hours: float = 5.0) -> WalkStatus:
    """Overdue when there is no walk at all, or strictly more than ``threshold_hours`` passed."""
    if last_walk_at is None:
        return WalkStatus(None, None, threshold_hours, overdue=True)
    elapsed = now - last_walk_at
    minutes = max(0, int(elapsed.total_seconds() // 60))
    return WalkStatus(
        last_walk_at=last_walk_at,
        minutes_since=minutes,
        threshold_hours=threshold_hours,
        overdue=elapsed > timedelta(hours=threshold_hours),
    )


# --------------------------------------------------------------------------
# Meals
# --------------------------------------------------------------------------

MEAL_UPCOMING = "upcoming"  # scheduled time not reached yet
MEAL_PENDING = "pending"  # time reached, still inside grace window
MEAL_FED = "fed"
MEAL_MISSED = "missed"  # grace window passed with no meal


@dataclass(frozen=True)
class MealSlotStatus:
    schedule_id: int
    label: str
    time_of_day: time
    due_at: datetime  # aware, local tz
    deadline: datetime  # due_at + grace
    state: str
    meal_id: int | None = None


@dataclass(frozen=True)
class MealDayStatus:
    date: date
    slots: list[MealSlotStatus] = field(default_factory=list)
    meals_count: int = 0

    @property
    def ate_today(self) -> bool:
        return self.meals_count > 0

    @property
    def missed(self) -> list[MealSlotStatus]:
        return [s for s in self.slots if s.state == MEAL_MISSED]

    @property
    def all_due_fed(self) -> bool:
        """True when every slot whose time has come has been fed."""
        return not any(s.state in (MEAL_PENDING, MEAL_MISSED) for s in self.slots)


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def assign_meals_to_slots(
    schedules: Sequence[FeedingSchedule], meals: Iterable[Meal], tz: ZoneInfo
) -> dict[int, int]:
    """Map schedule_id -> meal_id for one local day.

    A meal explicitly linked to a schedule wins. Unlinked meals fall into the slot
    whose window contains their local time; windows are split at the midpoint
    between consecutive scheduled times (first window starts at 00:00, last ends
    at 24:00). Each slot takes the first meal in it.
    """
    ordered = sorted((s for s in schedules if s.active), key=lambda s: (_minutes(s.time_of_day), s.id))
    if not ordered:
        return {}
    ids = {s.id for s in ordered}
    bounds: list[tuple[int, int, int]] = []  # (start_min, end_min, schedule_id)
    for i, sched in enumerate(ordered):
        start = 0 if i == 0 else (_minutes(ordered[i - 1].time_of_day) + _minutes(sched.time_of_day)) // 2
        end = 24 * 60 if i == len(ordered) - 1 else (_minutes(sched.time_of_day) + _minutes(ordered[i + 1].time_of_day)) // 2
        bounds.append((start, end, sched.id))

    assigned: dict[int, int] = {}
    for meal in sorted(meals, key=lambda m: (m.fed_at, m.id)):
        if meal.schedule_id in ids:
            assigned.setdefault(meal.schedule_id, meal.id)
            continue
        local_min = _minutes(meal.fed_at.astimezone(tz).time())
        for start, end, sched_id in bounds:
            if start <= local_min < end:
                assigned.setdefault(sched_id, meal.id)
                break
    return assigned


def meal_day_status(
    schedules: Sequence[FeedingSchedule],
    meals_today: Sequence[Meal],
    now: datetime,
    tz: ZoneInfo,
) -> MealDayStatus:
    """Per-slot feeding state for the local day containing ``now``."""
    today = now.astimezone(tz).date()
    assigned = assign_meals_to_slots(schedules, meals_today, tz)
    slots: list[MealSlotStatus] = []
    for sched in sorted((s for s in schedules if s.active), key=lambda s: (_minutes(s.time_of_day), s.id)):
        due_at = datetime.combine(today, sched.time_of_day, tzinfo=tz)
        deadline = due_at + timedelta(minutes=sched.grace_minutes)
        meal_id = assigned.get(sched.id)
        if meal_id is not None:
            state = MEAL_FED
        elif now < due_at:
            state = MEAL_UPCOMING
        elif now < deadline:
            state = MEAL_PENDING
        else:
            state = MEAL_MISSED
        slots.append(MealSlotStatus(sched.id, sched.label, sched.time_of_day, due_at, deadline, state, meal_id))
    return MealDayStatus(date=today, slots=slots, meals_count=len(meals_today))


# --------------------------------------------------------------------------
# Vaccines & appointments
# --------------------------------------------------------------------------

DUE_OVERDUE = "overdue"
DUE_SOON = "due_soon"
DUE_LATER = "later"


@dataclass(frozen=True)
class VaccineDue:
    record: HealthRecord
    due_date: date
    days_until: int
    state: str  # overdue | due_soon | later


def current_vaccines(records: Iterable[HealthRecord]) -> list[HealthRecord]:
    """Latest vaccine record per title (case-insensitive). Older doses are superseded."""
    latest: dict[str, HealthRecord] = {}
    for rec in records:
        if rec.kind != "vaccine":
            continue
        key = rec.title.strip().casefold()
        prev = latest.get(key)
        if prev is None or (rec.record_date, rec.id) > (prev.record_date, prev.id):
            latest[key] = rec
    return list(latest.values())


def vaccine_due_list(
    records: Iterable[HealthRecord], now: datetime, tz: ZoneInfo, window_hours: int = 48
) -> list[VaccineDue]:
    """Vaccines with a next due date, sorted by due date.

    ``overdue``  -> due date is before today (local).
    ``due_soon`` -> local start of the due date is within ``window_hours`` (due today counts).
    """
    today = now.astimezone(tz).date()
    result: list[VaccineDue] = []
    for rec in current_vaccines(records):
        if rec.next_due_date is None or rec.status == "resolved":
            continue
        due = rec.next_due_date
        due_start = datetime.combine(due, time.min, tzinfo=tz)
        if due < today:
            state = DUE_OVERDUE
        elif due_start - now <= timedelta(hours=window_hours):
            state = DUE_SOON
        else:
            state = DUE_LATER
        result.append(VaccineDue(rec, due, (due - today).days, state))
    return sorted(result, key=lambda v: (v.due_date, v.record.id))


def upcoming_appointments(
    appointments: Iterable[Appointment], now: datetime, window_hours: int | None = None
) -> list[Appointment]:
    """Scheduled (not done/cancelled) appointments from now on, optionally limited to a window."""
    result = []
    for appt in appointments:
        if appt.status != "scheduled" or appt.scheduled_at < now:
            continue
        if window_hours is not None and appt.scheduled_at - now > timedelta(hours=window_hours):
            continue
        result.append(appt)
    return sorted(result, key=lambda a: (a.scheduled_at, a.id))


def active_illnesses(records: Iterable[HealthRecord]) -> list[HealthRecord]:
    return [r for r in records if r.kind == "illness" and r.status == "active"]
