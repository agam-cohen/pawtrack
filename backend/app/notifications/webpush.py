"""Web Push channel (VAPID).

Real delivery needs ``VAPID_PUBLIC_KEY`` / ``VAPID_PRIVATE_KEY`` and the optional
``pywebpush`` package. Without them the channel runs in dry-run mode and only logs.
Generate a key pair locally with ``python scripts/generate_vapid_keys.py``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from ..models import PushSubscription
from .base import DeliveryResult, Notification

log = logging.getLogger("pawtrack.notifications.webpush")


class SubscriptionStore:
    """Minimal interface the channel needs (implemented by ``Repository``)."""

    def list_push_subscriptions(self) -> list[PushSubscription]: ...  # pragma: no cover

    def delete_push_subscription(self, endpoint: str) -> bool: ...  # pragma: no cover


def _default_sender() -> Callable[..., Any] | None:
    try:
        from pywebpush import webpush  # type: ignore[import-not-found]
    except ImportError:
        return None
    return webpush


class WebPushChannel:
    name = "webpush"

    def __init__(
        self,
        store: SubscriptionStore,
        *,
        vapid_private_key: str | None,
        vapid_subject: str,
        sender: Callable[..., Any] | None = None,
    ):
        self.store = store
        self.vapid_private_key = vapid_private_key
        self.vapid_subject = vapid_subject
        self.sender = sender if sender is not None else _default_sender()

    @property
    def dry_run(self) -> bool:
        return not (self.vapid_private_key and self.sender)

    def send(self, notification: Notification) -> DeliveryResult:
        subscriptions = self.store.list_push_subscriptions()
        payload = json.dumps(
            {"title": notification.title, "body": notification.body, "url": notification.url, "tag": notification.tag},
            ensure_ascii=False,
        )
        if self.dry_run:
            log.info("[dry-run] web push to %d subscription(s): %s", len(subscriptions), payload)
            return DeliveryResult(self.name, ok=True, dry_run=True, detail=f"{len(subscriptions)} subscription(s)")
        if not subscriptions:
            return DeliveryResult(self.name, ok=False, detail="no push subscriptions")

        delivered, errors = 0, []
        for sub in subscriptions:
            try:
                self.sender(
                    subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=payload,
                    vapid_private_key=self.vapid_private_key,
                    vapid_claims={"sub": self.vapid_subject},
                    ttl=60 * 60,
                )
                delivered += 1
            except Exception as exc:  # pywebpush raises WebPushException
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (404, 410):  # subscription expired or revoked
                    self.store.delete_push_subscription(sub.endpoint)
                    errors.append(f"removed expired subscription ({status})")
                else:
                    log.warning("web push failed for %s: %s", sub.endpoint[:60], exc)
                    errors.append(str(exc)[:200])
        return DeliveryResult(
            self.name,
            ok=delivered > 0,
            detail=f"delivered {delivered}/{len(subscriptions)}" + (f"; {'; '.join(errors)}" if errors else ""),
        )
