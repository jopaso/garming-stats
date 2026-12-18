from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from typing import Any

from api.app.calculations import (
    estimate_tss,
    fitness_series,
    form_label,
    hr_zones_from_max,
    power_zones_from_ftp,
)
from api.app.clock import now, today

SPORT_FROM_PLAN = {
    "run": "running",
    "bike": "cycling",
    "swim": "swimming",
    "strength": "strength",
    "other": "other",
    "running": "running",
    "cycling": "cycling",
    "swimming": "swimming",
}


def load_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    if row is None:
        return {
            "ftp_w": None,
            "hr_max": None,
            "lthr": None,
            "run_threshold_pace_s": None,
            "swim_threshold_pace_s": None,
            "weight_kg": None,
            "hr_zones": None,
            "updated_at": None,
        }
    zones = json.loads(row["hr_zones_json"]) if row["hr_zones_json"] else None
    return {
        "ftp_w": row["ftp_w"],
        "hr_max": row["hr_max"],
        "lthr": row["lthr"],
        "run_threshold_pace_s": row["run_threshold_pace_s"],
        "swim_threshold_pace_s": row["swim_threshold_pace_s"],
        "weight_kg": row["weight_kg"],
        "hr_zones": zones,
        "updated_at": row["updated_at"],
    }


def settings_history(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM settings_history ORDER BY effective_date, id"
    ).fetchall()
    return [dict(row) for row in rows]


