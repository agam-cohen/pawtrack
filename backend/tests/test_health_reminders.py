from datetime import timedelta

from app.services.reminders import (
    RULE_APPOINTMENT_UPCOMING,
    RULE_VACCINE_DUE,
    RULE_VACCINE_OVERDUE,
    evaluate_dog,
)

from .conftest import NOW

TODAY = NOW.date()


def rules(repo, dog, settings, rule):
    return [r for r in evaluate_dog(repo, dog, NOW, settings) if r.rule == rule]


def add_vaccine(repo, dog, title, given_days_ago, due_in_days, status="active"):
    return repo.add_health_record(
        dog.id, kind="vaccine", title=title, record_date=TODAY - timedelta(days=given_days_ago),
        next_due_date=TODAY + timedelta(days=due_in_days), status=status, created_at=NOW,
    )


def test_vaccine_due_within_48_hours(repo, make_dog, settings):
    dog = make_dog()
    rec = add_vaccine(repo, dog, "Rabies", 364, 1)
    [reminder] = rules(repo, dog, settings, RULE_VACCINE_DUE)
    assert reminder.ref_key == f"vaccine:{rec}:{(TODAY + timedelta(days=1)).isoformat()}"
    assert "מחר" in reminder.body


def test_vaccine_due_today_counts(repo, make_dog, settings):
    dog = make_dog()
    add_vaccine(repo, dog, "Rabies", 364, 0)
    assert len(rules(repo, dog, settings, RULE_VACCINE_DUE)) == 1


def test_vaccine_far_away_no_reminder(repo, make_dog, settings):
    dog = make_dog()
    add_vaccine(repo, dog, "DHPP", 10, 30)
    assert rules(repo, dog, settings, RULE_VACCINE_DUE) == []
    assert rules(repo, dog, settings, RULE_VACCINE_OVERDUE) == []


def test_vaccine_outside_window_by_days(repo, make_dog, settings):
    dog = make_dog()
    add_vaccine(repo, dog, "DHPP", 10, 3)  # local midnight in 2.5 days > 48h
    assert rules(repo, dog, settings, RULE_VACCINE_DUE) == []


def test_overdue_vaccine(repo, make_dog, settings):
    dog = make_dog()
    add_vaccine(repo, dog, "Deworming", 95, -5)
    [reminder] = rules(repo, dog, settings, RULE_VACCINE_OVERDUE)
    assert reminder.cooldown == timedelta(hours=settings.overdue_reminder_cooldown_hours)


def test_newer_dose_supersedes_older_record(repo, make_dog, settings):
    dog = make_dog()
    add_vaccine(repo, dog, "Rabies", 400, -35)   # old dose, would be overdue
    add_vaccine(repo, dog, "rabies ", 30, 335)   # renewed (title matched case-insensitively)
    assert rules(repo, dog, settings, RULE_VACCINE_OVERDUE) == []


def test_resolved_vaccine_ignored(repo, make_dog, settings):
    dog = make_dog()
    add_vaccine(repo, dog, "Lepto", 100, -1, status="resolved")
    assert rules(repo, dog, settings, RULE_VACCINE_OVERDUE) == []


def add_appt(repo, dog, hours_from_now, status="scheduled"):
    appt = repo.add_appointment(
        dog.id, scheduled_at=NOW + timedelta(hours=hours_from_now), reason="Checkup", created_at=NOW
    )
    if status != "scheduled":
        repo.update_appointment(appt, {"status": status})
    return appt


def test_appointment_within_48_hours(repo, make_dog, settings):
    dog = make_dog()
    appt = add_appt(repo, dog, 30)
    [reminder] = rules(repo, dog, settings, RULE_APPOINTMENT_UPCOMING)
    assert reminder.ref_key.startswith(f"appointment:{appt}:")
    assert reminder.cooldown is None


def test_appointment_outside_window_past_or_cancelled(repo, make_dog, settings):
    dog = make_dog()
    add_appt(repo, dog, 49)
    add_appt(repo, dog, -2)
    add_appt(repo, dog, 10, status="cancelled")
    add_appt(repo, dog, 12, status="done")
    assert rules(repo, dog, settings, RULE_APPOINTMENT_UPCOMING) == []


def test_rescheduled_appointment_gets_new_identity(repo, make_dog, settings):
    dog = make_dog()
    appt = add_appt(repo, dog, 30)
    [before] = rules(repo, dog, settings, RULE_APPOINTMENT_UPCOMING)
    repo.update_appointment(appt, {"scheduled_at": NOW + timedelta(hours=40)})
    [after] = rules(repo, dog, settings, RULE_APPOINTMENT_UPCOMING)
    assert before.ref_key != after.ref_key
