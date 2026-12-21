# 🐾 PawTrack

A clean, installable **multi-dog care tracker** (PWA). Track walks, meals, weight, illnesses,
vaccines and vet appointments for every dog in one place, and get reminders when something
needs attention. The UI is Hebrew / RTL; code and identifiers are English.

| Mobile dashboard | Dog details | Desktop |
|---|---|---|
| <img src="docs/screenshots/mobile.png" width="240"> | <img src="docs/screenshots/details.png" width="240"> | <img src="docs/screenshots/desktop.png" width="380"> |

*(Screenshots are from the seeded sample data. Replace with your own as the UI evolves.)*

---

## Features

- **Multiple dogs** on one dashboard, one card per dog.
- **Age** computed automatically from the birth date (years + months).
- **Weight** with history and a sparkline in the dog's details.
- **"Ate today?"** per configured feeding schedule: each meal slot is `upcoming`, `pending`
  (inside its grace window), `fed` or `missed`.
- **Live walk timer** that turns red after the dog's threshold (default **5 hours**).
- **Illnesses, vaccines (with next-due date) and vet appointments.**
- **One-tap quick actions** on every card: Log Walk · Log Meal · Add Weight · Add Health Record · Add Appointment.
- **PWA**: manifest, service worker (offline app shell + last-known data), install to home screen,
  Web Push subscription.
- **Reminder engine** (Web Push + email) with dedup/cooldown so it never spams.

---

## Quick start

Requires Python 3.11+.

```bash
git clone https://github.com/agam-cohen/pawtrack.git
cd pawtrack/backend

python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

python scripts/init_db.py      # create the SQLite DB (backend/data/pawtrack.db)
python scripts/seed.py         # add 2 sample dogs (use --reset to wipe & reseed)

uvicorn app.main:app --reload  # http://localhost:8000
```

Open <http://localhost:8000>. The API docs are at <http://localhost:8000/docs>.

To try it on a phone on the same Wi-Fi, run `uvicorn app.main:app --host 0.0.0.0` and open
`http://<your-computer-ip>:8000`. Note that service workers and Web Push need **HTTPS**
(or `localhost`), so for installing on a phone use a tunnel (e.g. `cloudflared`, `ngrok`) or
deploy behind HTTPS.

### Run the tests

```bash
cd backend
python -m pytest
```

### Trigger a notification check

```bash
cd backend
python -m app.scheduler --dry-run   # show what would be sent; sends and records nothing
python -m app.scheduler             # run once: send + record in notification_log
python -m app.scheduler --loop 300  # keep running, every 5 minutes
```

…or over HTTP while the server runs:

```bash
curl -X POST http://localhost:8000/api/notifications/check
curl -X POST "http://localhost:8000/api/notifications/check?dry_run=true"
```

…or from the UI: 🔔 → "בדיקת תזכורות עכשיו".

Without VAPID/email settings, every channel is in **dry-run mode**: reminders are logged to the
console and recorded in `notification_log`, so you can see the whole pipeline working locally.

---

## Configuration

Copy `.env.example` to `.env` (repo root or `backend/`). Everything is optional.

| Variable | Default | Meaning |
|---|---|---|
| `PAWTRACK_DB_PATH` | `backend/data/pawtrack.db` | SQLite file |
| `PAWTRACK_TIMEZONE` | `Asia/Jerusalem` | Local zone for "today", meal times, dates |
| `WALK_OVERDUE_HOURS` | `5` | Default walk threshold (each dog can override) |
| `MEAL_GRACE_MINUTES` | `60` | Default grace window per meal |
| `REMINDER_WINDOW_HOURS` | `48` | How far ahead vaccines/appointments are reminded |
| `WALK_REMINDER_COOLDOWN_MINUTES` | `180` | Re-remind interval while a walk stays overdue |
| `OVERDUE_REMINDER_COOLDOWN_HOURS` | `24` | Re-remind interval for overdue vaccines |
| `SCHEDULER_INTERVAL_SECONDS` | `0` | >0 runs the checker inside the web server |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` / `VAPID_SUBJECT` | — | Web Push |
| `NOTIFY_EMAIL_TO`, `EMAIL_FROM` | — | Email recipients / sender |
| `RESEND_API_KEY` | — | Send email through Resend |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_STARTTLS` | — | Send email through SMTP |