def save_settings(conn: sqlite3.Connection, incoming: dict[str, Any]) -> dict[str, Any]:
    current = load_settings(conn)
    merged = {
        "ftp_w": incoming.get("ftp_w", current["ftp_w"]),
        "hr_max": incoming.get("hr_max", current["hr_max"]),
        "lthr": incoming.get("lthr", current["lthr"]),
        "run_threshold_pace_s": incoming.get("run_threshold_pace_s", current["run_threshold_pace_s"]),
        "swim_threshold_pace_s": incoming.get("swim_threshold_pace_s", current["swim_threshold_pace_s"]),
        "weight_kg": incoming.get("weight_kg", current["weight_kg"]),
        "hr_zones": incoming["hr_zones"] if "hr_zones" in incoming and incoming["hr_zones"] is not None else current["hr_zones"],
    }
    if merged["hr_max"] and merged["lthr"] and merged["lthr"] >= merged["hr_max"]:
        from api.app.errors import APIError

        raise APIError(
            422,
            "validation_error",
            "Los ajustes no son coherentes",
            [{"field": "lthr", "problem": "la FC umbral debe ser menor que la FC máxima"}],
        )
    if "hr_zones" not in incoming and "hr_max" in incoming and incoming.get("hr_max"):
        merged["hr_zones"] = hr_zones_from_max(int(incoming["hr_max"]))
    elif merged["hr_zones"] is None and merged["hr_max"]:
        merged["hr_zones"] = hr_zones_from_max(int(merged["hr_max"]))
    if merged["hr_zones"]:
        for zone in merged["hr_zones"]:
            if zone["min_bpm"] > zone["max_bpm"]:
                from api.app.errors import APIError

                raise APIError(
                    422,
                    "validation_error",
                    "Los ajustes no son coherentes",
                    [{"field": "hr_zones", "problem": "el mínimo de una zona no puede superar el máximo"}],
                )
    updated_at = now().isoformat(timespec="seconds")
    zones_json = json.dumps(merged["hr_zones"], ensure_ascii=False) if merged["hr_zones"] else None
    conn.execute(
        """
        INSERT INTO settings (
          id, ftp_w, hr_max, lthr, run_threshold_pace_s, swim_threshold_pace_s,
          weight_kg, hr_zones_json, updated_at
        ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          ftp_w = excluded.ftp_w,
          hr_max = excluded.hr_max,
          lthr = excluded.lthr,
          run_threshold_pace_s = excluded.run_threshold_pace_s,
          swim_threshold_pace_s = excluded.swim_threshold_pace_s,
          weight_kg = excluded.weight_kg,
          hr_zones_json = excluded.hr_zones_json,
          updated_at = excluded.updated_at
        """,
        (
            merged["ftp_w"],
            merged["hr_max"],
            merged["lthr"],
            merged["run_threshold_pace_s"],
            merged["swim_threshold_pace_s"],
            merged["weight_kg"],
            zones_json,
            updated_at,
        ),
    )
    conn.execute(
        """
        INSERT INTO settings_history (
          effective_date, ftp_w, hr_max, lthr, run_threshold_pace_s,
          swim_threshold_pace_s, weight_kg, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            today().isoformat(),
            merged["ftp_w"],
            merged["hr_max"],
            merged["lthr"],
            merged["run_threshold_pace_s"],
            merged["swim_threshold_pace_s"],
            merged["weight_kg"],
            updated_at,
        ),
    )
    merged["updated_at"] = updated_at
    refresh_training_load(conn)
    return merged


def _activity_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def refresh_training_load(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    settings = load_settings(conn)
    rows = conn.execute("SELECT * FROM activity ORDER BY date, start_time").fetchall()
    daily: dict[str, float] = {}
    for row in rows:
        item = _activity_dict(row)
        tss, source = estimate_tss(item, settings)
        if item.get("tss") != tss or item.get("tss_source") != source:
            conn.execute(
                "UPDATE activity SET tss = ?, tss_source = ? WHERE id = ?",
                (tss, source, item["id"]),
            )
        daily[item["date"]] = daily.get(item["date"], 0) + float(tss)
    conn.execute("DELETE FROM fitness_daily")
    if not daily:
        return []
    start = date.fromisoformat(min(daily))
    end = max(date.fromisoformat(max(daily)), today())
    series = fitness_series(daily, start, end)
    conn.executemany(
        "INSERT INTO fitness_daily (date, tss, ctl, atl, tsb) VALUES (?, ?, ?, ?, ?)",
        [(p["date"], p["tss"], p["ctl"], p["atl"], p["tsb"]) for p in series],
    )
    return series


def fitness_points(conn: sqlite3.Connection, days: int, sport: str | None = None) -> list[dict[str, Any]]:
    if sport and sport != "all":
        settings = load_settings(conn)
        rows = conn.execute(
            "SELECT * FROM activity WHERE sport = ? ORDER BY date",
            (sport,),
        ).fetchall()
        daily: dict[str, float] = {}
        for row in rows:
            item = _activity_dict(row)
            tss, _source = estimate_tss(item, settings)
            daily[item["date"]] = daily.get(item["date"], 0) + float(tss)
        if not daily:
            return []
        start = date.fromisoformat(min(daily))
        series = fitness_series(daily, start, today())
    else:
        series = refresh_training_load(conn)
    if days <= 0:
        return series
    cutoff = (today() - timedelta(days=days - 1)).isoformat()
    return [point for point in series if point["date"] >= cutoff]


def activity_summary(row: sqlite3.Row) -> dict[str, Any]:
    distance_m = row["distance_m"] or 0
    return {
        "id": row["id"],
        "title": row["title"],
        "sport": row["sport"],
        "start_time": row["start_time"],
        "date": row["date"],
        "duration_s": row["duration_s"],
        "moving_s": row["moving_s"],
        "distance_km": round(distance_m / 1000, 2),
        "elevation_m": row["elevation_m"],
        "avg_hr": row["avg_hr"],
        "max_hr": row["max_hr"],
        "avg_power": row["avg_power"],
        "norm_power": row["norm_power"],
        "avg_cadence": row["avg_cadence"],
        "calories": row["calories"],
        "tss": row["tss"],
        "tss_source": row["tss_source"],
        "aerobic_te": row["aerobic_te"],
        "avg_pace_s": row["avg_pace_s"],
        "avg_speed_kmh": row["avg_speed_kmh"],
        "source": row["source"],
        "cho_consumed_g": row["cho_consumed_g"] if "cho_consumed_g" in row.keys() else None,
        "fluids_ml": row["fluids_ml"] if "fluids_ml" in row.keys() else None,
    }


def list_activities(
    conn: sqlite3.Connection,
    *,
    sport: str | None,
    start: str | None,
    end: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    clauses = []
    params: list[Any] = []
    if sport and sport not in {"all", "todas"}:
        clauses.append("activity.sport = ?")
        params.append(sport)
    if start:
        clauses.append("activity.date >= ?")
        params.append(start)
    if end:
        clauses.append("activity.date <= ?")
        params.append(end)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT activity.*, activity_detail.cho_consumed_g, activity_detail.fluids_ml
        FROM activity
        LEFT JOIN activity_detail ON activity_detail.activity_id = activity.id
        {where} ORDER BY activity.start_time DESC LIMIT ?
        """,
        params,
    ).fetchall()
    return [activity_summary(row) for row in rows]


