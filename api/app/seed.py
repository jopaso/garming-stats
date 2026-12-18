"""Atleta ficticio para desarrollo.

Casey no existe. Los entrenos, la salud, el FTP y el plan de comidas se generan
con una semilla fija. No son datos de Garmin ni un plan de nutrición real.
Solo se carga si DEMO_SEED está activo y la base no tiene actividades.
"""

from __future__ import annotations

import json
import math
import random
import sqlite3
from datetime import date, datetime, timedelta

from api.app.clock import now, today
from api.app.services.training import refresh_training_load

RACE_DATE = date(2027, 6, 5)
RACE_NAME = "Vihalf"
RACE_LOCATION = "Vitoria"


def seed_if_empty(conn: sqlite3.Connection) -> bool:
    count = conn.execute("SELECT COUNT(*) AS n FROM activity").fetchone()["n"]
    if count:
        return False
    _seed(conn, today())
    conn.execute(
        "INSERT INTO sync_state (key, value, updated_at) VALUES ('demo', '1', ?)",
        (now().isoformat(timespec="seconds"),),
    )
    return True


def _seed(conn: sqlite3.Connection, current: date) -> None:
    rng = random.Random(42)
    _settings(conn, current)
    _goal(conn)
    _health(conn, current, rng)
    activities = _activities(conn, current, rng)
    _plans(conn, current, activities)
    _nutrition(conn, current)
    refresh_training_load(conn)
    conn.execute(
        """
        INSERT INTO sync_state (key, value, updated_at) VALUES ('status', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """,
        (
            json.dumps(
                {
                    "status": "ok",
                    "message": "Datos de demostración. No hay sesión de Garmin.",
                    "scope": "demo",
                },
                ensure_ascii=False,
            ),
            now().isoformat(timespec="seconds"),
        ),
    )