### Enabling Web Push

```bash
cd backend
python scripts/generate_vapid_keys.py   # prints VAPID_PUBLIC_KEY=… and VAPID_PRIVATE_KEY=…
```

Paste both lines into `.env`, set `VAPID_SUBJECT=mailto:you@example.com`, restart the server,
then tap 🔔 → "הפעלת התראות במכשיר" in the app. On iPhone, Web Push works only after adding the
app to the Home Screen (iOS 16.4+).

### Scheduling the checker

Pick one:

- **cron** (Linux/macOS): `*/5 * * * * cd /path/to/pawtrack/backend && .venv/bin/python -m app.scheduler >> data/scheduler.log 2>&1`
- **Windows Task Scheduler**: run `C:\path\to\pawtrack\backend\.venv\Scripts\python.exe -m app.scheduler` every 5 minutes with "Start in" set to the `backend` folder.
- **In-process**: set `SCHEDULER_INTERVAL_SECONDS=300` and the web server runs it itself.

---

## Architecture

```
pawtrack/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app factory; serves /api and the PWA at /
│   │   ├── config.py            Settings from env vars (safe defaults, no secrets)
│   │   ├── db.py                SQLite connection, schema init, migration hook (PRAGMA user_version)
│   │   ├── repository.py        The only module with SQL
│   │   ├── timeutil.py          UTC storage / local-day helpers
│   │   ├── models/              Domain dataclasses + schema.sql
│   │   ├── schemas/             Pydantic v2 request/response models
│   │   ├── services/
│   │   │   ├── care.py          Pure logic: age, walk, meal slots, vaccines, appointments
│   │   │   ├── reminders.py     Reminder rules + dedup identity/cooldown
│   │   │   └── dogs.py          Application service used by the API (views + validated writes)
│   │   ├── notifications/       Channel interface, Web Push (VAPID), Email (SMTP / Resend / dry-run)
│   │   ├── scheduler/           run_check() + `python -m app.scheduler` CLI
│   │   └── api/routes.py        Thin HTTP layer
│   ├── scripts/                 init_db, seed, generate_vapid_keys, generate_icons
│   └── tests/                   pytest suite
├── frontend/                    Vanilla HTML/CSS/ES-modules PWA (no build step)
│   ├── index.html, styles.css, js/{app,api,format}.js
│   ├── manifest.json, sw.js, icons/
├── docs/screenshots/
├── .env.example
└── .github/workflows/ci.yml     Runs the tests (including API tests) on every push
```

Design choices:

- **No build step on the frontend.** Plain ES modules served by FastAPI keep the app easy to run
  and deploy. Logical CSS properties (`inset-inline`, `margin-inline`…) keep the layout correct
  in RTL.
- **Thin layers.** Routes → `services/dogs.py` → `repository.py`. All rule logic in
  `services/care.py` and `services/reminders.py` is pure and takes `now` explicitly, so it is
  tested without a clock or HTTP client.
- **Time.** Timestamps are stored as UTC ISO-8601 strings; "today", meal times and due dates are
  evaluated in `PAWTRACK_TIMEZONE` (DST-safe via `zoneinfo`). Naive datetimes from clients are
  treated as local time; timestamps more than 5 minutes in the future are rejected.
- **SQLite repository layer** instead of an ORM: one small module, foreign keys with
  `ON DELETE CASCADE`, WAL mode. Schema versioning uses `PRAGMA user_version` with a `MIGRATIONS`
  map in `db.py` for future changes (Alembic can be added later if the schema grows).

---

## Database schema

