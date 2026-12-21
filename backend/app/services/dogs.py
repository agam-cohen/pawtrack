"""Application service: builds dashboard/detail views and performs validated writes.

The HTTP layer is a thin wrapper around these functions, so they are tested
directly without needing an HTTP client.
"""

from __future__ import annotations

from datetime import datetime

from ..config import Settings
from ..models import Dog
from ..repository import Repository
from ..schemas import (
    AgeOut,
    AppointmentCreate,
    AppointmentOut,
    AppointmentUpdate,
    DogCreate,
    DogDetail,
    DogSummary,
    DogUpdate,
    FeedingScheduleCreate,
    FeedingScheduleOut,
    HealthRecordCreate,
    HealthRecordOut,
    HealthRecordUpdate,
    MealCreate,
    MealOut,
    MealSlotOut,
    MealsTodayOut,
    VaccineDueOut,
    WalkCreate,
    WalkOut,
    WalkStatusOut,
    WeightCreate,
    WeightOut,
)
from ..timeutil import ensure_aware, format_hhmm, local_day_bounds_utc, to_utc
from . import care


class NotFoundError(LookupError):
    pass


class ValidationError(ValueError):
    pass


def _require_dog(repo: Repository, dog_id: int) -> Dog:
    dog = repo.get_dog(dog_id)
    if dog is None:
        raise NotFoundError(f"dog {dog_id} not found")
    return dog


def _when(value: datetime | None, now: datetime, settings: Settings) -> datetime:
    """Normalize an optional client timestamp: default now, naive = local, reject far future."""
    if value is None:
        return now
    aware = to_utc(ensure_aware(value, settings.tz))
    if (aware - now).total_seconds() > 5 * 60:
        raise ValidationError("timestamp cannot be in the future")
    return aware


# ------------------------------------------------------------------ views --


def build_summary(repo: Repository, dog: Dog, now: datetime, settings: Settings) -> DogSummary:
    tz = settings.tz
    today = now.astimezone(tz).date()

    age = care.compute_age(dog.birth_date, today) if dog.birth_date <= today else care.Age(0, 0, 0, 0)
    last_walk = repo.last_walk(dog.id, before=now)
    walk = care.walk_status(last_walk.walked_at if last_walk else None, now, dog.walk_threshold_hours)

    start, end = local_day_bounds_utc(today, tz)
    meals_today = repo.list_meals_between(dog.id, start, end)
    day = care.meal_day_status(repo.list_feeding_schedules(dog.id, active_only=True), meals_today, now, tz)

    records = repo.list_health_records(dog.id)
    vaccines = care.vaccine_due_list(records, now, tz, settings.reminder_window_hours)
    illnesses = care.active_illnesses(records)
    upcoming = care.upcoming_appointments(repo.list_appointments(dog.id), now)
    latest_weight = repo.latest_weight(dog.id)

    alerts: list[str] = []
    if walk.overdue:
        alerts.append("walk_overdue")
    if day.missed:
        alerts.append("meal_missed")
    if any(v.state == care.DUE_OVERDUE for v in vaccines):
        alerts.append("vaccine_overdue")
    if any(v.state == care.DUE_SOON for v in vaccines):
        alerts.append("vaccine_due_soon")
    if upcoming and (upcoming[0].scheduled_at - now).total_seconds() <= settings.reminder_window_hours * 3600:
        alerts.append("appointment_soon")
    if illnesses:
        alerts.append("active_illness")

    return DogSummary(
        id=dog.id,
        name=dog.name,
        breed=dog.breed,
        sex=dog.sex,
        color=dog.color,
        birth_date=dog.birth_date,
        age=AgeOut.model_validate(age),
        latest_weight=WeightOut.model_validate(latest_weight) if latest_weight else None,
        walk=WalkStatusOut.model_validate(walk),
        meals=MealsTodayOut(
            date=day.date,
            ate_today=day.ate_today,
            all_due_fed=day.all_due_fed,
            meals_count=day.meals_count,
            slots=[
                MealSlotOut(
                    schedule_id=s.schedule_id,
                    label=s.label,
                    time_of_day=format_hhmm(s.time_of_day),
                    deadline=s.deadline,
                    state=s.state,
                    meal_id=s.meal_id,
                )
                for s in day.slots
            ],
        ),
        vaccines=[
            VaccineDueOut(
                record_id=v.record.id, title=v.record.title, due_date=v.due_date, days_until=v.days_until, state=v.state
            )
            for v in vaccines
        ],
        active_illnesses=[HealthRecordOut.model_validate(r) for r in illnesses],
        next_appointment=AppointmentOut.model_validate(upcoming[0]) if upcoming else None,
        alerts=alerts,
    )


def dashboard(repo: Repository, now: datetime, settings: Settings) -> list[DogSummary]:
    return [build_summary(repo, dog, now, settings) for dog in repo.list_dogs()]