def _settings(conn: sqlite3.Connection, current: date) -> None:
    zones = [
        {"zone": 1, "name": "Recuperación", "min_bpm": 0, "max_bpm": 113},
        {"zone": 2, "name": "Aeróbico", "min_bpm": 114, "max_bpm": 132},
        {"zone": 3, "name": "Tempo", "min_bpm": 133, "max_bpm": 150},
        {"zone": 4, "name": "Umbral", "min_bpm": 151, "max_bpm": 169},
        {"zone": 5, "name": "VO2max", "min_bpm": 170, "max_bpm": 188},
    ]
    stamp = now().isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO settings (
          id, ftp_w, hr_max, lthr, run_threshold_pace_s, swim_threshold_pace_s,
          weight_kg, hr_zones_json, updated_at
        ) VALUES (1, 250, 188, 168, 280, 105, 72.4, ?, ?)
        """,
        (json.dumps(zones), stamp),
    )
    earlier = (current - timedelta(days=90)).isoformat()
    conn.execute(
        """
        INSERT INTO settings_history (
          effective_date, ftp_w, hr_max, lthr, run_threshold_pace_s,
          swim_threshold_pace_s, weight_kg, created_at
        ) VALUES (?, 242, 188, 168, 285, 108, 73.1, ?)
        """,
        (earlier, stamp),
    )
    conn.execute(
        """
        INSERT INTO settings_history (
          effective_date, ftp_w, hr_max, lthr, run_threshold_pace_s,
          swim_threshold_pace_s, weight_kg, created_at
        ) VALUES (?, 250, 188, 168, 280, 105, 72.4, ?)
        """,
        (current.isoformat(), stamp),
    )


def _goal(conn: sqlite3.Connection) -> None:
    phases = [
        {"name": "Base", "start": "2026-12-01", "end": "2027-01-31", "color": "#38bdf8"},
        {"name": "Construcción", "start": "2027-02-01", "end": "2027-03-31", "color": "#c6f432"},
        {"name": "Específica", "start": "2027-04-01", "end": "2027-05-15", "color": "#f59e0b"},
        {"name": "Puesta a punto", "start": "2027-05-16", "end": "2027-06-05", "color": "#fb7185"},
    ]
    targets = {
        "weekly_hours_low": 9,
        "weekly_hours_high": 11,
        "ctl": 80,
        "ftp_w": 265,
        "key_sessions_per_week": 3,
    }
    conn.execute(
        """
        INSERT INTO goal (id, race_name, race_date, location, phases_json, targets_json, updated_at)
        VALUES (1, ?, ?, ?, ?, ?, ?)
        """,
        (
            RACE_NAME,
            RACE_DATE.isoformat(),
            RACE_LOCATION,
            json.dumps(phases, ensure_ascii=False),
            json.dumps(targets),
            now().isoformat(timespec="seconds"),
        ),
    )


def _health(conn: sqlite3.Connection, current: date, rng: random.Random) -> None:
    for offset in range(40, -1, -1):
        day = current - timedelta(days=offset)
        sleep = 7 * 3600 + rng.randint(20, 70) * 60
        deep = int(sleep * rng.uniform(0.16, 0.24))
        rem = int(sleep * rng.uniform(0.18, 0.26))
        light = max(0, sleep - deep - rem)
        weight = round(72.8 - (40 - offset) * 0.012 + rng.uniform(-0.15, 0.15), 1)
        conn.execute(
            """
            INSERT INTO daily_health (
              date, sleep_s, deep_s, rem_s, light_s, sleep_score, hrv_ms, hrv_status,
              hrv_low, hrv_high, resting_hr, body_battery_wake, body_battery_now,
              body_battery_high, stress_avg, steps, weight_kg, vo2max_run, vo2max_bike,
              training_status, sweat_ml, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'demo')
            """,
            (
                day.isoformat(),
                sleep,
                deep,
                rem,
                light,
                rng.randint(72, 88),
                rng.randint(54, 66),
                "BALANCED",
                48,
                70,
                rng.randint(49, 54),
                rng.randint(68, 92),
                rng.randint(40, 70) if offset == 0 else rng.randint(30, 80),
                rng.randint(80, 95),
                rng.randint(22, 38),
                rng.randint(6000, 14000),
                weight,
                51,
                48,
                "PRODUCTIVE",
                750 if offset == 0 else rng.choice([None, 400, 900, 1200]),
            ),
        )


def _insert_activity(conn: sqlite3.Connection, **kwargs) -> None:
    defaults = {
        "anaerobic_te": 0,
        "vo2max": None,
        "avg_power": None,
        "norm_power": None,
        "avg_cadence": None,
        "laps": [],
        "hr_zones": [],
        "samples": [],
        "route": [],
        "compliance_pct": None,
        "fluids_ml": None,
        "cho_consumed_g": None,
    }
    kwargs = {**defaults, **kwargs}
    conn.execute(
        """
        INSERT INTO activity (
          id, start_time, date, sport, title, duration_s, moving_s, distance_m,
          elevation_m, avg_hr, max_hr, avg_power, norm_power, avg_cadence, calories,
          tss, tss_source, aerobic_te, anaerobic_te, vo2max, avg_pace_s, avg_speed_kmh, source
        ) VALUES (
          :id, :start_time, :date, :sport, :title, :duration_s, :moving_s, :distance_m,
          :elevation_m, :avg_hr, :max_hr, :avg_power, :norm_power, :avg_cadence, :calories,
          :tss, 'demo', :aerobic_te, :anaerobic_te, :vo2max, :avg_pace_s, :avg_speed_kmh, 'demo'
        )
        """,
        kwargs,
    )
    conn.execute(
        """
        INSERT INTO activity_detail (
          activity_id, laps_json, hr_zones_json, samples_json, route_json,
          compliance_pct, fluids_ml, cho_consumed_g
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            kwargs["id"],
            json.dumps(kwargs.get("laps") or []),
            json.dumps(kwargs.get("hr_zones") or []),
            json.dumps(kwargs.get("samples") or []),
            json.dumps(kwargs.get("route") or []),
            kwargs.get("compliance_pct"),
            kwargs.get("fluids_ml"),
            kwargs.get("cho_consumed_g"),
        ),
    )


