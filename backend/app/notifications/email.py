"""Email channel with pluggable transports: SMTP, Resend HTTP API, or dry-run logging."""

from __future__ import annotations

import html
import json
import logging
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage
from typing import Protocol

from .base import DeliveryResult, Notification

log = logging.getLogger("pawtrack.notifications.email")


class EmailTransport(Protocol):
    name: str

    def send(self, *, sender: str, to: list[str], subject: str, text: str, html_body: str) -> None: ...


class SmtpTransport:
    name = "smtp"

    def __init__(self, host: str, port: int, user: str | None, password: str | None, starttls: bool = True):
        self.host, self.port, self.user, self.password, self.starttls = host, port, user, password, starttls

    def send(self, *, sender: str, to: list[str], subject: str, text: str, html_body: str) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender, ", ".join(to), subject
        msg.set_content(text)
        msg.add_alternative(html_body, subtype="html")
        if self.port == 465:
            with smtplib.SMTP_SSL(self.host, self.port, context=ssl.create_default_context(), timeout=20) as smtp:
                self._login_and_send(smtp, msg)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=20) as smtp:
                if self.starttls:
                    smtp.starttls(context=ssl.create_default_context())
                self._login_and_send(smtp, msg)

    def _login_and_send(self, smtp: smtplib.SMTP, msg: EmailMessage) -> None:
        if self.user and self.password:
            smtp.login(self.user, self.password)
        smtp.send_message(msg)


class ResendTransport:
    """https://resend.com — POST /emails with a bearer API key."""

    name = "resend"
    endpoint = "https://api.resend.com/emails"

    def __init__(self, api_key: str):
        self.api_key = api_key

    def send(self, *, sender: str, to: list[str], subject: str, text: str, html_body: str) -> None:
        body = json.dumps({"from": sender, "to": to, "subject": subject, "text": text, "html": html_body}).encode()
        req = urllib.request.Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 (fixed https endpoint)
            if resp.status >= 300:
                raise RuntimeError(f"Resend returned HTTP {resp.status}")


def render_html(notification: Notification, base_url: str) -> str:
    link = base_url.rstrip("/") + notification.url
    return f"""<!doctype html><html dir="rtl" lang="he"><body style="font-family:Arial,sans-serif;background:#f7f5ef;padding:24px">
<div style="max-width:480px;margin:auto;background:#fff;border-radius:14px;padding:24px;border:1px solid #e7e5df">
<h2 style="margin:0 0 8px;color:#2f3a45">{html.escape(notification.title)}</h2>
<p style="color:#4b5563;font-size:16px">{html.escape(notification.body)}</p>
<a href="{html.escape(link)}" style="display:inline-block;margin-top:12px;background:#7fb3d5;color:#fff;padding:10px 18px;border-radius:10px;text-decoration:none">פתח את PawTrack</a>
</div></body></html>"""


class EmailChannel:
    name = "email"

    def __init__(self, *, transport: EmailTransport | None, sender: str, recipients: list[str], base_url: str):
        self.transport = transport
        self.sender = sender
        self.recipients = recipients
        self.base_url = base_url

    @property
    def dry_run(self) -> bool:
        return self.transport is None or not self.recipients

    def send(self, notification: Notification) -> DeliveryResult:
        text = f"{notification.body}\n\n{self.base_url.rstrip('/')}{notification.url}"
        if self.dry_run:
            log.info("[dry-run] email to %s | %s | %s", self.recipients or "<no recipients>", notification.title, notification.body)
            return DeliveryResult(self.name, ok=True, dry_run=True, detail="email not configured; logged only")
        try:
            self.transport.send(
                sender=self.sender,
                to=self.recipients,
                subject=notification.title,
                text=text,
                html_body=render_html(notification, self.base_url),
            )
        except Exception as exc:
            log.warning("email via %s failed: %s", self.transport.name, exc)
            return DeliveryResult(self.name, ok=False, detail=f"{self.transport.name}: {str(exc)[:200]}")
        return DeliveryResult(self.name, ok=True, detail=f"sent via {self.transport.name} to {len(self.recipients)}")