def dog_detail(repo: Repository, dog_id: int, now: datetime, settings: Settings) -> DogDetail:
    dog = _require_dog(repo, dog_id)
    summary = build_summary(repo, dog, now, settings)
    return DogDetail(
        **summary.model_dump(),
        notes=dog.notes,
        walk_threshold_hours=dog.walk_threshold_hours,
        weights=[WeightOut.model_validate(w) for w in repo.list_weights(dog_id, limit=60)],
        recent_walks=[WalkOut.model_validate(w) for w in repo.list_walks(dog_id, limit=10)],
        recent_meals=[MealOut.model_validate(m) for m in repo.list_meals(dog_id, limit=10)],
        feeding_schedules=[
            FeedingScheduleOut(
                id=s.id, label=s.label, time_of_day=format_hhmm(s.time_of_day),
                grace_minutes=s.grace_minutes, active=s.active,
            )
            for s in repo.list_feeding_schedules(dog_id)
        ],
        health_records=[HealthRecordOut.model_validate(r) for r in repo.list_health_records(dog_id)],
        appointments=[AppointmentOut.model_validate(a) for a in repo.list_appointments(dog_id)],
    )


# ----------------------------------------------------------------- writes --


def create_dog(repo: Repository, data: DogCreate, now: datetime, settings: Settings) -> int:
    dog_id = repo.create_dog(
        name=data.name,
        birth_date=data.birth_date,
        created_at=now,
        breed=data.breed,
        sex=data.sex,
        color=data.color,
        notes=data.notes,
        walk_threshold_hours=data.walk_threshold_hours,
    )
    for sched in data.feeding_schedules:
        repo.add_feeding_schedule(dog_id, sched.label, sched.time_of_day, sched.grace_minutes)
    if data.initial_weight_kg:
        repo.add_weight(dog_id, data.initial_weight_kg, now)
    return dog_id


def update_dog(repo: Repository, dog_id: int, data: DogUpdate) -> None:
    _require_dog(repo, dog_id)
    repo.update_dog(dog_id, data.model_dump(exclude_unset=True))


def delete_dog(repo: Repository, dog_id: int) -> None:
    if not repo.delete_dog(dog_id):
        raise NotFoundError(f"dog {dog_id} not found")


def log_walk(repo: Repository, dog_id: int, data: WalkCreate, now: datetime, settings: Settings) -> int:
    _require_dog(repo, dog_id)
    return repo.add_walk(dog_id, _when(data.walked_at, now, settings), data.duration_minutes, data.note)


def log_meal(repo: Repository, dog_id: int, data: MealCreate, now: datetime, settings: Settings) -> int:
    _require_dog(repo, dog_id)
    if data.schedule_id is not None:
        sched = repo.get_feeding_schedule(data.schedule_id)
        if sched is None or sched.dog_id != dog_id:
            raise ValidationError("schedule does not belong to this dog")
    return repo.add_meal(dog_id, _when(data.fed_at, now, settings), data.schedule_id, data.amount_grams, data.note)


def add_weight(repo: Repository, dog_id: int, data: WeightCreate, now: datetime, settings: Settings) -> int:
    _require_dog(repo, dog_id)
    return repo.add_weight(dog_id, data.weight_kg, _when(data.measured_at, now, settings), data.note)


def add_feeding_schedule(repo: Repository, dog_id: int, data: FeedingScheduleCreate) -> int:
    _require_dog(repo, dog_id)
    return repo.add_feeding_schedule(dog_id, data.label, data.time_of_day, data.grace_minutes)


def add_health_record(repo: Repository, dog_id: int, data: HealthRecordCreate, now: datetime) -> int:
    _require_dog(repo, dog_id)
    return repo.add_health_record(dog_id, created_at=now, **data.model_dump())


def update_health_record(repo: Repository, record_id: int, data: HealthRecordUpdate) -> None:
    record = repo.get_health_record(record_id)
    if record is None:
        raise NotFoundError(f"health record {record_id} not found")
    values = data.model_dump(exclude_unset=True)
    record_date = values.get("record_date", record.record_date)
    next_due = values.get("next_due_date", record.next_due_date)
    if next_due and record_date and next_due < record_date:
        raise ValidationError("next_due_date must be on or after record_date")
    repo.update_health_record(record_id, values)


def add_appointment(repo: Repository, dog_id: int, data: AppointmentCreate, now: datetime, settings: Settings) -> int:
    _require_dog(repo, dog_id)
    values = data.model_dump()
    values["scheduled_at"] = to_utc(ensure_aware(data.scheduled_at, settings.tz))
    return repo.add_appointment(dog_id, created_at=now, **values)


def update_appointment(repo: Repository, appointment_id: int, data: AppointmentUpdate, settings: Settings) -> None:
    if repo.get_appointment(appointment_id) is None:
        raise NotFoundError(f"appointment {appointment_id} not found")
    values = data.model_dump(exclude_unset=True)
    if values.get("scheduled_at") is not None:
        values["scheduled_at"] = to_utc(ensure_aware(values["scheduled_at"], settings.tz))
    repo.update_appointment(appointment_id, values)
