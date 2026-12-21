"""SQLite repository layer: the only module that writes SQL."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from typing import Any

from .models import (
    Appointment,
    Dog,
    FeedingSchedule,
    HealthRecord,
    Meal,
    PushSubscription,
    Walk,
    Weight,
)
from .timeutil import format_hhmm, from_db, parse_hhmm, to_db


def _d(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _dog(row: sqlite3.Row) -> Dog:
    return Dog(
        id=row["id"],
        name=row["name"],
        breed=row["breed"],
        sex=row["sex"],
        birth_date=date.fromisoformat(row["birth_date"]),
        color=row["color"],
        notes=row["notes"],
        walk_threshold_hours=row["walk_threshold_hours"],
        created_at=from_db(row["created_at"]),
    )


def _weight(row: sqlite3.Row) -> Weight:
    return Weight(row["id"], row["dog_id"], row["weight_kg"], from_db(row["measured_at"]), row["note"])


def _walk(row: sqlite3.Row) -> Walk:
    return Walk(row["id"], row["dog_id"], from_db(row["walked_at"]), row["duration_minutes"], row["note"])


def _schedule(row: sqlite3.Row) -> FeedingSchedule:
    return FeedingSchedule(
        id=row["id"],
        dog_id=row["dog_id"],
        label=row["label"],
        time_of_day=parse_hhmm(row["time_of_day"]),
        grace_minutes=row["grace_minutes"],
        active=bool(row["active"]),
    )


def _meal(row: sqlite3.Row) -> Meal:
    return Meal(
        id=row["id"],
        dog_id=row["dog_id"],
        fed_at=from_db(row["fed_at"]),
        schedule_id=row["schedule_id"],
        amount_grams=row["amount_grams"],
        note=row["note"],
    )


def _health(row: sqlite3.Row) -> HealthRecord:
    return HealthRecord(
        id=row["id"],
        dog_id=row["dog_id"],
        kind=row["kind"],
        title=row["title"],
        record_date=date.fromisoformat(row["record_date"]),
        next_due_date=_d(row["next_due_date"]),
        status=row["status"],
        notes=row["notes"],
        created_at=from_db(row["created_at"]),
    )


def _appointment(row: sqlite3.Row) -> Appointment:
    return Appointment(
        id=row["id"],
        dog_id=row["dog_id"],
        scheduled_at=from_db(row["scheduled_at"]),
        reason=row["reason"],
        vet_name=row["vet_name"],
        location=row["location"],
        status=row["status"],
        notes=row["notes"],
        created_at=from_db(row["created_at"]),
    )


# Columns that callers may update through the generic ``_update`` helper.
_UPDATABLE = {
    "dogs": {"name", "breed", "sex", "birth_date", "color", "notes", "walk_threshold_hours"},
    "health_records": {"kind", "title", "record_date", "next_due_date", "status", "notes"},
    "appointments": {"scheduled_at", "reason", "vet_name", "location", "status", "notes"},
    "feeding_schedules": {"label", "time_of_day", "grace_minutes", "active"},
}


def _to_sql_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return to_db(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return int(value)
    return value


class Repository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # -- generic helpers ---------------------------------------------------
    def _insert(self, table: str, values: dict[str, Any]) -> int:
        cols = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        cur = self.conn.execute(
            f"INSERT INTO {table} ({cols}) VALUES ({marks})",
            [_to_sql_value(v) for v in values.values()],
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def _update(self, table: str, row_id: int, values: dict[str, Any]) -> bool:
        allowed = _UPDATABLE[table]
        unknown = set(values) - allowed
        if unknown:
            raise ValueError(f"cannot update {sorted(unknown)} on {table}")
        if not values:
            return self._exists(table, row_id)
        assignments = ", ".join(f"{col} = ?" for col in values)
        cur = self.conn.execute(
            f"UPDATE {table} SET {assignments} WHERE id = ?",
            [*(_to_sql_value(v) for v in values.values()), row_id],
        )
        self.conn.commit()
        return cur.rowcount > 0

    def _delete(self, table: str, row_id: int) -> bool:
        cur = self.conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def _exists(self, table: str, row_id: int) -> bool:
        return self.conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (row_id,)).fetchone() is not None

    # -- dogs --------------------------------------------------------------
    def create_dog(
        self,
        *,
        name: str,
        birth_date: date,
        created_at: datetime,
        breed: str | None = None,
        sex: str | None = None,
        color: str | None = None,
        notes: str | None = None,
        walk_threshold_hours: float = 5.0,
    ) -> int:
        return self._insert(
            "dogs",
            {
                "name": name,
                "breed": breed,
                "sex": sex,
                "birth_date": birth_date,
                "color": color,
                "notes": notes,
                "walk_threshold_hours": walk_threshold_hours,
                "created_at": created_at,
            },
        )

    def get_dog(self, dog_id: int) -> Dog | None:
        row = self.conn.execute("SELECT * FROM dogs WHERE id = ?", (dog_id,)).fetchone()
        return _dog(row) if row else None

    def list_dogs(self) -> list[Dog]:
        return [_dog(r) for r in self.conn.execute("SELECT * FROM dogs ORDER BY name COLLATE NOCASE, id")]

    def update_dog(self, dog_id: int, values: dict[str, Any]) -> bool:
        return self._update("dogs", dog_id, values)

    def delete_dog(self, dog_id: int) -> bool:
        return self._delete("dogs", dog_id)

    # -- weights -----------------------------------------------------------
    def add_weight(self, dog_id: int, weight_kg: float, measured_at: datetime, note: str | None = None) -> int:
        return self._insert(
            "weights", {"dog_id": dog_id, "weight_kg": weight_kg, "measured_at": measured_at, "note": note}
        )

    def list_weights(self, dog_id: int, limit: int = 100) -> list[Weight]:
        rows = self.conn.execute(
            "SELECT * FROM weights WHERE dog_id = ? ORDER BY measured_at DESC, id DESC LIMIT ?",
            (dog_id, limit),
        )
        return [_weight(r) for r in rows]

    def latest_weight(self, dog_id: int) -> Weight | None:
        weights = self.list_weights(dog_id, limit=1)
        return weights[0] if weights else None

    # -- walks -------------------------------------------------------------
    def add_walk(
        self, dog_id: int, walked_at: datetime, duration_minutes: int | None = None, note: str | None = None
    ) -> int:
        return self._insert(
            "walks",
            {"dog_id": dog_id, "walked_at": walked_at, "duration_minutes": duration_minutes, "note": note},
        )

    def list_walks(self, dog_id: int, limit: int = 20) -> list[Walk]:
        rows = self.conn.execute(
            "SELECT * FROM walks WHERE dog_id = ? ORDER BY walked_at DESC, id DESC LIMIT ?", (dog_id, limit)
        )
        return [_walk(r) for r in rows]

    def last_walk(self, dog_id: int, before: datetime | None = None) -> Walk | None:
        if before is None:
            walks = self.list_walks(dog_id, limit=1)
            return walks[0] if walks else None
        row = self.conn.execute(
            "SELECT * FROM walks WHERE dog_id = ? AND walked_at <= ? ORDER BY walked_at DESC, id DESC LIMIT 1",
            (dog_id, to_db(before)),
        ).fetchone()
        return _walk(row) if row else None

    # -- feeding -----------------------------------------------------------
    def add_feeding_schedule(
        self, dog_id: int, label: str, time_of_day: str, grace_minutes: int = 60, active: bool = True
    ) -> int:
        normalized = format_hhmm(parse_hhmm(time_of_day))
        return self._insert(
            "feeding_schedules",
            {
                "dog_id": dog_id,
                "label": label,
                "time_of_day": normalized,
                "grace_minutes": grace_minutes,
                "active": active,
            },
        )

    def get_feeding_schedule(self, schedule_id: int) -> FeedingSchedule | None:
        row = self.conn.execute("SELECT * FROM feeding_schedules WHERE id = ?", (schedule_id,)).fetchone()
        return _schedule(row) if row else None

    def list_feeding_schedules(self, dog_id: int, active_only: bool = False) -> list[FeedingSchedule]:
        sql = "SELECT * FROM feeding_schedules WHERE dog_id = ?"
        if active_only:
            sql += " AND active = 1"
        sql += " ORDER BY time_of_day, id"
        return [_schedule(r) for r in self.conn.execute(sql, (dog_id,))]

    def update_feeding_schedule(self, schedule_id: int, values: dict[str, Any]) -> bool:
        if "time_of_day" in values and values["time_of_day"] is not None:
            values = {**values, "time_of_day": format_hhmm(parse_hhmm(values["time_of_day"]))}
        return self._update("feeding_schedules", schedule_id, values)

    def delete_feeding_schedule(self, schedule_id: int) -> bool:
        return self._delete("feeding_schedules", schedule_id)

    def add_meal(
        self,
        dog_id: int,
        fed_at: datetime,
        schedule_id: int | None = None,
        amount_grams: int | None = None,
        note: str | None = None,
    ) -> int:
        return self._insert(
            "meals",
            {
                "dog_id": dog_id,
                "fed_at": fed_at,
                "schedule_id": schedule_id,
                "amount_grams": amount_grams,
                "note": note,
            },
        )

    def list_meals_between(self, dog_id: int, start: datetime, end: datetime) -> list[Meal]:
        rows = self.conn.execute(
            "SELECT * FROM meals WHERE dog_id = ? AND fed_at >= ? AND fed_at < ? ORDER BY fed_at, id",
            (dog_id, to_db(start), to_db(end)),
        )
        return [_meal(r) for r in rows]

    def list_meals(self, dog_id: int, limit: int = 20) -> list[Meal]:
        rows = self.conn.execute(
            "SELECT * FROM meals WHERE dog_id = ? ORDER BY fed_at DESC, id DESC LIMIT ?", (dog_id, limit)
        )
        return [_meal(r) for r in rows]

    # -- health ------------------------------------------------------------
    def add_health_record(
        self,
        dog_id: int,
        *,
        kind: str,
        title: str,
        record_date: date,
        created_at: datetime,
        next_due_date: date | None = None,
        status: str = "active",
        notes: str | None = None,
    ) -> int:
        return self._insert(
            "health_records",
            {
                "dog_id": dog_id,
                "kind": kind,
                "title": title,
                "record_date": record_date,
                "next_due_date": next_due_date,
                "status": status,
                "notes": notes,
                "created_at": created_at,
            },
        )

    def get_health_record(self, record_id: int) -> HealthRecord | None:
        row = self.conn.execute("SELECT * FROM health_records WHERE id = ?", (record_id,)).fetchone()
        return _health(row) if row else None

    def list_health_records(self, dog_id: int, kind: str | None = None) -> list[HealthRecord]:
        sql, params = "SELECT * FROM health_records WHERE dog_id = ?", [dog_id]
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        sql += " ORDER BY record_date DESC, id DESC"
        return [_health(r) for r in self.conn.execute(sql, params)]

    def update_health_record(self, record_id: int, values: dict[str, Any]) -> bool:
        return self._update("health_records", record_id, values)

    def delete_health_record(self, record_id: int) -> bool:
        return self._delete("health_records", record_id)

    # -- appointments ------------------------------------------------------
    def add_appointment(
        self,
        dog_id: int,
        *,
        scheduled_at: datetime,
        reason: str,
        created_at: datetime,
        vet_name: str | None = None,
        location: str | None = None,
        status: str = "scheduled",
        notes: str | None = None,
    ) -> int:
        return self._insert(
            "appointments",
            {
                "dog_id": dog_id,
                "scheduled_at": scheduled_at,
                "reason": reason,
                "vet_name": vet_name,
                "location": location,
                "status": status,
                "notes": notes,
                "created_at": created_at,
            },
        )

    def get_appointment(self, appointment_id: int) -> Appointment | None:
        row = self.conn.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
        return _appointment(row) if row else None

    def list_appointments(self, dog_id: int) -> list[Appointment]:
        rows = self.conn.execute(
            "SELECT * FROM appointments WHERE dog_id = ? ORDER BY scheduled_at, id", (dog_id,)
        )
        return [_appointment(r) for r in rows]

    def update_appointment(self, appointment_id: int, values: dict[str, Any]) -> bool:
        return self._update("appointments", appointment_id, values)

    def delete_appointment(self, appointment_id: int) -> bool:
        return self._delete("appointments", appointment_id)

    # -- push subscriptions ------------------------------------------------
    def upsert_push_subscription(
        self, endpoint: str, p256dh: str, auth: str, user_agent: str | None, created_at: datetime
    ) -> int:
        self.conn.execute(
            """
            INSERT INTO push_subscriptions (endpoint, p256dh, auth, user_agent, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET p256dh = excluded.p256dh, auth = excluded.auth,
                                                user_agent = excluded.user_agent
            """,
            (endpoint, p256dh, auth, user_agent, to_db(created_at)),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT id FROM push_subscriptions WHERE endpoint = ?", (endpoint,)).fetchone()
        return int(row["id"])

    def list_push_subscriptions(self) -> list[PushSubscription]:
        rows = self.conn.execute("SELECT * FROM push_subscriptions ORDER BY id")
        return [PushSubscription(r["id"], r["endpoint"], r["p256dh"], r["auth"], r["user_agent"]) for r in rows]

    def delete_push_subscription(self, endpoint: str) -> bool:
        cur = self.conn.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (endpoint,))
        self.conn.commit()
        return cur.rowcount > 0

    # -- notification log (dedup / cooldown) -------------------------------
    def last_notification_at(self, rule: str, dog_id: int | None, ref_key: str) -> datetime | None:
        row = self.conn.execute(
            """
            SELECT sent_at FROM notification_log
            WHERE rule = ? AND dog_id IS ? AND ref_key = ?
            ORDER BY sent_at DESC LIMIT 1
            """,
            (rule, dog_id, ref_key),
        ).fetchone()
        return from_db(row["sent_at"]) if row else None

    def log_notification(
        self,
        *,
        rule: str,
        dog_id: int | None,
        ref_key: str,
        title: str,
        body: str,
        channels: list[dict[str, Any]],
        sent_at: datetime,
    ) -> int:
        return self._insert(
            "notification_log",
            {
                "rule": rule,
                "dog_id": dog_id,
                "ref_key": ref_key,
                "title": title,
                "body": body,
                "channels": json.dumps(channels, ensure_ascii=False),
                "sent_at": sent_at,
            },
        )

    def list_notifications(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM notification_log ORDER BY sent_at DESC, id DESC LIMIT ?", (limit,)
        )
        result = []
        for r in rows:
            item = dict(r)
            item["channels"] = json.loads(item["channels"])
            item["sent_at"] = from_db(item["sent_at"])
            result.append(item)
        return result
