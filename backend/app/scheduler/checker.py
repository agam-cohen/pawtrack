"""One reminder-check pass: evaluate rules, dedup against the log, send, record."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

from ..config import Settings
from ..notifications import NotificationService, build_notification_service
from ..repository import Repository
from ..services.reminders import Reminder, evaluate_all, is_due
from ..timeutil import utcnow
from ..notifications.base import Notification

log = logging.getLogger("pawtrack.scheduler")


@dataclass
class SentReminder:
    reminder: Reminder
    results: list[dict]


@dataclass
class CheckReport:
    checked_at: datetime
    evaluated: int = 0
    sent: list[SentReminder] = field(default_factory=list)
    suppressed: list[Reminder] = field(default_factory=list)  # dedup / cooldown
    failed: list[SentReminder] = field(default_factory=list)  # every channel failed -> retried next run

    def summary(self) -> dict:
        return {
            "checked_at": self.checked_at.isoformat(),
            "evaluated": self.evaluated,
            "sent": [
                {"rule": s.reminder.rule, "dog": s.reminder.dog_name, "title": s.reminder.title,
                 "body": s.reminder.body, "channels": s.results}
                for s in self.sent
            ],
            "suppressed": [{"rule": r.rule, "dog": r.dog_name, "ref_key": r.ref_key} for r in self.suppressed],
            "failed": [{"rule": s.reminder.rule, "dog": s.reminder.dog_name, "channels": s.results} for s in self.failed],
        }


def run_check(
    repo: Repository,
    settings: Settings,
    service: NotificationService | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
) -> CheckReport:
    """Run all reminder rules once.

    ``dry_run=True`` evaluates and reports what *would* be sent without sending
    anything or touching the notification log.
    """
    now = now or utcnow()
    service = service or build_notification_service(settings, repo)
    report = CheckReport(checked_at=now)

    reminders = evaluate_all(repo, now, settings)
    report.evaluated = len(reminders)
    for reminder in reminders:
        if not is_due(repo, reminder, now):
            report.suppressed.append(reminder)
            continue
        if dry_run:
            report.sent.append(SentReminder(reminder, [{"channel": "none", "ok": True, "dry_run": True,
                                                         "detail": "check --dry-run"}]))
            continue

        notification = Notification(
            title=reminder.title,
            body=reminder.body,
            url=reminder.url,
            tag=f"{reminder.rule}:{reminder.dog_id}",
        )
        results = [r.as_dict() for r in service.send(notification)]
        if any(r["ok"] for r in results):
            repo.log_notification(
                rule=reminder.rule,
                dog_id=reminder.dog_id,
                ref_key=reminder.ref_key,
                title=reminder.title,
                body=reminder.body,
                channels=results,
                sent_at=now,
            )
            report.sent.append(SentReminder(reminder, results))
        else:
            report.failed.append(SentReminder(reminder, results))

    log.info(
        "reminder check: %d evaluated, %d sent, %d suppressed, %d failed",
        report.evaluated, len(report.sent), len(report.suppressed), len(report.failed),
    )
    return report
