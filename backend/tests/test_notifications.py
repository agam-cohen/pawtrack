from datetime import timedelta

from app.config import Settings
from app.notifications import Notification, NotificationService, build_notification_service
from app.notifications.email import EmailChannel, ResendTransport, SmtpTransport
from app.notifications.webpush import WebPushChannel

from .conftest import NOW

N = Notification(title="🐾 טיול", body="הגיע הזמן", url="/#dog-1", tag="walk_overdue:1")


class PushError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.response = type("R", (), {"status_code": status})()


def subscribe(repo, endpoint):
    repo.upsert_push_subscription(endpoint, "p256dh-key", "auth-key", "test", NOW)


def test_webpush_dry_run_without_keys(repo):
    subscribe(repo, "https://push.example/1")
    result = WebPushChannel(repo, vapid_private_key=None, vapid_subject="mailto:x@y.z").send(N)
    assert result.ok and result.dry_run


def test_webpush_delivers_and_prunes_expired(repo):
    subscribe(repo, "https://push.example/ok")
    subscribe(repo, "https://push.example/gone")
    calls = []

    def sender(*, subscription_info, data, vapid_private_key, vapid_claims, ttl):
        calls.append((subscription_info["endpoint"], data))
        if subscription_info["endpoint"].endswith("gone"):
            raise PushError(410)

    result = WebPushChannel(repo, vapid_private_key="k", vapid_subject="mailto:x@y.z", sender=sender).send(N)
    assert result.ok and not result.dry_run
    assert "delivered 1/2" in result.detail
    assert [s.endpoint for s in repo.list_push_subscriptions()] == ["https://push.example/ok"]
    assert '"url": "/#dog-1"' in calls[0][1]


def test_webpush_without_subscriptions_fails(repo):
    result = WebPushChannel(repo, vapid_private_key="k", vapid_subject="s", sender=lambda **_: None).send(N)
    assert not result.ok


def test_subscription_upsert_is_idempotent(repo):
    subscribe(repo, "https://push.example/1")
    subscribe(repo, "https://push.example/1")
    assert len(repo.list_push_subscriptions()) == 1


class FakeTransport:
    name = "fake"

    def __init__(self, fail=False):
        self.fail = fail
        self.messages = []

    def send(self, **message):
        if self.fail:
            raise OSError("smtp down")
        self.messages.append(message)


def test_email_dry_run_when_unconfigured():
    result = EmailChannel(transport=None, sender="a@b.c", recipients=["me@x.y"], base_url="http://x").send(N)
    assert result.ok and result.dry_run


def test_email_sends_html_and_text():
    transport = FakeTransport()
    result = EmailChannel(transport=transport, sender="a@b.c", recipients=["me@x.y"], base_url="http://app").send(N)
    assert result.ok and not result.dry_run
    [msg] = transport.messages
    assert msg["subject"] == N.title and msg["to"] == ["me@x.y"]
    assert "http://app/#dog-1" in msg["text"] and 'dir="rtl"' in msg["html_body"]


def test_email_failure_reported():
    result = EmailChannel(transport=FakeTransport(fail=True), sender="a", recipients=["b"], base_url="x").send(N)
    assert not result.ok and "smtp down" in result.detail


def test_service_isolates_crashing_channel():
    class Boom:
        name = "boom"

        def send(self, n):
            raise RuntimeError("kaboom")

    ok = EmailChannel(transport=None, sender="a", recipients=[], base_url="x")
    results = NotificationService([Boom(), ok]).send(N)
    assert [r.ok for r in results] == [False, True]


def test_factory_picks_transport(repo):
    base = dict(database_path=":memory:", email_to=("me@x.y",))
    resend = build_notification_service(Settings(**base, resend_api_key="re_test"), repo)
    smtp = build_notification_service(Settings(**base, smtp_host="smtp.local"), repo)
    none = build_notification_service(Settings(database_path=":memory:"), repo)
    assert isinstance(resend.channels[1].transport, ResendTransport)
    assert isinstance(smtp.channels[1].transport, SmtpTransport)
    assert none.channels[1].dry_run and none.channels[0].dry_run


def test_cooldown_value_types():
    # Guard against accidental int cooldowns in settings arithmetic.
    s = Settings()
    assert timedelta(minutes=s.walk_reminder_cooldown_minutes) == timedelta(hours=3)