def _loop(seed_n: int) -> list[list[float]]:
    points = []
    lat0, lon0 = 42.84, -2.67
    for i in range(48):
        angle = 2 * math.pi * i / 48
        lat = lat0 + 0.012 * math.sin(angle) + (seed_n % 7) * 0.0001
        lon = lon0 + 0.018 * math.cos(angle)
        points.append([round(lat, 5), round(lon, 5)])
    return points


def _zones(duration: int, weights: tuple[int, int, int, int, int]) -> list[dict]:
    total = sum(weights) or 1
    bounds = [(0, 113), (114, 132), (133, 150), (151, 169), (170, 188)]
    names = ["Recuperación", "Aeróbico", "Tempo", "Umbral", "VO2max"]
    return [
        {
            "zone": index + 1,
            "name": names[index],
            "seconds": round(duration * weight / total),
            "lowBPM": bounds[index][0],
            "highBPM": bounds[index][1],
        }
        for index, weight in enumerate(weights)
    ]


def _activities(conn: sqlite3.Connection, current: date, rng: random.Random) -> dict:
    """Genera un bloque semanal repetido. Devuelve ids útiles para el plan."""
    next_id = 910000
    featured: dict = {}
    day = current - timedelta(days=70)
    while day <= current:
        weekday = day.weekday()
        start_hour = 7 if weekday < 5 else 9
        stamp = datetime(day.year, day.month, day.day, start_hour, 15).isoformat(timespec="minutes")
        if weekday == 6 and rng.random() < 0.35:
            day += timedelta(days=1)
            continue
        spec = _session_for(weekday, day == current, rng)
        if spec is None:
            day += timedelta(days=1)
            continue
        duration = spec["duration_s"]
        distance_m = spec["distance_m"]
        pace = round(duration / (distance_m / 1000)) if distance_m and spec["sport"] != "cycling" else None
        speed = round((distance_m / duration) * 3.6, 1) if distance_m and duration and spec["sport"] == "cycling" else None
        laps = spec.get("laps") or []
        samples = _samples_from_laps(laps) if laps else _flat_samples(duration, spec["avg_hr"], pace)
        activity_id = next_id
        next_id += 1
        _insert_activity(
            conn,
            id=activity_id,
            start_time=stamp,
            date=day.isoformat(),
            sport=spec["sport"],
            title=spec["title"],
            duration_s=duration,
            moving_s=duration - 30,
            distance_m=distance_m,
            elevation_m=spec.get("elevation_m", 40),
            avg_hr=spec["avg_hr"],
            max_hr=spec["max_hr"],
            avg_power=spec.get("avg_power"),
            norm_power=spec.get("norm_power"),
            avg_cadence=spec.get("cadence"),
            calories=spec.get("calories", int(duration / 3600 * 600)),
            tss=spec["tss"],
            aerobic_te=spec.get("te", 3.0),
            anaerobic_te=spec.get("anaerobic_te", 0.2),
            vo2max=51 if spec["sport"] == "running" else None,
            avg_pace_s=pace,
            avg_speed_kmh=speed,
            laps=laps,
            hr_zones=_zones(duration, spec["zone_weights"]),
            samples=samples,
            route=[] if spec["sport"] == "strength" else _loop(activity_id),
            compliance_pct=spec.get("compliance_pct"),
            fluids_ml=spec.get("fluids_ml"),
            cho_consumed_g=spec.get("cho_consumed_g"),
        )
        if day == current and spec["sport"] == "running":
            featured["today_run"] = activity_id
        if spec.get("mark") == "intervals":
            featured["intervals"] = activity_id
        if spec.get("mark") == "long_bike":
            featured["long_bike"] = activity_id
        day += timedelta(days=1)
    return featured


