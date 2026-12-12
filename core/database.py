"""SQLite storage: rooms, timetable, sessions, events and live data."""
import csv
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

from core.config import DB_PATH

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
        "Saturday", "Sunday"]
FIELDS = ("room", "teacher", "subject", "weekday", "start", "end")

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL,
    camera_source TEXT, zone_polygons TEXT);
CREATE TABLE IF NOT EXISTS timetable (
    id INTEGER PRIMARY KEY, room TEXT NOT NULL, teacher TEXT NOT NULL,
    subject TEXT NOT NULL, weekday TEXT NOT NULL,
    "start" TEXT NOT NULL, "end" TEXT NOT NULL,
    UNIQUE (room, weekday, "start"));
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    timetable_id INTEGER NOT NULL REFERENCES timetable(id),
    date TEXT NOT NULL, status TEXT NOT NULL, minutes_late REAL,
    coverage_pct REAL, evidence_image TEXT,
    UNIQUE (timetable_id, date));
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL, type TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS samples (
    class_id INTEGER NOT NULL, date TEXT NOT NULL, t REAL NOT NULL,
    detected INTEGER NOT NULL, PRIMARY KEY (class_id, date, t));
CREATE TABLE IF NOT EXISTS live_status (
    room TEXT PRIMARY KEY, class_id INTEGER NOT NULL,
    updated TEXT NOT NULL, present INTEGER NOT NULL);
"""

# Columns added after the first version; older databases are upgraded.
# Sessions keep their own copy of the class details, so editing the
# timetable never rewrites past reports.
NEW_COLUMNS = {
    "timetable": {"active": "INTEGER NOT NULL DEFAULT 1"},
    "sessions": {"room": "TEXT", "teacher": "TEXT", "subject": "TEXT",
                 "start": "TEXT", "end": "TEXT", "arrived_at": "TEXT",
                 "observed_pct": "REAL"},
}


def _prepare(con):
    con.execute("PRAGMA journal_mode = WAL")   # dashboard reads while we write
    con.executescript(SCHEMA)
    for table, columns in NEW_COLUMNS.items():
        have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in have:
                con.execute(f'ALTER TABLE {table} ADD COLUMN "{name}" {kind}')


@contextmanager
def connect(path=DB_PATH):
    con = sqlite3.connect(path, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        _prepare(con)
        with con:               # commit on success, roll back on error
            yield con
    finally:
        con.close()


# ---------- rooms ----------

def save_room(con, name, camera_source, zones):
    con.execute(
        """INSERT INTO rooms (name, camera_source, zone_polygons)
           VALUES (?, ?, ?)
           ON CONFLICT (name) DO UPDATE SET
             camera_source = excluded.camera_source,
             zone_polygons = excluded.zone_polygons""",
        (name, str(camera_source), json.dumps(zones)))


def get_room(con, name):
    row = con.execute("SELECT * FROM rooms WHERE name = ?", (name,)).fetchone()
    if row is None:
        return None
    return {"name": name, "camera_source": row["camera_source"],
            "zones": json.loads(row["zone_polygons"])}


def room_names(con):
    return [r["name"] for r in con.execute("SELECT name FROM rooms ORDER BY name")]


# ---------- timetable ----------

def _clean_row(row):
    item = {k: row[k].strip() for k in FIELDS}
    if not all(item.values()):
        raise ValueError("empty value")
    item["weekday"] = item["weekday"].capitalize()
    if item["weekday"] not in DAYS:
        raise ValueError(f"unknown weekday {item['weekday']!r}")
    start = datetime.strptime(item["start"], "%H:%M")
    end = datetime.strptime(item["end"], "%H:%M")
    if end <= start:
        raise ValueError("end must be after start")
    item["start"], item["end"] = f"{start:%H:%M}", f"{end:%H:%M}"
    return item


def import_timetable(con, lines):
    """Replaces the active timetable with the CSV (an open file or a list of
    lines). Either every row is accepted or nothing changes."""
    items, seen = [], set()
    for n, row in enumerate(csv.DictReader(lines), start=2):
        try:
            item = _clean_row(row)
            key = (item["room"], item["weekday"], item["start"])
            if key in seen:
                raise ValueError("same room, day and start time listed twice")
        except (KeyError, AttributeError, ValueError) as e:
            raise ValueError(f"Timetable line {n}: {e}") from e
        seen.add(key)
        items.append(item)
    if not items:
        raise ValueError("The timetable file has no classes")

    for a in items:
        for b in items:
            if (a is not b and a["room"] == b["room"]
                    and a["weekday"] == b["weekday"]
                    and a["start"] <= b["start"] < a["end"]):
                raise ValueError(
                    f"Overlapping classes in {a['room']} on {a['weekday']}: "
                    f"{a['start']} and {b['start']}")

    con.execute("UPDATE timetable SET active = 0")
    con.executemany(
        """INSERT INTO timetable (room, teacher, subject, weekday, "start", "end")
           VALUES (:room, :teacher, :subject, :weekday, :start, :end)
           ON CONFLICT (room, weekday, "start") DO UPDATE SET
             teacher = excluded.teacher, subject = excluded.subject,
             "end" = excluded."end", active = 1""", items)
    return len(items)


def list_classes(con, room=None, weekday=None):
    sql = "SELECT * FROM timetable WHERE active = 1"
    args = []
    if room:
        sql += " AND room = ?"
        args.append(room)
    if weekday:
        sql += " AND weekday = ?"
        args.append(weekday)
    sql += ' ORDER BY id' if not room else ' ORDER BY "start"'
    return [dict(r) for r in con.execute(sql, args)]


def get_class(con, class_id):
    row = con.execute("SELECT * FROM timetable WHERE id = ?",
                      (class_id,)).fetchone()
    return dict(row) if row else None


# ---------- sessions ----------

def _stamp(class_start, seconds):
    return (class_start + timedelta(seconds=seconds)).isoformat(" ", "seconds")


def save_session(con, class_id, date, result, class_start, evidence=None):
    """Re-running the same class on the same date replaces the old record."""
    cls = get_class(con, class_id)
    con.execute("DELETE FROM sessions WHERE timetable_id = ? AND date = ?",
                (class_id, date))
    arrived = None
    if result.arrival_s is not None:
        arrived = _stamp(class_start, result.arrival_s)
    sid = con.execute(
        """INSERT INTO sessions (timetable_id, date, status, minutes_late,
             coverage_pct, evidence_image, room, teacher, subject, "start",
             "end", arrived_at, observed_pct)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (class_id, date, result.status, result.minutes_late,
         result.coverage_pct, evidence, cls["room"], cls["teacher"],
         cls["subject"], cls["start"], cls["end"], arrived,
         result.observed_pct)).lastrowid
    con.executemany(
        "INSERT INTO events (session_id, timestamp, type) VALUES (?, ?, ?)",
        [(sid, _stamp(class_start, t), kind) for t, kind in result.events])
    return sid


