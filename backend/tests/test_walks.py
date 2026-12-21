from datetime import timedelta

from app.services.care import walk_status
from app.services.reminders import RULE_WALK_OVERDUE, evaluate_dog

from .conftest import NOW


def test_exactly_threshold_is_not_overdue():
    status = walk_status(NOW - timedelta(hours=5), NOW, 5)
    assert status.overdue is False
    assert status.minutes_since == 300


def test_just_over_threshold_is_overdue():
    assert walk_status(NOW - timedelta(hours=5, minutes=1), NOW, 5).overdue is True


def test_recent_walk_not_overdue():
    status = walk_status(NOW - timedelta(minutes=45), NOW, 5)
    assert (status.overdue, status.minutes_since) == (False, 45)


def test_no_walk_at_all_is_overdue():
    status = walk_status(None, NOW, 5)
    assert status.overdue is True and status.minutes_since is None


def _walk_reminders(repo, dog, settings, now=NOW):
    return [r for r in evaluate_dog(repo, dog, now, settings) if r.rule == RULE_WALK_OVERDUE]


def test_overdue_walk_creates_reminder_keyed_by_last_walk(repo, make_dog, settings):
    dog = make_dog()
    walk_id = repo.add_walk(dog.id, NOW - timedelta(hours=6))
    [reminder] = _walk_reminders(repo, dog, settings)
    assert reminder.ref_key == f"walk:{walk_id}"
    assert "6:00" in reminder.body
    assert reminder.cooldown == timedelta(minutes=settings.walk_reminder_cooldown_minutes)


def test_recent_walk_creates_no_reminder(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=6))
    repo.add_walk(dog.id, NOW - timedelta(hours=1))  # latest walk wins
    assert _walk_reminders(repo, dog, settings) == []


def test_future_dated_walk_is_ignored_for_last_walk(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=7))
    repo.add_walk(dog.id, NOW + timedelta(hours=1))
    assert len(_walk_reminders(repo, dog, settings)) == 1


def test_per_dog_threshold(repo, make_dog, settings):
    puppy = make_dog("Puppy", threshold=3)
    repo.add_walk(puppy.id, NOW - timedelta(hours=3, minutes=30))
    assert len(_walk_reminders(repo, puppy, settings)) == 1


def test_new_dog_without_walks_gets_grace_period(repo, make_dog, settings):
    fresh = make_dog("Fresh", created=NOW - timedelta(hours=2))
    assert _walk_reminders(repo, fresh, settings) == []
    old = make_dog("Old", created=NOW - timedelta(hours=8))
    [reminder] = _walk_reminders(repo, old, settings)
    assert reminder.ref_key == "walk:none"