def get_activity(conn: sqlite3.Connection, activity_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM activity WHERE id = ?", (activity_id,)).fetchone()
    if row is None:
        return None
    detail = conn.execute(
        "SELECT * FROM activity_detail WHERE activity_id = ?",
        (activity_id,),
    ).fetchone()
    payload = activity_summary(row)
    laps = json.loads(detail["laps_json"]) if detail else []
    zones = json.loads(detail["hr_zones_json"]) if detail else []
    samples = json.loads(detail["samples_json"]) if detail else []
    route = json.loads(detail["route_json"]) if detail else []
    zone_total = sum(int(z.get("seconds") or 0) for z in zones) or 0
    for zone in zones:
        seconds = int(zone.get("seconds") or 0)
        zone["pct"] = round(100 * seconds / zone_total) if zone_total else 0
    payload.update(
        {
            "laps": laps,
            "hr_zones": zones,
            "samples": samples,
            "route": route,
            "compliance_pct": None if detail is None else detail["compliance_pct"],
            "fluids_ml": None if detail is None else detail["fluids_ml"],
            "cho_consumed_g": None if detail is None else detail["cho_consumed_g"],
        }
    )
    planned = conn.execute(
        """
        SELECT * FROM planned_workout
        WHERE date = ? AND (sport = ? OR sport IS NULL)
        ORDER BY is_key DESC, duration_s DESC
        LIMIT 1
        """,
        (row["date"], row["sport"]),
    ).fetchone()
    payload["planned"] = None if planned is None else _planned_dict(planned)
    if payload["compliance_pct"] is None and planned and planned["duration_s"]:
        payload["compliance_pct"] = _compliance(row["duration_s"], planned["duration_s"])
    return payload


def _compliance(done_s: int, planned_s: int) -> float:
    if planned_s <= 0:
        return 100
    ratio = 1 - abs(done_s - planned_s) / planned_s
    return round(max(0, min(1, ratio)) * 100)


def _planned_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "date": row["date"],
        "sport": row["sport"],
        "title": row["title"],
        "duration_s": row["duration_s"],
        "tss": row["tss"],
        "start_time": row["start_time"],
        "source": row["source"],
        "is_key": bool(row["is_key"]),
        "notes": row["notes"],
    }


