"""Application settings, read from environment variables with safe local defaults.

No secret has a default value: Web Push and email stay in dry-run mode until the
matching variables are set (see ``.env.example``).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

try:  # python-dotenv is optional; plain environment variables always work.
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    load_dotenv(BACKEND_DIR / ".env")
except ImportError:  # pragma: no cover
    pass


def _env_str(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _env_int(name: str, default: int) -> int:
    raw = _env_str(name)
    return int(raw) if raw is not None else default


def _env_float(name: str, default: float) -> float:
    raw = _env_str(name)
    return float(raw) if raw is not None else default


def _env_bool(name: str, default: bool) -> bool:
    raw = _env_str(name)
    if raw is None:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


def _env_list(name: str) -> tuple[str, ...]:
    raw = _env_str(name, "") or ""
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    database_path: str = str(BACKEND_DIR / "data" / "pawtrack.db")
    timezone: str = "Asia/Jerusalem"
    frontend_dir: str = str(REPO_ROOT / "frontend")
    cors_origins: tuple[str, ...] = ()

    # Reminder rules
    walk_overdue_hours: float = 5.0
    meal_grace_minutes: int = 60
    reminder_window_hours: int = 48
    walk_reminder_cooldown_minutes: int = 180
    overdue_reminder_cooldown_hours: int = 24
    scheduler_interval_seconds: int = 0  # 0 = in-app background loop disabled

    # Web Push (VAPID)
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str = "mailto:admin@localhost"

    # Email
    email_to: tuple[str, ...] = ()
    email_from: str = "PawTrack <pawtrack@localhost>"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = field(default=None, repr=False)
    smtp_starttls: bool = True
    resend_api_key: str | None = field(default=None, repr=False)

    app_base_url: str = "http://localhost:8000"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def web_push_configured(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)

    @property
    def email_configured(self) -> bool:
        return bool(self.email_to and (self.smtp_host or self.resend_api_key))


def load_settings() -> Settings:
    defaults = Settings()
    return Settings(
        database_path=_env_str("PAWTRACK_DB_PATH", defaults.database_path),
        timezone=_env_str("PAWTRACK_TIMEZONE", defaults.timezone),
        frontend_dir=_env_str("PAWTRACK_FRONTEND_DIR", defaults.frontend_dir),
        cors_origins=_env_list("PAWTRACK_CORS_ORIGINS"),
        walk_overdue_hours=_env_float("WALK_OVERDUE_HOURS", defaults.walk_overdue_hours),
        meal_grace_minutes=_env_int("MEAL_GRACE_MINUTES", defaults.meal_grace_minutes),
        reminder_window_hours=_env_int("REMINDER_WINDOW_HOURS", defaults.reminder_window_hours),
        walk_reminder_cooldown_minutes=_env_int(
            "WALK_REMINDER_COOLDOWN_MINUTES", defaults.walk_reminder_cooldown_minutes
        ),
        overdue_reminder_cooldown_hours=_env_int(
            "OVERDUE_REMINDER_COOLDOWN_HOURS", defaults.overdue_reminder_cooldown_hours
        ),
        scheduler_interval_seconds=_env_int("SCHEDULER_INTERVAL_SECONDS", 0),
        vapid_public_key=_env_str("VAPID_PUBLIC_KEY"),
        vapid_private_key=_env_str("VAPID_PRIVATE_KEY"),
        vapid_subject=_env_str("VAPID_SUBJECT", defaults.vapid_subject),
        email_to=_env_list("NOTIFY_EMAIL_TO"),
        email_from=_env_str("EMAIL_FROM", defaults.email_from),
        smtp_host=_env_str("SMTP_HOST"),
        smtp_port=_env_int("SMTP_PORT", defaults.smtp_port),
        smtp_user=_env_str("SMTP_USER"),
        smtp_password=_env_str("SMTP_PASSWORD"),
        smtp_starttls=_env_bool("SMTP_STARTTLS", True),
        resend_api_key=_env_str("RESEND_API_KEY"),
        app_base_url=_env_str("APP_BASE_URL", defaults.app_base_url),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