def _session_for(weekday: int, is_today: bool, rng: random.Random) -> dict | None:
    if is_today:
        return {
            "sport": "running",
            "title": "Rodaje aeróbico (demo)",
            "duration_s": 48 * 60,
            "distance_m": 8400,
            "avg_hr": 138,
            "max_hr": 154,
            "cadence": 168,
            "calories": 620,
            "tss": 48,
            "te": 3.1,
            "elevation_m": 55,
            "zone_weights": (8, 62, 22, 6, 2),
            "compliance_pct": 96,
        }
    if weekday == 0:
        return {
            "sport": "swimming",
            "title": "Nado técnico (demo)",
            "duration_s": 40 * 60,
            "distance_m": 1800,
            "avg_hr": 128,
            "max_hr": 148,
            "cadence": 28,
            "calories": 420,
            "tss": 40,
            "te": 2.8,
            "elevation_m": 0,
            "zone_weights": (15, 55, 22, 6, 2),
        }
    if weekday == 1:
        return {
            "sport": "cycling",
            "title": "Bici base (demo)",
            "duration_s": 75 * 60,
            "distance_m": 32000,
            "avg_hr": 132,
            "max_hr": 156,
            "avg_power": 168,
            "norm_power": 176,
            "cadence": 86,
            "calories": 780,
            "tss": 62,
            "te": 3.0,
            "elevation_m": 280,
            "zone_weights": (12, 60, 20, 6, 2),
            "fluids_ml": 700,
        }
    if weekday == 2:
        laps = _interval_laps()
        return {
            "sport": "running",
            "title": "Series 400 y 800 (demo)",
            "duration_s": sum(lap["duration"] for lap in laps),
            "distance_m": int(sum(lap["distance"] for lap in laps) * 1000),
            "avg_hr": 154,
            "max_hr": 176,
            "cadence": 174,
            "calories": 640,
            "tss": 72,
            "te": 3.6,
            "anaerobic_te": 1.4,
            "elevation_m": 30,
            "zone_weights": (6, 28, 22, 30, 14),
            "laps": laps,
            "mark": "intervals",
            "compliance_pct": 97,
        }
    if weekday == 3:
        return {
            "sport": "strength",
            "title": "Fuerza general (demo)",
            "duration_s": 40 * 60,
            "distance_m": 0,
            "avg_hr": 112,
            "max_hr": 142,
            "calories": 280,
            "tss": 28,
            "te": 1.6,
            "elevation_m": 0,
            "zone_weights": (40, 45, 12, 3, 0),
        }
    if weekday == 4:
        return {
            "sport": "running",
            "title": "Rodaje suave (demo)",
            "duration_s": 50 * 60,
            "distance_m": 8600,
            "avg_hr": 136,
            "max_hr": 150,
            "cadence": 166,
            "calories": 560,
            "tss": 46,
            "te": 2.9,
            "elevation_m": 60,
            "zone_weights": (10, 70, 16, 3, 1),
        }
    if weekday == 5:
        long = rng.random() < 0.5
        if long:
            return {
                "sport": "cycling",
                "title": "Bici larga (demo)",
                "duration_s": 150 * 60,
                "distance_m": 62000,
                "avg_hr": 134,
                "max_hr": 162,
                "avg_power": 172,
                "norm_power": 188,
                "cadence": 84,
                "calories": 1450,
                "tss": 110,
                "te": 3.4,
                "elevation_m": 640,
                "zone_weights": (14, 58, 20, 6, 2),
                "fluids_ml": 1400,
                "cho_consumed_g": 130,
                "mark": "long_bike",
            }
        return {
            "sport": "running",
            "title": "Tirada larga (demo)",
            "duration_s": 85 * 60,
            "distance_m": 14500,
            "avg_hr": 142,
            "max_hr": 164,
            "cadence": 168,
            "calories": 980,
            "tss": 90,
            "te": 3.3,
            "elevation_m": 120,
            "zone_weights": (8, 64, 20, 6, 2),
        }
    return {
        "sport": "cycling",
        "title": "Rodillo suave (demo)",
        "duration_s": 45 * 60,
        "distance_m": 0,
        "avg_hr": 118,
        "max_hr": 136,
        "avg_power": 120,
        "norm_power": 124,
        "cadence": 82,
        "calories": 360,
        "tss": 24,
        "te": 2.0,
        "elevation_m": 0,
        "zone_weights": (30, 60, 8, 2, 0),
    }