| Table | Key columns |
|---|---|
| `dogs` | `name`, `breed`, `sex`, `birth_date`, `color`, `notes`, `walk_threshold_hours`, `created_at` |
| `weights` | `dog_id`, `weight_kg`, `measured_at`, `note` |
| `walks` | `dog_id`, `walked_at`, `duration_minutes`, `note` |
| `feeding_schedules` | `dog_id`, `label`, `time_of_day` (HH:MM local), `grace_minutes`, `active` |
| `meals` | `dog_id`, `schedule_id` (nullable), `fed_at`, `amount_grams`, `note` |
| `health_records` | `dog_id`, `kind` (`illness`/`vaccine`/`treatment`/`checkup`), `title`, `record_date`, `next_due_date`, `status` (`active`/`resolved`), `notes` |
| `appointments` | `dog_id`, `scheduled_at`, `reason`, `vet_name`, `location`, `status` (`scheduled`/`done`/`cancelled`) |
| `push_subscriptions` | `endpoint` (unique), `p256dh`, `auth`, `user_agent` |
| `notification_log` | `rule`, `dog_id`, `ref_key`, `title`, `body`, `channels` (JSON results), `sent_at` |

Full DDL: [`backend/app/models/schema.sql`](backend/app/models/schema.sql).

---

## Notification rules

| Rule | Fires when | Identity (`ref_key`) | Repeats |
|---|---|---|---|
| `walk_overdue` | More than the dog's threshold (default 5h) since the last walk, or no walk ever (after a grace period for newly added dogs) | `walk:<last_walk_id>` | Every `WALK_REMINDER_COOLDOWN_MINUTES` while still overdue; a new walk starts a new identity |
| `meal_missed` | A meal slot's time + grace passed today with no meal in that slot | `meal:<schedule_id>:<local date>` | Once per meal per day |
| `vaccine_due` | Latest dose's `next_due_date` is within `REMINDER_WINDOW_HOURS` (due today counts) | `vaccine:<record_id>:<due date>` | Once |
| `vaccine_overdue` | `next_due_date` is before today | same as above | Every `OVERDUE_REMINDER_COOLDOWN_HOURS` |
| `appointment_upcoming` | A `scheduled` appointment starts within `REMINDER_WINDOW_HOURS` | `appointment:<id>:<scheduled_at>` | Once (rescheduling creates a new identity) |

**Meal slots.** Unlinked meals are assigned to the slot whose window contains their local time; windows
split at the midpoint between consecutive scheduled times (e.g. 07:30 and 18:30 → split at 13:00).
A meal explicitly linked to a schedule always counts for that schedule.

**Vaccines.** Only the latest record per vaccine title counts, so logging a new dose replaces the
old due date automatically.

**Dedup.** Before sending, the checker looks up the last `notification_log` row for
`(rule, dog_id, ref_key)`. A reminder is recorded only if at least one channel succeeded (dry-run counts
as success), so a temporary failure is retried on the next run.

---

## API overview

| Method | Path | |
|---|---|---|
| GET | `/api/dogs` | Dashboard summaries |
| POST | `/api/dogs` | Create dog (+ feeding schedules, initial weight) |
| GET / PATCH / DELETE | `/api/dogs/{id}` | Details / update / delete |
| POST | `/api/dogs/{id}/walks` · `/meals` · `/weights` · `/health-records` · `/appointments` · `/feeding-schedules` | Quick actions |
| PATCH / DELETE | `/api/health-records/{id}` · `/api/appointments/{id}` · `/api/feeding-schedules/{id}` | Edit records |
| GET | `/api/push/vapid-public-key` | Public key for the browser |
| POST | `/api/push/subscribe` · `/api/push/unsubscribe` | Manage push subscriptions |
| POST | `/api/notifications/check[?dry_run=true]` | Run the checker now |
| GET | `/api/notifications` | Recent notification log |
| GET | `/api/health` · `/api/config` | Health check / public config |

---

## Limitations

- **Single household, no authentication.** Anyone who can reach the server can read and change
  data. Run it on a private network or put it behind a reverse proxy with auth before exposing it.
- Push subscriptions are global: every subscribed device gets every dog's reminders.
- Web Push needs HTTPS (or localhost) and, on iOS, an installed Home-Screen app.
- Reminders are only as timely as the checker schedule (e.g. every 5 minutes).
- Offline mode shows the last loaded data; actions taken offline are not queued.
- SQLite fits a household; for many concurrent users move to Postgres.
