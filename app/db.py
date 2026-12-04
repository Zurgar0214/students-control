import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Bogota")

SCHEMA = """
CREATE TABLE IF NOT EXISTS attendance(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_key TEXT NOT NULL, student_name TEXT NOT NULL, group_name TEXT NOT NULL,
  day TEXT NOT NULL, arrived_at TEXT NOT NULL,
  UNIQUE(student_key, day));
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  attendance_id INTEGER NOT NULL, to_phone TEXT NOT NULL, intended_phone TEXT,
  provider TEXT NOT NULL, provider_id TEXT,
  status TEXT NOT NULL CHECK(status IN ('sent','failed')),
  error TEXT, created_at TEXT NOT NULL);
"""


def now() -> datetime:
    return datetime.now(TZ)


def fmt_time(dt: datetime) -> str:
    return f"{dt.hour % 12 or 12}:{dt.minute:02d} {'a. m.' if dt.hour < 12 else 'p. m.'}"


def fmt_date(dt: datetime) -> str:
    return dt.strftime("%d/%m/%Y")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: str) -> None:
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