def _interval_laps() -> list[dict]:
    laps = []
    pieces = [
        ("calentamiento", 2.0, 12 * 60, 132, 360),
        ("400 m", 0.4, 100, 166, 250),
        ("800 m", 0.8, 208, 162, 260),
        ("400 m", 0.4, 98, 168, 245),
        ("800 m", 0.8, 210, 164, 262),
        ("400 m", 0.4, 96, 170, 240),
        ("800 m", 0.8, 214, 163, 268),
        ("vuelta a la calma", 1.6, 10 * 60, 128, 375),
    ]
    for index, (kind, dist, dur, hr, pace) in enumerate(pieces, start=1):
        laps.append(
            {
                "index": index,
                "kind": kind,
                "distance": dist,
                "duration": dur,
                "avgHR": hr,
                "avgPace": pace,
                "avgPower": None,
            }
        )
    return laps


def _samples_from_laps(laps: list[dict]) -> list[dict]:
    samples = []
    minute = 0.0
    for lap in laps:
        steps = max(2, round(lap["duration"] / 60))
        for step in range(steps):
            wobble = 4 if "400" in lap["kind"] or "800" in lap["kind"] else 2
            samples.append(
                {
                    "minute": round(minute, 2),
                    "hr": lap["avgHR"] + (step % wobble) - 1,
                    "pace_s": lap["avgPace"],
                    "power": None,
                }
            )
            minute += lap["duration"] / steps / 60
    return samples