def has_session(con, class_id, date):
    return con.execute(
        "SELECT 1 FROM sessions WHERE timetable_id = ? AND date = ?",
        (class_id, date)).fetchone() is not None


def session_rows(con, date):
    sql = """
        SELECT s.date,
               COALESCE(s.room, t.room) AS room,
               COALESCE(s.teacher, t.teacher) AS teacher,
               COALESCE(s.subject, t.subject) AS subject,
               COALESCE(s."start", t."start") AS "start",
               COALESCE(s."end", t."end") AS "end",
               s.status, substr(s.arrived_at, 12) AS arrived,
               s.minutes_late, s.coverage_pct, s.observed_pct,
               s.evidence_image
        FROM sessions s JOIN timetable t ON t.id = s.timetable_id
        WHERE s.date = ? ORDER BY 5, 2"""
    return [dict(r) for r in con.execute(sql, (date,))]


# ---------- live data (lets a live session resume after a crash) ----------

def add_sample(con, class_id, date, t, detected):
    con.execute("INSERT OR REPLACE INTO samples VALUES (?, ?, ?, ?)",
                (class_id, date, t, int(detected)))


def load_samples(con, class_id, date):
    rows = con.execute(
        "SELECT t, detected FROM samples WHERE class_id = ? AND date = ? "
        "ORDER BY t", (class_id, date))
    return [(r["t"], bool(r["detected"])) for r in rows]


def clear_samples(con, class_id, date):
    con.execute("DELETE FROM samples WHERE class_id = ? AND date = ?",
                (class_id, date))


def set_live(con, room, class_id, updated, present):
    con.execute("INSERT OR REPLACE INTO live_status VALUES (?, ?, ?, ?)",
                (room, class_id,
                 updated.isoformat(" ", "seconds"), int(present)))


def live_rows(con):
    sql = """SELECT l.room, t.subject, t.teacher, t."start", t."end",
                    l.present, l.updated
             FROM live_status l JOIN timetable t ON t.id = l.class_id
             ORDER BY l.room"""
    return [dict(r) for r in con.execute(sql)]
