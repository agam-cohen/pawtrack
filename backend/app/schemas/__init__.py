"""Pydantic v2 request/response schemas for the HTTP API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..timeutil import format_hhmm, parse_hhmm

Sex = Literal["male", "female"]
HealthKind = Literal["illness", "vaccine", "treatment", "checkup"]
HealthStatus = Literal["active", "resolved"]
AppointmentStatus = Literal["scheduled", "done", "cancelled"]

ShortText = Field(default=None, max_length=200)
LongText = Field(default=None, max_length=2000)


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


def _validate_hhmm(value: str) -> str:
    return format_hhmm(parse_hhmm(value))


# ---------------------------------------------------------------- inputs ---


class FeedingScheduleCreate(_In):
    label: str = Field(min_length=1, max_length=50)
    time_of_day: str = Field(description="Local time, HH:MM")
    grace_minutes: int = Field(default=60, ge=0, le=360)

    _hhmm = field_validator("time_of_day")(_validate_hhmm)


class FeedingScheduleUpdate(_In):
    label: str | None = Field(default=None, min_length=1, max_length=50)
    time_of_day: str | None = None
    grace_minutes: int | None = Field(default=None, ge=0, le=360)
    active: bool | None = None

    @field_validator("time_of_day")
    @classmethod
    def _hhmm(cls, value: str | None) -> str | None:
        return None if value is None else _validate_hhmm(value)


class DogCreate(_In):
    name: str = Field(min_length=1, max_length=60)
    birth_date: date
    breed: str | None = ShortText
    sex: Sex | None = None
    color: str | None = ShortText
    notes: str | None = LongText
    walk_threshold_hours: float = Field(default=5.0, gt=0, le=48)
    initial_weight_kg: float | None = Field(default=None, gt=0, le=150)
    feeding_schedules: list[FeedingScheduleCreate] = Field(default_factory=list, max_length=8)

    @field_validator("birth_date")
    @classmethod
    def _not_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("birth date cannot be in the future")
        return value


class DogUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    birth_date: date | None = None
    breed: str | None = ShortText
    sex: Sex | None = None
    color: str | None = ShortText
    notes: str | None = LongText
    walk_threshold_hours: float | None = Field(default=None, gt=0, le=48)


class WalkCreate(_In):
    walked_at: datetime | None = Field(default=None, description="Defaults to now")
    duration_minutes: int | None = Field(default=None, ge=0, le=600)
    note: str | None = ShortText


class MealCreate(_In):
    fed_at: datetime | None = Field(default=None, description="Defaults to now")
    schedule_id: int | None = None
    amount_grams: int | None = Field(default=None, ge=0, le=5000)
    note: str | None = ShortText


class WeightCreate(_In):
    weight_kg: float = Field(gt=0, le=150)
    measured_at: datetime | None = Field(default=None, description="Defaults to now")
    note: str | None = ShortText


class HealthRecordCreate(_In):
    kind: HealthKind
    title: str = Field(min_length=1, max_length=120)
    record_date: date
    next_due_date: date | None = None
    status: HealthStatus = "active"
    notes: str | None = LongText

    @model_validator(mode="after")
    def _due_after_record(self) -> "HealthRecordCreate":
        if self.next_due_date and self.next_due_date < self.record_date:
            raise ValueError("next_due_date must be on or after record_date")
        return self


class HealthRecordUpdate(_In):
    kind: HealthKind | None = None
    title: str | None = Field(default=None, min_length=1, max_length=120)
    record_date: date | None = None
    next_due_date: date | None = None
    status: HealthStatus | None = None
    notes: str | None = LongText


class AppointmentCreate(_In):
    scheduled_at: datetime
    reason: str = Field(min_length=1, max_length=200)
    vet_name: str | None = ShortText
    location: str | None = ShortText
    notes: str | None = LongText


class AppointmentUpdate(_In):
    scheduled_at: datetime | None = None
    reason: str | None = Field(default=None, min_length=1, max_length=200)
    vet_name: str | None = ShortText
    location: str | None = ShortText
    status: AppointmentStatus | None = None
    notes: str | None = LongText


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000, pattern=r"^https://")
    keys: PushKeys
    user_agent: str | None = Field(default=None, max_length=300)


class PushUnsubscribeIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)


# --------------------------------------------------------------- outputs ---


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Created(_Out):
    id: int


class AgeOut(_Out):
    years: int
    months: int
    total_months: int
    days_old: int


class WeightOut(_Out):
    id: int
    weight_kg: float
    measured_at: datetime
    note: str | None = None


class WalkOut(_Out):
    id: int
    walked_at: datetime
    duration_minutes: int | None = None
    note: str | None = None


class MealOut(_Out):
    id: int
    fed_at: datetime
    schedule_id: int | None = None
    amount_grams: int | None = None
    note: str | None = None


class FeedingScheduleOut(_Out):
    id: int
    label: str
    time_of_day: str
    grace_minutes: int
    active: bool


class HealthRecordOut(_Out):
    id: int
    kind: HealthKind
    title: str
    record_date: date
    next_due_date: date | None = None
    status: HealthStatus
    notes: str | None = None


class AppointmentOut(_Out):
    id: int
    scheduled_at: datetime
    reason: str
    vet_name: str | None = None
    location: str | None = None
    status: AppointmentStatus
    notes: str | None = None


class WalkStatusOut(_Out):
    last_walk_at: datetime | None
    minutes_since: int | None
    threshold_hours: float
    overdue: bool


class MealSlotOut(_Out):
    schedule_id: int
    label: str
    time_of_day: str
    deadline: datetime
    state: Literal["upcoming", "pending", "fed", "missed"]
    meal_id: int | None = None


class MealsTodayOut(_Out):
    date: date
    ate_today: bool
    all_due_fed: bool
    meals_count: int
    slots: list[MealSlotOut]


class VaccineDueOut(_Out):
    record_id: int
    title: str
    due_date: date
    days_until: int
    state: Literal["overdue", "due_soon", "later"]


class DogSummary(_Out):
    id: int
    name: str
    breed: str | None
    sex: Sex | None
    color: str | None
    birth_date: date
    age: AgeOut
    latest_weight: WeightOut | None
    walk: WalkStatusOut
    meals: MealsTodayOut
    vaccines: list[VaccineDueOut]
    active_illnesses: list[HealthRecordOut]
    next_appointment: AppointmentOut | None
    alerts: list[str]


class DogDetail(DogSummary):
    notes: str | None
    walk_threshold_hours: float
    weights: list[WeightOut]
    recent_walks: list[WalkOut]
    recent_meals: list[MealOut]
    feeding_schedules: list[FeedingScheduleOut]
    health_records: list[HealthRecordOut]
    appointments: list[AppointmentOut]


class NotificationLogOut(BaseModel):
    id: int
    rule: str
    dog_id: int | None
    ref_key: str
    title: str
    body: str
    channels: list[dict]
    sent_at: datetime
