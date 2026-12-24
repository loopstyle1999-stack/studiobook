import sqlite3

TABLES = """
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    credits INTEGER NOT NULL DEFAULT 0 CHECK (credits >= 0)
);
CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0)
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    class_id INTEGER NOT NULL REFERENCES classes(id),
    UNIQUE (member_id, class_id)
);
CREATE TABLE IF NOT EXISTS waitlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    class_id INTEGER NOT NULL REFERENCES classes(id),
    UNIQUE (member_id, class_id)
);
CREATE TABLE IF NOT EXISTS credit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    delta INTEGER NOT NULL,
    reason TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS pets (
    member_id INTEGER PRIMARY KEY REFERENCES members(id),
    xp INTEGER NOT NULL DEFAULT 0,
    treats INTEGER NOT NULL DEFAULT 0,
    streak INTEGER NOT NULL DEFAULT 0,
    last_checkin TEXT NOT NULL DEFAULT '',
    last_fed TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    credits INTEGER NOT NULL DEFAULT 0,
    valid_days INTEGER NOT NULL DEFAULT 0,
    price INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    plan_id INTEGER,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    price INTEGER NOT NULL DEFAULT 0,
    credits_total INTEGER NOT NULL DEFAULT 0,
    credits_left INTEGER NOT NULL DEFAULT 0,
    starts_on TEXT NOT NULL,
    expires_on TEXT,
    method TEXT NOT NULL DEFAULT 'cash',
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS class_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL DEFAULT '#0f766e',
    duration_min INTEGER NOT NULL DEFAULT 60,
    capacity INTEGER NOT NULL DEFAULT 10,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    kind TEXT NOT NULL,
    ref INTEGER NOT NULL DEFAULT 0,
    extra TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    read_at TEXT NOT NULL DEFAULT '',
    UNIQUE (member_id, kind, ref, extra)
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    ref INTEGER NOT NULL DEFAULT 0,
    amount INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log (created_at DESC);
CREATE TABLE IF NOT EXISTS instructors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    class_id INTEGER NOT NULL REFERENCES classes(id),
    rating INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    UNIQUE (member_id, class_id)
);
CREATE TABLE IF NOT EXISTS payment_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    amount INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT '',
    handled_at TEXT NOT NULL DEFAULT '',
    handled_by TEXT NOT NULL DEFAULT ''
);
"""

# Indexes are created after NEW_COLUMNS has run: a few of them cover columns that
# older databases only get through ALTER TABLE, and indexing a missing column
# fails the whole script.
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_bookings_class ON bookings (class_id);
CREATE INDEX IF NOT EXISTS idx_bookings_member ON bookings (member_id);
CREATE INDEX IF NOT EXISTS idx_waitlist_class ON waitlist (class_id);
CREATE INDEX IF NOT EXISTS idx_credit_log_member ON credit_log (member_id);
CREATE INDEX IF NOT EXISTS idx_classes_starts ON classes (starts_at);
CREATE INDEX IF NOT EXISTS idx_classes_series ON classes (series_id);
CREATE INDEX IF NOT EXISTS idx_purchases_member ON purchases (member_id);
CREATE INDEX IF NOT EXISTS idx_notices_member ON notices (member_id, read_at);
CREATE INDEX IF NOT EXISTS idx_payment_status ON payment_requests (status, created_at);
CREATE INDEX IF NOT EXISTS idx_feedback_class ON feedback (class_id);
"""

# Columns added after v0.2. Databases created by older versions are upgraded in place.
NEW_COLUMNS = {
    "audit_log": {
        "ref": "INTEGER NOT NULL DEFAULT 0",
        "amount": "INTEGER NOT NULL DEFAULT 0",
    },
    "members": {
        "phone": "TEXT NOT NULL DEFAULT ''",
        "notes": "TEXT NOT NULL DEFAULT ''",
        "code_hash": "TEXT NOT NULL DEFAULT ''",
        "created_at": "TEXT NOT NULL DEFAULT ''",
        "last_swept": "TEXT NOT NULL DEFAULT ''",
    },
    "classes": {
        "duration_min": "INTEGER NOT NULL DEFAULT 60",
        "instructor": "TEXT NOT NULL DEFAULT ''",
        "series_id": "INTEGER",
        "type_id": "INTEGER",
    },
    "notices": {
        "sent_at": "TEXT NOT NULL DEFAULT ''",
    },
    "bookings": {
        "status": "TEXT NOT NULL DEFAULT 'booked'",
        "created_at": "TEXT NOT NULL DEFAULT ''",
        "purchase_id": "INTEGER",
        "promoted_at": "TEXT NOT NULL DEFAULT ''",
        "promotion_seen": "INTEGER NOT NULL DEFAULT 0",
    },
}


def ensure_schema(conn: sqlite3.Connection) -> sqlite3.Connection:
    """Bring any database up to the current shape. Safe to run twice.

    Called on connect, and again after restoring an older snapshot: a backup
    from three months ago is missing the columns added since.
    """
    conn.executescript(TABLES)
    for table, columns in NEW_COLUMNS.items():
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for column, ddl in columns.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    conn.executescript(INDEXES)
    # Early versions accepted "2026-12-01T09:00"; store one format so dates sort correctly.
    conn.execute("UPDATE classes SET starts_at = replace(starts_at, 'T', ' ') WHERE starts_at LIKE '%T%'")
    migrate_credits(conn)
    # v0.6 wrote the log reason straight into the plan name; blank it so the UI can translate it
    conn.execute("UPDATE purchases SET name = '' WHERE name = 'Credits added'")
    conn.commit()
    return conn


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return ensure_schema(conn)


def migrate_credits(conn):
    """v0.3 kept one credit number per member. From v0.4 credits live in purchases (packs, memberships)."""
    if conn.execute("SELECT 1 FROM settings WHERE key = 'purchases_migrated'").fetchone():
        return
    for member in conn.execute("SELECT id, credits FROM members WHERE credits > 0").fetchall():
        conn.execute(
            "INSERT INTO purchases (member_id, name, kind, credits_total, credits_left, starts_on, method) "
            "VALUES (?, 'Migrated balance', 'pack', ?, ?, '2000-01-01', 'adjust')",
            (member["id"], member["credits"], member["credits"]),
        )
    conn.execute("UPDATE members SET credits = 0")  # legacy column, no longer used
    conn.execute("INSERT INTO settings (key, value) VALUES ('purchases_migrated', '1')")
