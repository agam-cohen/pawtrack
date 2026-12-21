"""Channel-agnostic notification types."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True)
class Notification:
    title: str
    body: str
    url: str = "/"
    tag: str | None = None  # same tag replaces an earlier notification on the device


@dataclass(frozen=True)
class DeliveryResult:
    channel: str
    ok: bool
    dry_run: bool = False
    detail: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


class NotificationChannel(Protocol):
    name: str

    def send(self, notification: Notification) -> DeliveryResult: ...
