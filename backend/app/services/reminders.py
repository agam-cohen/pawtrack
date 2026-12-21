"""Reminder rules: turn care status into notification candidates.

Each reminder carries a stable identity ``(rule, dog_id, ref_key)`` and an
optional cooldown. The checker uses the identity + the notification log to avoid
sending the same reminder on every run:

* ``cooldown is None`` -> send once per identity, ever.
* ``cooldown = X``     -> re-send at most once every X while the condition holds.

Because ``ref_key`` encodes *what* the reminder is about (e.g. the id of the last
walk, the schedule + date of a meal), a new event naturally produces a new
identity and therefore a fresh reminder.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from ..config import Settings
from ..models import Dog
from ..repository import Repository
from ..timeutil import format_hhmm, local_day_bounds_utc
from . import care

RULE_WALK_OVERDUE = "walk_overdue"
RULE_MEAL_MISSED = "meal_missed"
RULE_VACCINE_DUE = "vaccine_due"
RULE_VACCINE_OVERDUE = "vaccine_overdue"
RULE_APPOINTMENT_UPCOMING = "appointment_upcoming"

ALL_RULES = (
    RULE_WALK_OVERDUE,
    RULE_MEAL_MISSED,
    RULE_VACCINE_DUE,
    RULE_VACCINE_OVERDUE,
    RULE_APPOINTMENT_UPCOMING,
)


@dataclass(frozen=True)
class Reminder:
    rule: str
    dog_id: int
    dog_name: str
    ref_key: str
    title: str
    body: str
    cooldown: timedelta | None = None
    url: str = "/"

    @property
    def identity(self) -> tuple[str, int, str]:
        return (self.rule, self.dog_id, self.ref_key)


def _fmt_hours(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    return f"{hours}:{mins:02d}"


def evaluate_dog(repo: Repository, dog: Dog, now: datetime, settings: Settings) -> list[Reminder]:
    tz = settings.tz
    reminders: list[Reminder] = []
    url = f"/#dog-{dog.id}"

    # 1. Walk overdue ------------------------------------------------------
    threshold = dog.walk_threshold_hours or settings.walk_overdue_hours
    last = repo.last_walk(dog.id, before=now)
    status = care.walk_status(last.walked_at if last else None, now, threshold)
    # A brand-new dog with no walks yet only becomes overdue once it has existed
    # longer than the threshold, otherwise every new dog would alert instantly.
    grace_new_dog = last is None and now - dog.created_at <= timedelta(hours=threshold)
    if status.overdue and not grace_new_dog:
        if last is None:
            body = f"לא נרשם עדיין טיול ל{dog.name}."
        else:
            body = f"עברו {_fmt_hours(status.minutes_since or 0)} שעות מהטיול האחרון של {dog.name}."
        reminders.append(
            Reminder(
                rule=RULE_WALK_OVERDUE,
                dog_id=dog.id,
                dog_name=dog.name,
                ref_key=f"walk:{last.id if last else 'none'}",
                title=f"🐾 הגיע הזמן לטיול עם {dog.name}",
                body=body,
                cooldown=timedelta(minutes=settings.walk_reminder_cooldown_minutes),
                url=url,
            )
        )

    # 2. Missed feeding window --------------------------------------------
    schedules = repo.list_feeding_schedules(dog.id, active_only=True)
    if schedules:
        today = now.astimezone(tz).date()
        start, end = local_day_bounds_utc(today, tz)
        meals = repo.list_meals_between(dog.id, start, end)
        day = care.meal_day_status(schedules, meals, now, tz)
        for slot in day.missed:
            if slot.deadline <= dog.created_at:
                continue  # window closed before the dog was even added
            reminders.append(
                Reminder(
                    rule=RULE_MEAL_MISSED,
                    dog_id=dog.id,
                    dog_name=dog.name,
                    ref_key=f"meal:{slot.schedule_id}:{day.date.isoformat()}",
                    title=f"🍽️ {dog.name} עוד לא אכל/ה",
                    body=f"ארוחת {slot.label} ({format_hhmm(slot.time_of_day)}) לא נרשמה היום.",
                    cooldown=None,
                    url=url,
                )
            )

    # 3. Vaccines ----------------------------------------------------------
    records = repo.list_health_records(dog.id, kind="vaccine")
    for due in care.vaccine_due_list(records, now, tz, settings.reminder_window_hours):
        if due.state == care.DUE_OVERDUE:
            reminders.append(
                Reminder(
                    rule=RULE_VACCINE_OVERDUE,
                    dog_id=dog.id,
                    dog_name=dog.name,
                    ref_key=f"vaccine:{due.record.id}:{due.due_date.isoformat()}",
                    title=f"💉 חיסון באיחור: {due.record.title}",
                    body=f"החיסון של {dog.name} היה אמור להתבצע ב-{due.due_date.strftime('%d/%m/%Y')}.",
                    cooldown=timedelta(hours=settings.overdue_reminder_cooldown_hours),
                    url=url,
                )
            )
        elif due.state == care.DUE_SOON:
            when = "היום" if due.days_until == 0 else ("מחר" if due.days_until == 1 else f"בעוד {due.days_until} ימים")
            reminders.append(
                Reminder(
                    rule=RULE_VACCINE_DUE,
                    dog_id=dog.id,
                    dog_name=dog.name,
                    ref_key=f"vaccine:{due.record.id}:{due.due_date.isoformat()}",
                    title=f"💉 חיסון מתקרב: {due.record.title}",
                    body=f"{dog.name} צריך/ה חיסון {when} ({due.due_date.strftime('%d/%m/%Y')}).",
                    cooldown=None,
                    url=url,
                )
            )

    # 4. Vet appointments --------------------------------------------------
    for appt in care.upcoming_appointments(repo.list_appointments(dog.id), now, settings.reminder_window_hours):
        local = appt.scheduled_at.astimezone(tz)
        place = f" · {appt.location}" if appt.location else ""
        reminders.append(
            Reminder(
                rule=RULE_APPOINTMENT_UPCOMING,
                dog_id=dog.id,
                dog_name=dog.name,
                ref_key=f"appointment:{appt.id}:{appt.scheduled_at.isoformat()}",
                title=f"🩺 תור לווטרינר ל{dog.name}",
                body=f"{appt.reason} — {local.strftime('%d/%m %H:%M')}{place}",
                cooldown=None,
                url=url,
            )
        )

    return reminders


def evaluate_all(repo: Repository, now: datetime, settings: Settings) -> list[Reminder]:
    reminders: list[Reminder] = []
    for dog in repo.list_dogs():
        reminders.extend(evaluate_dog(repo, dog, now, settings))
    return reminders


def is_due(repo: Repository, reminder: Reminder, now: datetime) -> bool:
    """Dedup/cooldown check against the notification log."""
    last_sent = repo.last_notification_at(reminder.rule, reminder.dog_id, reminder.ref_key)
    if last_sent is None:
        return True
    if reminder.cooldown is None:
        return False
    return now - last_sent >= reminder.cooldown
