"""Notification service: fans a notification out to every configured channel."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from ..config import Settings
from .base import DeliveryResult, Notification, NotificationChannel
from .email import EmailChannel, ResendTransport, SmtpTransport
from .webpush import SubscriptionStore, WebPushChannel

log = logging.getLogger("pawtrack.notifications")

__all__ = [
    "DeliveryResult",
    "Notification",
    "NotificationChannel",
    "NotificationService",
    "build_notification_service",
]


class NotificationService:
    def __init__(self, channels: Sequence[NotificationChannel]):
        self.channels = list(channels)

    def send(self, notification: Notification) -> list[DeliveryResult]:
        results = []
        for channel in self.channels:
            try:
                results.append(channel.send(notification))
            except Exception as exc:  # a broken channel must never break the others
                log.exception("channel %s crashed", channel.name)
                results.append(DeliveryResult(channel.name, ok=False, detail=f"crashed: {exc}"))
        return results


def build_notification_service(settings: Settings, store: SubscriptionStore) -> NotificationService:
    if settings.resend_api_key:
        transport = ResendTransport(settings.resend_api_key)
    elif settings.smtp_host:
        transport = SmtpTransport(
            settings.smtp_host, settings.smtp_port, settings.smtp_user, settings.smtp_password, settings.smtp_starttls
        )
    else:
        transport = None
    return NotificationService(
        [
            WebPushChannel(
                store, vapid_private_key=settings.vapid_private_key, vapid_subject=settings.vapid_subject
            ),
            EmailChannel(
                transport=transport,
                sender=settings.email_from,
                recipients=list(settings.email_to),
                base_url=settings.app_base_url,
            ),
        ]
    )