def _flat_samples(duration: int, hr: int, pace: int | None) -> list[dict]:
    samples = []
    steps = min(40, max(8, duration // 90))
    for index in range(steps):
        samples.append(
            {
                "minute": round(index * (duration / 60) / steps, 2),
                "hr": hr + (index % 5) - 2,
                "pace_s": pace,
                "power": None,
            }
        )
    return samples


def _plans(conn: sqlite3.Connection, current: date, _featured: dict) -> None:
    items = [
        (current, "running", "Rodaje aeróbico", 50 * 60, "07:15", 0, "garmin-calendar"),
        (current, "strength", "Fuerza de core", 30 * 60, "19:00", 0, "garmin-calendar"),
        (current + timedelta(days=6), "cycling", "Bici larga 2 h 30", 150 * 60, "09:00", 1, "garmin-calendar"),
        (current + timedelta(days=12), "running", "Tirada larga 1:20", 80 * 60, "09:30", 1, "garmin-calendar"),
        (current + timedelta(days=13), "swimming", "Test 400 m", 25 * 60, "18:30", 1, "garmin-calendar"),
    ]
    for day, sport, title, duration, start, key, source in items:
        conn.execute(
            """
            INSERT INTO planned_workout (
              date, sport, title, duration_s, tss, start_time, source, external_id, is_key, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day.isoformat(),
                sport,
                title,
                duration,
                None,
                start,
                source,
                f"demo-{day.isoformat()}-{sport}",
                key,
                "Sesión generada para la demostración",
            ),
        )


def _nutrition(conn: sqlite3.Connection, current: date) -> None:
    # Totales inventados y coherentes con las reglas de la API (margen de kcal y de g/kg).
    days = {
        -1: (430, 5.9, 140, 68, 2940),
        0: (450, 6.2, 145, 70, 3010),
        1: (380, 5.2, 140, 72, 2740),
    }
    meals_today = [
        ("08:00", "meal", "Desayuno", 90, 22, 12, "Avena, plátano y yogur (demo)"),
        ("09:30", "intra_session", "Rodaje aeróbico", 0, 0, 0, "Agua con un poco de sodio"),
        ("11:00", "recovery", "Recuperación", 55, 28, 6, "Batido y fruta"),
        ("14:00", "meal", "Comida", 130, 42, 18, "Arroz, legumbres y verdura"),
        ("17:30", "pre_session", "Merienda", 55, 12, 6, "Pan y queso fresco"),
        ("19:00", "snack", "Fuerza de core", 0, 0, 0, "Agua"),
        ("21:00", "meal", "Cena", 120, 41, 28, "Pasta y huevo"),
    ]
    for offset, (cho, per_kg, protein, fat, kcal) in days.items():
        day = current + timedelta(days=offset)
        weight = 72.4
        meals = meals_today if offset == 0 else [
            ("08:00", "meal", "Desayuno", round(cho * 0.22), 20, 10, "Menú de demostración"),
            ("14:00", "meal", "Comida", round(cho * 0.40), 45, 20, "Menú de demostración"),
            ("17:30", "snack", "Merienda", round(cho * 0.15), 12, 8, "Menú de demostración"),
            ("21:00", "meal", "Cena", cho - round(cho * 0.22) - round(cho * 0.40) - round(cho * 0.15), 40, 24, "Menú de demostración"),
        ]
        sessions = []
        if offset == 0:
            sessions = [
                {
                    "title": "Rodaje aeróbico",
                    "sport": "run",
                    "start": "09:30",
                    "duration_min": 50,
                    "cho_per_hour_g": 0,
                    "gels": {"count": 0, "cho_g_each": 30},
                    "bottles": [],
                    "water_ml": 400,
                    "sodium_mg": 250,
                    "notes": "Sesión corta: sin carbohidratos durante el entreno (demo)",
                },
                {
                    "title": "Bici larga reciente",
                    "sport": "bike",
                    "start": "09:00",
                    "duration_min": 150,
                    "cho_per_hour_g": 70,
                    "gels": {"count": 2, "cho_g_each": 30},
                    "bottles": [{"count": 2, "ml": 700, "cho_g": 40}],
                    "water_ml": 1400,
                    "sodium_mg": 800,
                    "notes": "Objetivo de demostración, no es una pauta real",
                },
            ]
        payload = {
            "date": day.isoformat(),
            "body_weight_kg": weight,
            "totals": {
                "kcal": kcal,
                "cho_g": cho,
                "cho_g_per_kg": per_kg,
                "protein_g": protein,
                "fat_g": fat,
            },
            "meals": [
                {
                    "time": item[0],
                    "type": item[1],
                    "name": item[2],
                    "cho_g": item[3],
                    "protein_g": item[4],
                    "fat_g": item[5],
                    "foods": item[6],
                }
                for item in meals
            ],
            "sessions": sessions,
            "hydration": {
                "daily_target_l": 3.0,
                "sodium_mg": 1400,
                "notes": "Cifra de demostración",
            },
            "notes": "Plan sintético de Casey, atleta ficticio. No es una prescripción.",
            "source": "demo",
            "schema_version": "1.0",
        }
        payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        conn.execute(
            """
            INSERT INTO nutrition_day (
              date, body_weight_kg, kcal, cho_g, cho_g_per_kg, protein_g, fat_g,
              hydration_l, sodium_mg, hydration_notes, notes, source, schema_version,
              generated_at, updated_at, warnings_json, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?)
            """,
            (
                day.isoformat(),
                weight,
                kcal,
                cho,
                per_kg,
                protein,
                fat,
                3.0,
                1400,
                "Cifra de demostración",
                payload["notes"],
                "demo",
                "1.0",
                now().isoformat(timespec="seconds"),
                now().isoformat(timespec="seconds"),
                payload_json,
            ),
        )
        for meal in payload["meals"]:
            conn.execute(
                """
                INSERT INTO nutrition_item (date, time, type, name, cho_g, protein_g, fat_g, foods)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    day.isoformat(),
                    meal["time"],
                    meal["type"],
                    meal["name"],
                    meal["cho_g"],
                    meal["protein_g"],
                    meal["fat_g"],
                    meal["foods"],
                ),
            )
        for session in sessions:
            conn.execute(
                """
                INSERT INTO fueling_session (
                  date, title, sport, start, duration_min, cho_per_hour_g,
                  gels_json, bottles_json, water_ml, sodium_mg, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    day.isoformat(),
                    session["title"],
                    session["sport"],
                    session["start"],
                    session["duration_min"],
                    session["cho_per_hour_g"],
                    json.dumps(session["gels"]),
                    json.dumps(session["bottles"]),
                    session["water_ml"],
                    session["sodium_mg"],
                    session["notes"],
                ),
            )
