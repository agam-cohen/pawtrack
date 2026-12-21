from datetime import timedelta

from app.models import FeedingSchedule, Meal
from app.services.care import assign_meals_to_slots, meal_day_status
from app.services.reminders import RULE_MEAL_MISSED, evaluate_dog
from app.timeutil import parse_hhmm

from .conftest import NOW, TZ, local

BREAKFAST = FeedingSchedule(1, 1, "breakfast", parse_hhmm("07:30"), 60)
LUNCH = FeedingSchedule(2, 1, "lunch", parse_hhmm("13:00"), 60)
DINNER = FeedingSchedule(3, 1, "dinner", parse_hhmm("19:00"), 60)
SCHEDULES = [BREAKFAST, LUNCH, DINNER]


def meal(mid, when, schedule_id=None):
    return Meal(mid, 1, when, schedule_id)


def states(day):
    return {s.label: s.state for s in day.slots}


def test_slots_split_at_midpoints():
    # breakfast/lunch midpoint = 10:15, lunch/dinner midpoint = 16:00
    meals = [meal(10, local(10, 0)), meal(11, local(10, 30)), meal(12, local(16, 30))]
    assert assign_meals_to_slots(SCHEDULES, meals, TZ) == {1: 10, 2: 11, 3: 12}


def test_explicit_schedule_link_wins_over_time():
    meals = [meal(20, local(9, 0), schedule_id=LUNCH.id)]
    assert assign_meals_to_slots(SCHEDULES, meals, TZ) == {LUNCH.id: 20}


def test_states_through_the_day():
    at = lambda h, m=0: meal_day_status(SCHEDULES, [], local(h, m), TZ)  # noqa: E731
    assert states(at(7, 0)) == {"breakfast": "upcoming", "lunch": "upcoming", "dinner": "upcoming"}
    assert states(at(8, 0))["breakfast"] == "pending"  # inside 60-min grace
    assert states(at(8, 30))["breakfast"] == "missed"  # grace ended exactly at 08:30
    assert states(at(12, 0)) == {"breakfast": "missed", "lunch": "upcoming", "dinner": "upcoming"}


def test_fed_meals_and_flags():
    day = meal_day_status(SCHEDULES, [meal(1, local(7, 40))], local(12, 0), TZ)
    assert states(day)["breakfast"] == "fed"
    assert day.ate_today and day.all_due_fed and day.missed == []


def test_no_meal_means_not_eaten():
    day = meal_day_status(SCHEDULES, [], local(9, 0), TZ)
    assert not day.ate_today
    assert not day.all_due_fed
    assert [s.label for s in day.missed] == ["breakfast"]


def test_inactive_schedule_ignored():
    inactive = FeedingSchedule(9, 1, "snack", parse_hhmm("09:00"), 0, active=False)
    day = meal_day_status([BREAKFAST, inactive], [meal(1, local(7, 35))], local(12, 0), TZ)
    assert [s.label for s in day.slots] == ["breakfast"]


# ------------------------------------------------- reminder integration ---


def _meal_reminders(repo, dog, settings, now=NOW):
    return [r for r in evaluate_dog(repo, dog, now, settings) if r.rule == RULE_MEAL_MISSED]


def test_missed_meal_reminder(repo, make_dog, settings):
    dog = make_dog(schedules=[("בוקר", "07:30", 60), ("ערב", "18:30", 60)])
    [reminder] = _meal_reminders(repo, dog, settings)  # NOW is 12:00 local
    schedule_id = repo.list_feeding_schedules(dog.id)[0].id
    assert reminder.ref_key == f"meal:{schedule_id}:2026-06-15"
    assert "07:30" in reminder.body
    assert reminder.cooldown is None  # once per meal per day


def test_logged_meal_clears_reminder(repo, make_dog, settings):
    dog = make_dog(schedules=[("בוקר", "07:30", 60)])
    repo.add_meal(dog.id, local(7, 45))
    assert _meal_reminders(repo, dog, settings) == []


def test_yesterdays_meal_does_not_count_today(repo, make_dog, settings):
    dog = make_dog(schedules=[("בוקר", "07:30", 60)])
    repo.add_meal(dog.id, local(7, 45) - timedelta(days=1))
    # 23:30 yesterday local is 20:30 UTC: must still be "yesterday" in local time.
    repo.add_meal(dog.id, local(23, 30) - timedelta(days=1))
    assert len(_meal_reminders(repo, dog, settings)) == 1


def test_window_closed_before_dog_was_added(repo, make_dog, settings):
    dog = make_dog(schedules=[("בוקר", "07:30", 60)], created=local(10, 0))
    assert _meal_reminders(repo, dog, settings) == []


def test_no_schedules_no_meal_reminders(repo, make_dog, settings):
    assert _meal_reminders(repo, make_dog(), settings) == []
