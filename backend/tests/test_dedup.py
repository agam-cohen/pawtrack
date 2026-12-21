"""Deduplication / cooldown behaviour of the scheduled checker."""

from datetime import timedelta

from app.notifications import DeliveryResult, NotificationService
from app.scheduler.checker import run_check
from app.services.reminders import RULE_VACCINE_OVERDUE, RULE_WALK_OVERDUE

from .conftest import NOW


class RecordingChannel:
    name = "recording"

    def __init__(self, ok=True):
        self.ok = ok
        self.sent = []

    def send(self, notification):
        self.sent.append(notification)
        return DeliveryResult(self.name, ok=self.ok)


def check(repo, settings, now, channel, **kw):
    return run_check(repo, settings, NotificationService([channel]), now=now, **kw)


def test_same_reminder_is_not_resent(repo, make_dog, settings):
    dog = make_dog(schedules=[("בוקר", "07:30", 60)])
    repo.add_walk(dog.id, NOW - timedelta(hours=1))
    channel = RecordingChannel()
    first = check(repo, settings, NOW, channel)
    second = check(repo, settings, NOW + timedelta(minutes=5), channel)
    assert len(first.sent) == 1 and len(channel.sent) == 1
    assert second.sent == [] and len(second.suppressed) == 1


def test_walk_reminder_repeats_only_after_cooldown(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=6))
    channel = RecordingChannel()
    cooldown = timedelta(minutes=settings.walk_reminder_cooldown_minutes)

    assert len(check(repo, settings, NOW, channel).sent) == 1
    assert check(repo, settings, NOW + cooldown - timedelta(minutes=1), channel).sent == []
    assert len(check(repo, settings, NOW + cooldown, channel).sent) == 1
    assert [n.title for n in channel.sent].count(channel.sent[0].title) == 2


def test_new_walk_resets_identity(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=6))
    channel = RecordingChannel()
    check(repo, settings, NOW, channel)
    # Dog is walked, then becomes overdue again later: new last-walk id -> new reminder,
    # even though the old reminder's cooldown hasn't elapsed.
    repo.add_walk(dog.id, NOW + timedelta(minutes=10))
    later = NOW + timedelta(hours=5, minutes=20)
    report = check(repo, settings, later, channel)
    assert [s.reminder.rule for s in report.sent] == [RULE_WALK_OVERDUE]


def test_overdue_vaccine_daily_cooldown(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW)  # keep walk rule quiet
    repo.add_health_record(dog.id, kind="vaccine", title="Rabies", record_date=NOW.date() - timedelta(days=400),
                           next_due_date=NOW.date() - timedelta(days=3), created_at=NOW)
    channel = RecordingChannel()
    sent_rules = lambda r: [s.reminder.rule for s in r.sent if s.reminder.rule != RULE_WALK_OVERDUE]  # noqa: E731
    assert sent_rules(check(repo, settings, NOW, channel)) == [RULE_VACCINE_OVERDUE]
    assert sent_rules(check(repo, settings, NOW + timedelta(hours=3), channel)) == []
    assert sent_rules(check(repo, settings, NOW + timedelta(hours=24), channel)) == [RULE_VACCINE_OVERDUE]


def test_failed_delivery_is_not_logged_and_retries(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=6))
    failing = RecordingChannel(ok=False)
    report = check(repo, settings, NOW, failing)
    assert report.sent == [] and len(report.failed) == 1
    assert repo.list_notifications() == []
    retry = check(repo, settings, NOW + timedelta(minutes=5), RecordingChannel())
    assert len(retry.sent) == 1


def test_dry_run_sends_and_logs_nothing(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=6))
    channel = RecordingChannel()
    report = check(repo, settings, NOW, channel, dry_run=True)
    assert len(report.sent) == 1 and channel.sent == []
    assert repo.list_notifications() == []


def test_log_records_channel_results(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=6))
    check(repo, settings, NOW, RecordingChannel())
    [entry] = repo.list_notifications()
    assert entry["rule"] == RULE_WALK_OVERDUE and entry["dog_id"] == dog.id
    assert entry["channels"] == [{"channel": "recording", "ok": True, "dry_run": False, "detail": ""}]


def test_deleting_dog_cascades_log(repo, make_dog, settings):
    dog = make_dog()
    repo.add_walk(dog.id, NOW - timedelta(hours=6))
    check(repo, settings, NOW, RecordingChannel())
    repo.delete_dog(dog.id)
    assert repo.list_notifications() == []
