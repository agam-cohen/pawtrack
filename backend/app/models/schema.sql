-- PawTrack SQLite schema (version 1).
-- All timestamps are ISO-8601 strings in UTC ("2026-12-21T14:05:00+00:00").
-- All calendar dates are "YYYY-MM-DD".

CREATE TABLE IF NOT EXISTS dogs (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    name                  TEXT    NOT NULL,
    breed                 TEXT,
    sex                   TEXT    CHECK (sex IN ('male', 'female')),
    birth_date            TEXT    NOT NULL,
    color                 TEXT,
    notes                 TEXT,
    walk_threshold_hours  REAL    NOT NULL DEFAULT 5 CHECK (walk_threshold_hours > 0),
    created_at            TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS weights (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    dog_id       INTEGER NOT NULL REFERENCES dogs(id) ON DELETE CASCADE,
    weight_kg    REAL    NOT NULL CHECK (weight_kg > 0),
    measured_at  TEXT    NOT NULL,
    note         TEXT
);
CREATE INDEX IF NOT EXISTS ix_weights_dog_time ON weights(dog_id, measured_at);

CREATE TABLE IF NOT EXISTS walks (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    dog_id            INTEGER NOT NULL REFERENCES dogs(id) ON DELETE CASCADE,
    walked_at         TEXT    NOT NULL,
    duration_minutes  INTEGER CHECK (duration_minutes IS NULL OR duration_minutes >= 0),
    note              TEXT
);
CREATE INDEX IF NOT EXISTS ix_walks_dog_time ON walks(dog_id, walked_at);

CREATE TABLE IF NOT EXISTS feeding_schedules (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    dog_id         INTEGER NOT NULL REFERENCES dogs(id) ON DELETE CASCADE,
    label          TEXT    NOT NULL,
    time_of_day    TEXT    NOT NULL,            -- "HH:MM", local time
    grace_minutes  INTEGER NOT NULL DEFAULT 60 CHECK (grace_minutes >= 0),
    active         INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_feeding_dog ON feeding_schedules(dog_id);

CREATE TABLE IF NOT EXISTS meals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    dog_id       INTEGER NOT NULL REFERENCES dogs(id) ON DELETE CASCADE,
    schedule_id  INTEGER REFERENCES feeding_schedules(id) ON DELETE SET NULL,
    fed_at       TEXT    NOT NULL,
    amount_grams INTEGER CHECK (amount_grams IS NULL OR amount_grams >= 0),
    note         TEXT
);
CREATE INDEX IF NOT EXISTS ix_meals_dog_time ON meals(dog_id, fed_at);

CREATE TABLE IF NOT EXISTS health_records (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    dog_id         INTEGER NOT NULL REFERENCES dogs(id) ON DELETE CASCADE,
    kind           TEXT    NOT NULL CHECK (kind IN ('illness', 'vaccine', 'treatment', 'checkup')),
    title          TEXT    NOT NULL,
    record_date    TEXT    NOT NULL,
    next_due_date  TEXT,
    status         TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'resolved')),
    notes          TEXT,
    created_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_health_dog ON health_records(dog_id, kind);

CREATE TABLE IF NOT EXISTS appointments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    dog_id        INTEGER NOT NULL REFERENCES dogs(id) ON DELETE CASCADE,
    scheduled_at  TEXT    NOT NULL,
    reason        TEXT    NOT NULL,
    vet_name      TEXT,
    location      TEXT,
    status        TEXT    NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'done', 'cancelled')),
    notes         TEXT,
    created_at    TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_appointments_dog_time ON appointments(dog_id, scheduled_at);

CREATE TABLE IF NOT EXISTS push_subscriptions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint    TEXT    NOT NULL UNIQUE,
    p256dh      TEXT    NOT NULL,
    auth        TEXT    NOT NULL,
    user_agent  TEXT,
    created_at  TEXT    NOT NULL
);

-- One row per reminder that was delivered (or dry-run logged).
-- (rule, dog_id, ref_key) identifies "the same reminder" for dedup/cooldown.
CREATE TABLE IF NOT EXISTS notification_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    rule      TEXT    NOT NULL,
    dog_id    INTEGER REFERENCES dogs(id) ON DELETE CASCADE,
    ref_key   TEXT    NOT NULL,
    title     TEXT    NOT NULL,
    body      TEXT    NOT NULL,
    channels  TEXT    NOT NULL,                 -- JSON list of delivery results
    sent_at   TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_notification_dedup ON notification_log(rule, dog_id, ref_key, sent_at);
