from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from api.app.config import get_settings

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS activity (
  id INTEGER PRIMARY KEY,
  start_time TEXT NOT NULL,
  date TEXT NOT NULL,
  sport TEXT NOT NULL,
  title TEXT NOT NULL,
  duration_s INTEGER NOT NULL DEFAULT 0,
  moving_s INTEGER NOT NULL DEFAULT 0,
  distance_m REAL NOT NULL DEFAULT 0,
  elevation_m REAL NOT NULL DEFAULT 0,
  avg_hr INTEGER,
  max_hr INTEGER,
  avg_power INTEGER,
  norm_power INTEGER,
  avg_cadence INTEGER,
  calories INTEGER,
  tss REAL,
  tss_source TEXT,
  aerobic_te REAL,
  anaerobic_te REAL,
  vo2max REAL,
  avg_pace_s INTEGER,
  avg_speed_kmh REAL,
  source TEXT NOT NULL DEFAULT 'garmin',
  raw_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_activity_date ON activity(date);
CREATE INDEX IF NOT EXISTS idx_activity_sport ON activity(sport);

CREATE TABLE IF NOT EXISTS activity_detail (
  activity_id INTEGER PRIMARY KEY REFERENCES activity(id) ON DELETE CASCADE,
  laps_json TEXT NOT NULL DEFAULT '[]',
  hr_zones_json TEXT NOT NULL DEFAULT '[]',
  samples_json TEXT NOT NULL DEFAULT '[]',
  route_json TEXT NOT NULL DEFAULT '[]',
  compliance_pct REAL,
  fluids_ml INTEGER,
  cho_consumed_g REAL
);

CREATE TABLE IF NOT EXISTS daily_health (
  date TEXT PRIMARY KEY,
  sleep_s INTEGER,
  deep_s INTEGER,
  rem_s INTEGER,
  light_s INTEGER,
  sleep_score INTEGER,
  hrv_ms INTEGER,
  hrv_status TEXT,
  hrv_low INTEGER,
  hrv_high INTEGER,
  resting_hr INTEGER,
  body_battery_wake INTEGER,
  body_battery_now INTEGER,
  body_battery_high INTEGER,
  stress_avg INTEGER,
  steps INTEGER,
  weight_kg REAL,
  vo2max_run REAL,
  vo2max_bike REAL,
  training_status TEXT,
  sweat_ml INTEGER,
  source TEXT NOT NULL DEFAULT 'garmin'
);

CREATE TABLE IF NOT EXISTS fitness_daily (
  date TEXT PRIMARY KEY,
  tss REAL NOT NULL,
  ctl REAL NOT NULL,
  atl REAL NOT NULL,
  tsb REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  ftp_w INTEGER,
  hr_max INTEGER,
  lthr INTEGER,
  run_threshold_pace_s INTEGER,
  swim_threshold_pace_s INTEGER,
  weight_kg REAL,
  hr_zones_json TEXT,
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS settings_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  effective_date TEXT NOT NULL,
  ftp_w INTEGER,
  hr_max INTEGER,
  lthr INTEGER,
  run_threshold_pace_s INTEGER,
  swim_threshold_pace_s INTEGER,
  weight_kg REAL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS planned_workout (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,
  sport TEXT,
  title TEXT NOT NULL,
  duration_s INTEGER,
  tss REAL,
  start_time TEXT,
  source TEXT,
  external_id TEXT UNIQUE,
  is_key INTEGER NOT NULL DEFAULT 0,
  notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_planned_date ON planned_workout(date);

CREATE TABLE IF NOT EXISTS nutrition_day (
  date TEXT PRIMARY KEY,
  body_weight_kg REAL NOT NULL,
  kcal INTEGER NOT NULL,
  cho_g REAL NOT NULL,
  cho_g_per_kg REAL NOT NULL,
  protein_g REAL NOT NULL,
  fat_g REAL NOT NULL,
  hydration_l REAL,
  sodium_mg INTEGER,
  hydration_notes TEXT,
  notes TEXT,
  source TEXT NOT NULL,
  schema_version TEXT NOT NULL,
  generated_at TEXT,
  updated_at TEXT NOT NULL,
  warnings_json TEXT NOT NULL DEFAULT '[]',
  payload_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS nutrition_item (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL REFERENCES nutrition_day(date) ON DELETE CASCADE,
  time TEXT NOT NULL,
  type TEXT NOT NULL,
  name TEXT,
  cho_g REAL,
  protein_g REAL,
  fat_g REAL,
  foods TEXT,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS fueling_session (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL REFERENCES nutrition_day(date) ON DELETE CASCADE,
  title TEXT,
  sport TEXT,
  start TEXT,
  duration_min INTEGER,
  cho_per_hour_g REAL,
  gels_json TEXT,
  bottles_json TEXT,
  water_ml INTEGER,
  sodium_mg INTEGER,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS goal (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  race_name TEXT,
  race_date TEXT,
  location TEXT,
  phases_json TEXT,
  targets_json TEXT,
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS sync_state (
  key TEXT PRIMARY KEY,
  value TEXT,
  updated_at TEXT
);
"""


def db_path() -> Path:
    path = Path(get_settings().database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def one(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> sqlite3.Row | None:
    return conn.execute(sql, params).fetchone()


def all_rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    return conn.execute(sql, params).fetchall()
