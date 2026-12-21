"""HTTP routes. Thin layer: parse -> call service -> map errors to status codes."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from ..config import Settings
from ..db import connect
from ..repository import Repository
from ..scheduler.checker import run_check
from ..schemas import (
    AppointmentCreate,
    AppointmentUpdate,
    Created,
    DogCreate,
    DogDetail,
    DogSummary,
    DogUpdate,
    FeedingScheduleCreate,
    FeedingScheduleUpdate,
    HealthRecordCreate,
    HealthRecordUpdate,
    MealCreate,
    NotificationLogOut,
    PushSubscriptionIn,
    PushUnsubscribeIn,
    WalkCreate,
    WeightCreate,
)
from ..services import dogs as svc
from ..timeutil import utcnow

router = APIRouter(prefix="/api")


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_repo(request: Request) -> Iterator[Repository]:
    conn: sqlite3.Connection = connect(request.app.state.settings.database_path)
    try:
        yield Repository(conn)
    finally:
        conn.close()


RepoDep = Annotated[Repository, Depends(get_repo)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def _call(fn, *args):
    try:
        return fn(*args)
    except svc.NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except (svc.ValidationError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, f"constraint failed: {exc}") from exc


# ------------------------------------------------------------------ meta --


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/config")
def public_config(settings: SettingsDep) -> dict:
    return {
        "timezone": settings.timezone,
        "walk_overdue_hours": settings.walk_overdue_hours,
        "reminder_window_hours": settings.reminder_window_hours,
        "web_push_configured": settings.web_push_configured,
        "email_configured": settings.email_configured,
    }


# ------------------------------------------------------------------ dogs --


@router.get("/dogs", response_model=list[DogSummary])
def list_dogs(repo: RepoDep, settings: SettingsDep):
    return svc.dashboard(repo, utcnow(), settings)


@router.post("/dogs", response_model=Created, status_code=status.HTTP_201_CREATED)
def create_dog(data: DogCreate, repo: RepoDep, settings: SettingsDep):
    return Created(id=_call(svc.create_dog, repo, data, utcnow(), settings))


@router.get("/dogs/{dog_id}", response_model=DogDetail)
def get_dog(dog_id: int, repo: RepoDep, settings: SettingsDep):
    return _call(svc.dog_detail, repo, dog_id, utcnow(), settings)


@router.patch("/dogs/{dog_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_dog(dog_id: int, data: DogUpdate, repo: RepoDep) -> Response:
    _call(svc.update_dog, repo, dog_id, data)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/dogs/{dog_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dog(dog_id: int, repo: RepoDep) -> Response:
    _call(svc.delete_dog, repo, dog_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------- quick actions --


@router.post("/dogs/{dog_id}/walks", response_model=Created, status_code=status.HTTP_201_CREATED)
def log_walk(dog_id: int, data: WalkCreate, repo: RepoDep, settings: SettingsDep):
    return Created(id=_call(svc.log_walk, repo, dog_id, data, utcnow(), settings))


@router.post("/dogs/{dog_id}/meals", response_model=Created, status_code=status.HTTP_201_CREATED)
def log_meal(dog_id: int, data: MealCreate, repo: RepoDep, settings: SettingsDep):
    return Created(id=_call(svc.log_meal, repo, dog_id, data, utcnow(), settings))


@router.post("/dogs/{dog_id}/weights", response_model=Created, status_code=status.HTTP_201_CREATED)
def add_weight(dog_id: int, data: WeightCreate, repo: RepoDep, settings: SettingsDep):
    return Created(id=_call(svc.add_weight, repo, dog_id, data, utcnow(), settings))


@router.post("/dogs/{dog_id}/health-records", response_model=Created, status_code=status.HTTP_201_CREATED)
def add_health_record(dog_id: int, data: HealthRecordCreate, repo: RepoDep):
    return Created(id=_call(svc.add_health_record, repo, dog_id, data, utcnow()))


@router.post("/dogs/{dog_id}/appointments", response_model=Created, status_code=status.HTTP_201_CREATED)
def add_appointment(dog_id: int, data: AppointmentCreate, repo: RepoDep, settings: SettingsDep):
    return Created(id=_call(svc.add_appointment, repo, dog_id, data, utcnow(), settings))


@router.post("/dogs/{dog_id}/feeding-schedules", response_model=Created, status_code=status.HTTP_201_CREATED)
def add_feeding_schedule(dog_id: int, data: FeedingScheduleCreate, repo: RepoDep):
    return Created(id=_call(svc.add_feeding_schedule, repo, dog_id, data))


# ------------------------------------------------------- record updates --


@router.patch("/health-records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_health_record(record_id: int, data: HealthRecordUpdate, repo: RepoDep) -> Response:
    _call(svc.update_health_record, repo, record_id, data)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/health-records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_health_record(record_id: int, repo: RepoDep) -> Response:
    if not repo.delete_health_record(record_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "health record not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/appointments/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_appointment(appointment_id: int, data: AppointmentUpdate, repo: RepoDep, settings: SettingsDep) -> Response:
    _call(svc.update_appointment, repo, appointment_id, data, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/appointments/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_appointment(appointment_id: int, repo: RepoDep) -> Response:
    if not repo.delete_appointment(appointment_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "appointment not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/feeding-schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_feeding_schedule(schedule_id: int, data: FeedingScheduleUpdate, repo: RepoDep) -> Response:
    if not _call(repo.update_feeding_schedule, schedule_id, data.model_dump(exclude_unset=True)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "feeding schedule not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/feeding-schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_feeding_schedule(schedule_id: int, repo: RepoDep) -> Response:
    if not repo.delete_feeding_schedule(schedule_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "feeding schedule not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------ notifications --


@router.get("/push/vapid-public-key")
def vapid_public_key(settings: SettingsDep) -> dict:
    return {"public_key": settings.vapid_public_key}


@router.post("/push/subscribe", response_model=Created, status_code=status.HTTP_201_CREATED)
def push_subscribe(data: PushSubscriptionIn, repo: RepoDep):
    sub_id = repo.upsert_push_subscription(
        data.endpoint, data.keys.p256dh, data.keys.auth, data.user_agent, utcnow()
    )
    return Created(id=sub_id)


@router.post("/push/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def push_unsubscribe(data: PushUnsubscribeIn, repo: RepoDep) -> Response:
    repo.delete_push_subscription(data.endpoint)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/notifications/check")
def trigger_check(repo: RepoDep, settings: SettingsDep, dry_run: bool = False) -> dict:
    """Run the reminder checker now (same logic as the scheduled job)."""
    return run_check(repo, settings, dry_run=dry_run).summary()


@router.get("/notifications", response_model=list[NotificationLogOut])
def notification_log(repo: RepoDep, limit: int = 30):
    return repo.list_notifications(limit=max(1, min(limit, 200)))