def list_planned(conn: sqlite3.Connection, start: str, end: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM planned_workout
        WHERE date >= ? AND date <= ?
        ORDER BY date, start_time
        """,
        (start, end),
    ).fetchall()
    items = []
    for row in rows:
        item = _planned_dict(row)
        match = conn.execute(
            """
            SELECT id, title, distance_m, duration_s FROM activity
            WHERE date = ? AND sport = ?
            ORDER BY start_time LIMIT 1
            """,
            (row["date"], row["sport"]),
        ).fetchone()
        if match is not None:
            item["matched_activity"] = {
                "id": match["id"],
                "title": match["title"],
                "distance_km": round((match["distance_m"] or 0) / 1000, 2),
                "duration_s": match["duration_s"],
            }
        else:
            item["matched_activity"] = None
        items.append(item)
    return items


def health_days(conn: sqlite3.Connection, start: str, end: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM daily_health WHERE date >= ? AND date <= ? ORDER BY date",
        (start, end),
    ).fetchall()
    return [dict(row) for row in rows]


def performance_view(conn: sqlite3.Connection, sport: str, days: int) -> dict[str, Any]:
    internal = {"bike": "cycling", "run": "running", "swim": "swimming"}.get(sport, sport)
    series = fitness_points(conn, days, None if internal in {"", "all"} else internal)
    latest = series[-1] if series else None
    settings = load_settings(conn)
    history = settings_history(conn)
    ftp_history = [
        {"date": row["effective_date"], "ftp_w": row["ftp_w"]}
        for row in history
        if row["ftp_w"]
    ]
    # Un punto por día: si se guarda varias veces el mismo día, se queda el último.
    collapsed: dict[str, int] = {}
    for point in ftp_history:
        collapsed[point["date"]] = point["ftp_w"]
    ftp_history = [{"date": day, "ftp_w": ftp} for day, ftp in collapsed.items()]
    ftp_delta = None
    if len(ftp_history) >= 2:
        ftp_delta = ftp_history[-1]["ftp_w"] - ftp_history[0]["ftp_w"]
    elif len(ftp_history) == 1:
        ftp_delta = 0
    weight = settings.get("weight_kg")
    ftp = settings.get("ftp_w")
    vo2_row = conn.execute(
        """
        SELECT vo2max_run, vo2max_bike, training_status, date
        FROM daily_health
        WHERE vo2max_run IS NOT NULL OR vo2max_bike IS NOT NULL OR training_status IS NOT NULL
        ORDER BY date DESC LIMIT 1
        """
    ).fetchone()
    status = None
    if vo2_row and vo2_row["training_status"]:
        status = vo2_row["training_status"]
    tsb = latest["tsb"] if latest else 0
    return {
        "sport": sport,
        "ctl": latest["ctl"] if latest else None,
        "atl": latest["atl"] if latest else None,
        "tsb": latest["tsb"] if latest else None,
        "status": form_label(tsb, status),
        "series": series,
        "ftp_w": ftp,
        "w_per_kg": round(ftp / weight, 2) if ftp and weight else None,
        "ftp_delta_w": ftp_delta,
        "ftp_history": ftp_history,
        "vo2max_run": None if vo2_row is None else vo2_row["vo2max_run"],
        "vo2max_bike": None if vo2_row is None else vo2_row["vo2max_bike"],
        "power_zones": power_zones_from_ftp(int(ftp)) if ftp else [],
        "hr_zones": settings.get("hr_zones") or (hr_zones_from_max(int(settings["hr_max"])) if settings.get("hr_max") else []),
        "weight_kg": weight,
    }


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def goal_view(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM goal WHERE id = 1").fetchone()
    if row is None or not row["race_name"] or not row["race_date"]:
        return {"configured": False}
    race_day = date.fromisoformat(row["race_date"])
    phases = json.loads(row["phases_json"] or "[]")
    targets = json.loads(row["targets_json"] or "{}")
    current = today()
    days_left = (race_day - current).days
    plan_start = date.fromisoformat(phases[0]["start"]) if phases else current
    total_days = max(1, (race_day - plan_start).days)
    elapsed = min(max(0, (current - plan_start).days), total_days)
    progress = round(100 * elapsed / total_days)
    week_count = max(1, round(total_days / 7))
    week_index = min(week_count, max(1, elapsed // 7 + 1))
    active = None
    for phase in phases:
        if phase["start"] <= current.isoformat() <= phase["end"]:
            active = phase
            break
    if active is None and phases:
        active = phases[-1] if current > race_day else phases[0]
    series = refresh_training_load(conn)
    latest = series[-1] if series else None
    settings = load_settings(conn)
    week_start = _monday(current)
    week_rows = conn.execute(
        "SELECT sport, duration_s, distance_m FROM activity WHERE date >= ? AND date <= ?",
        (week_start.isoformat(), (week_start + timedelta(days=6)).isoformat()),
    ).fetchall()
    week_hours = sum(r["duration_s"] or 0 for r in week_rows) / 3600
    phase_start = active["start"] if active else plan_start.isoformat()
    phase_rows = conn.execute(
        "SELECT sport, distance_m FROM activity WHERE date >= ? AND date <= ?",
        (phase_start, current.isoformat()),
    ).fetchall()
    volume = {"swimming": 0.0, "cycling": 0.0, "running": 0.0}
    for item in phase_rows:
        if item["sport"] in volume:
            volume[item["sport"]] += (item["distance_m"] or 0) / 1000
    key_rows = conn.execute(
        """
        SELECT * FROM planned_workout
        WHERE date >= ? AND date < ? AND is_key = 1
        ORDER BY date LIMIT 6
        """,
        (current.isoformat(), (current + timedelta(days=21)).isoformat()),
    ).fetchall()
    done_keys = conn.execute(
        """
        SELECT COUNT(*) AS n FROM planned_workout p
        WHERE p.date >= ? AND p.date <= ? AND p.is_key = 1
          AND EXISTS (
            SELECT 1 FROM activity a WHERE a.date = p.date AND a.sport = p.sport
          )
        """,
        (week_start.isoformat(), (week_start + timedelta(days=6)).isoformat()),
    ).fetchone()["n"]
    planned_keys = conn.execute(
        """
        SELECT COUNT(*) AS n FROM planned_workout
        WHERE date >= ? AND date <= ? AND is_key = 1
        """,
        (week_start.isoformat(), (week_start + timedelta(days=6)).isoformat()),
    ).fetchone()["n"]
    return {
        "configured": True,
        "race_name": row["race_name"],
        "race_date": row["race_date"],
        "location": row["location"],
        "days_left": days_left,
        "progress_pct": progress,
        "week_index": week_index,
        "week_count": week_count,
        "phase": active,
        "phases": [
            {**phase, "active": active is not None and phase["start"] == active["start"] and phase["name"] == active["name"]}
            for phase in phases
        ],
        "targets": {
            "weekly_hours_low": targets.get("weekly_hours_low"),
            "weekly_hours_high": targets.get("weekly_hours_high"),
            "weekly_hours_done": round(week_hours, 1),
            "ctl_target": targets.get("ctl"),
            "ctl_current": None if latest is None else latest["ctl"],
            "ftp_target": targets.get("ftp_w"),
            "ftp_current": settings.get("ftp_w"),
            "key_sessions_target": targets.get("key_sessions_per_week") or planned_keys,
            "key_sessions_done": done_keys,
        },
        "volume_km": {key: round(value, 1) for key, value in volume.items()},
        "upcoming_key": [_planned_dict(item) for item in key_rows],
    }


def save_goal(conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
    updated_at = now().isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO goal (id, race_name, race_date, location, phases_json, targets_json, updated_at)
        VALUES (1, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          race_name = excluded.race_name,
          race_date = excluded.race_date,
          location = excluded.location,
          phases_json = excluded.phases_json,
          targets_json = excluded.targets_json,
          updated_at = excluded.updated_at
        """,
        (
            payload["race_name"],
            payload["race_date"],
            payload.get("location") or "",
            json.dumps(payload.get("phases") or [], ensure_ascii=False),
            json.dumps(payload.get("targets") or {}, ensure_ascii=False),
            updated_at,
        ),
    )
    return goal_view(conn)


