"""Seed two sample dogs with realistic, time-relative data so the UI is usable immediately.

    python scripts/seed.py            # adds the sample dogs if the DB has no dogs
    python scripts/seed.py --reset    # wipes ALL data first, then seeds

Data is generated relative to "now", so the dashboard always shows a mix of
states: one dog overdue for a walk, a vaccine due tomorrow, a vet visit in ~30h.
"""

import argparse
from datetime import date, datetime, time, timedelta

import _bootstrap  # noqa: F401

from app.config import get_settings
from app.db import connect, init_db
from app.repository import Repository
from app.timeutil import utcnow

TABLES = (
    "notification_log", "push_subscriptions", "appointments", "health_records",
    "meals", "feeding_schedules", "walks", "weights", "dogs",
)


def seed(repo: Repository, now: datetime, tz) -> list[int]:
    today = now.astimezone(tz).date()
    local_at = lambda d, hh, mm=0: datetime.combine(d, time(hh, mm), tzinfo=tz)  # noqa: E731

    # --- Luka: adult Labrador, walk overdue, rabies vaccine due tomorrow ---------
    luka = repo.create_dog(
        name="לוקה", breed="לברדור רטריבר", sex="male", color="זהוב",
        birth_date=date(2021, 3, 14), walk_threshold_hours=5,
        notes="אוהב לשחות. רגיש לעוף.", created_at=now - timedelta(days=120),
    )
    breakfast = repo.add_feeding_schedule(luka, "בוקר", "07:30", 60)
    repo.add_feeding_schedule(luka, "ערב", "18:30", 60)
    for weeks_ago, kg in [(20, 30.8), (16, 31.2), (12, 31.0), (8, 31.6), (4, 31.9), (0, 32.1)]:
        repo.add_weight(luka, kg, now - timedelta(weeks=weeks_ago, hours=2))
    repo.add_walk(luka, now - timedelta(hours=6, minutes=20), 40, "פארק הירקון")
    repo.add_walk(luka, now - timedelta(hours=26), 30)
    if now >= local_at(today, 7, 30):
        repo.add_meal(luka, local_at(today, 7, 40), breakfast, 300)
    repo.add_health_record(luka, kind="vaccine", title="כלבת", record_date=today - timedelta(days=364),
                           next_due_date=today + timedelta(days=1), created_at=now)
    repo.add_health_record(luka, kind="vaccine", title="משושה (DHPP)", record_date=today - timedelta(days=200),
                           next_due_date=today + timedelta(days=165), created_at=now)
    repo.add_health_record(luka, kind="illness", title="דלקת אוזניים", record_date=today - timedelta(days=3),
                           status="active", notes="טיפות פעמיים ביום, 7 ימים", created_at=now)
    repo.add_appointment(luka, scheduled_at=now + timedelta(hours=30), reason="ביקורת אוזניים",
                         vet_name="ד\"ר מיכל לוי", location="מרפאת הכרמל", created_at=now)

    # --- Bell: young Shih Tzu, walked recently, three meals a day ---------------
    bell = repo.create_dog(
        name="בל", breed="שי-טסו", sex="female", color="לבן-חום",
        birth_date=date(2024, 8, 2), walk_threshold_hours=5,
        notes="מפחדת מרעשים חזקים.", created_at=now - timedelta(days=60),
    )
    repo.add_feeding_schedule(bell, "בוקר", "08:00", 60)
    repo.add_feeding_schedule(bell, "צהריים", "13:00", 90)
    repo.add_feeding_schedule(bell, "ערב", "19:00", 60)
    for weeks_ago, kg in [(8, 4.9), (6, 5.1), (4, 5.4), (2, 5.6), (0, 5.8)]:
        repo.add_weight(bell, kg, now - timedelta(weeks=weeks_ago, hours=1))
    repo.add_walk(bell, now - timedelta(hours=1, minutes=45), 20)
    for hh, mm in [(8, 5), (13, 10), (19, 0)]:
        if now >= local_at(today, hh, mm):
            repo.add_meal(bell, local_at(today, hh, mm), None, 60)
    repo.add_health_record(bell, kind="vaccine", title="משושה (DHPP)", record_date=today - timedelta(days=30),
                           next_due_date=today + timedelta(days=335), created_at=now)
    repo.add_health_record(bell, kind="vaccine", title="תילוע", record_date=today - timedelta(days=95),
                           next_due_date=today - timedelta(days=5), created_at=now)
    repo.add_health_record(bell, kind="checkup", title="בדיקה שגרתית", record_date=today - timedelta(days=30),
                           status="resolved", notes="הכל תקין", created_at=now)
    repo.add_appointment(bell, scheduled_at=now + timedelta(days=12), reason="עיקור — שיחת ייעוץ",
                         vet_name="ד\"ר אבי כהן", location="וטרינר השכונה", created_at=now)
    return [luka, bell]


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed PawTrack with sample dogs")
    parser.add_argument("--reset", action="store_true", help="delete all existing data first")
    parser.add_argument("--db", help="override PAWTRACK_DB_PATH")
    args = parser.parse_args()

    settings = get_settings()
    conn = connect(args.db or settings.database_path)
    init_db(conn)
    repo = Repository(conn)
    if args.reset:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")
        conn.commit()
    elif repo.list_dogs():
        print("Database already has dogs; use --reset to wipe and reseed.")
        return
    ids = seed(repo, utcnow(), settings.tz)
    conn.close()
    print(f"Seeded {len(ids)} dogs (ids {ids}).")


if __name__ == "__main__":
    main()
