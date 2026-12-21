"""Application service + schema validation (what the HTTP routes call)."""

import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.schemas import DogCreate, FeedingScheduleCreate, HealthRecordCreate, MealCreate, WalkCreate
from app.services import dogs as svc

from .conftest import NOW, local


def create(repo, settings, **overrides):
    data = {
        "name": "Luna",
        "birth_date": date(2022, 4, 1),
        "initial_weight_kg": 12.5,
        "feeding_schedules": [{"label": "בוקר", "time_of_day": "7:30"}, {"label": "ערב", "time_of_day": "18:30"}],
    }
    data.update(overrides)
    return svc.create_dog(repo, DogCreate(**data), NOW - timedelta(days=10), settings)


def test_create_dog_with_schedules_and_weight(repo, settings):
    dog_id = create(repo, settings)
    assert [s.time_of_day.strftime("%H:%M") for s in repo.list_feeding_schedules(dog_id)] == ["07:30", "18:30"]
    assert repo.latest_weight(dog_id).weight_kg == 12.5


def test_summary_reflects_state(repo, settings):
    dog_id = create(repo, settings)
    summary = svc.build_summary(repo, repo.get_dog(dog_id), NOW, settings)
    assert (summary.age.years, summary.age.months) == (4, 2)
    assert summary.walk.overdue and "walk_overdue" in summary.alerts
    assert "meal_missed" in summary.alerts and not summary.meals.ate_today

    svc.log_walk(repo, dog_id, WalkCreate(), NOW, settings)
    svc.log_meal(repo, dog_id, MealCreate(fed_at=local(7, 50)), NOW, settings)
    summary = svc.build_summary(repo, repo.get_dog(dog_id), NOW, settings)
    assert summary.alerts == []
    assert summary.meals.ate_today and summary.meals.all_due_fed
    assert summary.walk.minutes_since == 0


def test_naive_timestamps_are_local_time(repo, settings):
    dog_id = create(repo, settings)
    svc.log_walk(repo, dog_id, WalkCreate(walked_at=local(9, 0).replace(tzinfo=None)), NOW, settings)
    assert repo.last_walk(dog_id).walked_at == local(9, 0)


def test_future_timestamp_rejected(repo, settings):
    dog_id = create(repo, settings)
    with pytest.raises(svc.ValidationError):
        svc.log_walk(repo, dog_id, WalkCreate(walked_at=NOW + timedelta(hours=1)), NOW, settings)


def test_meal_with_foreign_schedule_rejected(repo, settings):
    a, b = create(repo, settings), create(repo, settings, name="Other")
    foreign = repo.list_feeding_schedules(b)[0].id
    with pytest.raises(svc.ValidationError):
        svc.log_meal(repo, a, MealCreate(schedule_id=foreign), NOW, settings)


def test_unknown_dog_is_not_found(repo, settings):
    with pytest.raises(svc.NotFoundError):
        svc.log_walk(repo, 999, WalkCreate(), NOW, settings)


def test_detail_view(repo, settings):
    dog_id = create(repo, settings)
    detail = svc.dog_detail(repo, dog_id, NOW, settings)
    assert detail.name == "Luna" and len(detail.weights) == 1 and len(detail.feeding_schedules) == 2


@pytest.mark.parametrize("bad", ["25:00", "7", "ab:cd", "12:60"])
def test_invalid_feeding_time(bad):
    with pytest.raises(PydanticValidationError):
        FeedingScheduleCreate(label="x", time_of_day=bad)


def test_health_record_due_before_record_rejected():
    with pytest.raises(PydanticValidationError):
        HealthRecordCreate(kind="vaccine", title="Rabies", record_date=date(2026, 5, 1), next_due_date=date(2026, 4, 1))


def test_future_birth_date_rejected():
    with pytest.raises(PydanticValidationError):
        DogCreate(name="Future", birth_date=date.today() + timedelta(days=1))


def test_unknown_fields_rejected():
    with pytest.raises(PydanticValidationError):
        WalkCreate(duration_minutes=10, hacker="x")


def test_update_health_record_validates_dates(repo, settings):
    dog_id = create(repo, settings)
    rec = repo.add_health_record(dog_id, kind="vaccine", title="R", record_date=date(2026, 5, 1), created_at=NOW)
    from app.schemas import HealthRecordUpdate

    with pytest.raises(svc.ValidationError):
        svc.update_health_record(repo, rec, HealthRecordUpdate(next_due_date=date(2026, 1, 1)))
    svc.update_health_record(repo, rec, HealthRecordUpdate(next_due_date=date(2027, 5, 1)))
    assert repo.get_health_record(rec).next_due_date == date(2027, 5, 1)


def test_seed_script_creates_two_usable_dogs(repo, settings):
    path = Path(__file__).resolve().parents[1] / "scripts" / "seed.py"
    import sys

    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("seed", path)
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    ids = seed.seed(repo, NOW, settings.tz)
    assert len(ids) == 2
    summaries = svc.dashboard(repo, NOW, settings)
    assert {s.name for s in summaries} == {"לוקה", "בל"}
    luka = next(s for s in summaries if s.name == "לוקה")
    assert luka.walk.overdue and "vaccine_due_soon" in luka.alerts and "appointment_soon" in luka.alerts