def apply_goal_from_env(conn: sqlite3.Connection) -> None:
    from api.app.config import get_settings

    settings = get_settings()
    if not settings.goal_race_name or not settings.goal_race_date:
        return
    existing = conn.execute("SELECT race_name FROM goal WHERE id = 1").fetchone()
    if existing and existing["race_name"]:
        return
    save_goal(
        conn,
        {
            "race_name": settings.goal_race_name,
            "race_date": settings.goal_race_date,
            "location": settings.goal_race_location,
            "phases": [],
            "targets": {},
        },
    )


def analysis_view(conn: sqlite3.Connection) -> dict[str, Any]:
    start = (today() - timedelta(days=27)).isoformat()
    rows = conn.execute(
        "SELECT * FROM activity WHERE date >= ? ORDER BY date",
        (start,),
    ).fetchall()
    by_sport: dict[str, dict[str, float]] = {}
    zone_seconds = {i: 0 for i in range(1, 6)}
    for row in rows:
        bucket = by_sport.setdefault(row["sport"], {"duration_s": 0, "distance_m": 0, "tss": 0, "count": 0})
        bucket["duration_s"] += row["duration_s"] or 0
        bucket["distance_m"] += row["distance_m"] or 0
        bucket["tss"] += row["tss"] or 0
        bucket["count"] += 1
        detail = conn.execute(
            "SELECT hr_zones_json FROM activity_detail WHERE activity_id = ?",
            (row["id"],),
        ).fetchone()
        if detail:
            for zone in json.loads(detail["hr_zones_json"] or "[]"):
                number = int(zone.get("zone") or 0)
                if number in zone_seconds:
                    zone_seconds[number] += int(zone.get("seconds") or 0)
    total_zone = sum(zone_seconds.values()) or 1
    prs = _personal_records(conn)
    return {
        "from": start,
        "to": today().isoformat(),
        "by_sport": [
            {
                "sport": sport,
                "hours": round(values["duration_s"] / 3600, 1),
                "distance_km": round(values["distance_m"] / 1000, 1),
                "tss": round(values["tss"]),
                "count": int(values["count"]),
            }
            for sport, values in sorted(by_sport.items())
        ],
        "hr_zones": [
            {"zone": zone, "seconds": seconds, "pct": round(100 * seconds / total_zone)}
            for zone, seconds in zone_seconds.items()
        ],
        "records": prs,
        "pending": [
            "Avisos de carga alta o HRV baja",
            "Desacople de FC y ritmo",
            "Informes del bot analista en cada actividad",
            "Exportar a PDF",
        ],
    }


def _personal_records(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    distances = {
        "running": [(1, "1 km"), (5, "5 km"), (10, "10 km"), (21.097, "Media maratón")],
        "cycling": [(40, "40 km"), (90, "90 km")],
        "swimming": [(0.4, "400 m"), (1.5, "1500 m")],
    }
    records: dict[str, list[dict[str, Any]]] = {}
    for sport, marks in distances.items():
        rows = conn.execute(
            "SELECT id, title, date, distance_m, duration_s, avg_pace_s FROM activity WHERE sport = ?",
            (sport,),
        ).fetchall()
        found = []
        for km, label in marks:
            candidates = [row for row in rows if (row["distance_m"] or 0) >= km * 1000 * 0.95 and row["avg_pace_s"]]
            if not candidates:
                continue
            best = min(candidates, key=lambda row: row["avg_pace_s"])
            found.append(
                {
                    "label": label,
                    "activity_id": best["id"],
                    "date": best["date"],
                    "title": best["title"],
                    "pace_s": best["avg_pace_s"],
                }
            )
        records[sport] = found
    return records


def dashboard(conn: sqlite3.Connection, day: date | None = None) -> dict[str, Any]:
    current = day or today()
    iso = current.isoformat()
    week_start = _monday(current)
    week_end = week_start + timedelta(days=6)
    planned = list_planned(conn, iso, iso)
    plan_row = conn.execute(
        "SELECT payload_json, updated_at, warnings_json FROM nutrition_day WHERE date = ?",
        (iso,),
    ).fetchone()
    nutrition = None
    next_meal = None
    if plan_row is not None:
        nutrition = json.loads(plan_row["payload_json"])
        nutrition["updated_at"] = plan_row["updated_at"]
        nutrition["warnings"] = json.loads(plan_row["warnings_json"] or "[]")
        clock = now()
        hhmm = clock.strftime("%H:%M")
        upcoming = [meal for meal in nutrition.get("meals") or [] if meal.get("time", "") > hhmm]
        next_meal = upcoming[0] if upcoming else None
    health = conn.execute("SELECT * FROM daily_health WHERE date = ?", (iso,)).fetchone()
    series = fitness_points(conn, 60, None)
    latest = series[-1] if series else None
    status_row = conn.execute(
        """
        SELECT training_status FROM daily_health
        WHERE training_status IS NOT NULL ORDER BY date DESC LIMIT 1
        """
    ).fetchone()
    week_rows = conn.execute(
        "SELECT duration_s, distance_m, tss FROM activity WHERE date >= ? AND date <= ?",
        (week_start.isoformat(), week_end.isoformat()),
    ).fetchall()
    week_seconds = sum(r["duration_s"] or 0 for r in week_rows)
    goal = goal_view(conn)
    target_hours = None
    if goal.get("configured"):
        high = goal["targets"].get("weekly_hours_high")
        low = goal["targets"].get("weekly_hours_low")
        if high and low:
            target_hours = (low + high) / 2
        else:
            target_hours = high or low
    recent = list_activities(conn, sport=None, start=None, end=None, limit=5)
    demo = conn.execute("SELECT value FROM sync_state WHERE key = 'demo'").fetchone()
    sync = conn.execute("SELECT value, updated_at FROM sync_state WHERE key = 'status'").fetchone()
    sync_payload = json.loads(sync["value"]) if sync and sync["value"] else None
    return {
        "date": iso,
        "demo": bool(demo and demo["value"] == "1"),
        "goal": {
            "name": goal.get("race_name"),
            "days_left": goal.get("days_left"),
            "date": goal.get("race_date"),
            "location": goal.get("location"),
            "phase": None if not goal.get("phase") else goal["phase"].get("name"),
            "progress_pct": goal.get("progress_pct"),
            "week_index": goal.get("week_index"),
            "week_count": goal.get("week_count"),
        }
        if goal.get("configured")
        else None,
        "planned": planned,
        "nutrition": nutrition,
        "next_meal": next_meal,
        "health": None if health is None else dict(health),
        "fitness": {
            "ctl": None if latest is None else latest["ctl"],
            "atl": None if latest is None else latest["atl"],
            "tsb": None if latest is None else latest["tsb"],
            "status": form_label(
                0 if latest is None else latest["tsb"],
                None if status_row is None else status_row["training_status"],
            ),
            "series": [{"date": p["date"], "ctl": p["ctl"]} for p in series],
        },
        "week": {
            "start": week_start.isoformat(),
            "iso_week": current.isocalendar()[1],
            "seconds": week_seconds,
            "distance_km": round(sum((r["distance_m"] or 0) for r in week_rows) / 1000, 1),
            "tss": round(sum(r["tss"] or 0 for r in week_rows)),
            "sessions": len(week_rows),
            "target_hours": target_hours,
            "pct": round(100 * (week_seconds / 3600) / target_hours) if target_hours else None,
        },
        "recent_activities": recent,
        "sync": sync_payload,
    }


def is_demo(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM sync_state WHERE key = 'demo'").fetchone()
    return bool(row and row["value"] == "1")
