"""Sincroniza Garmin Connect con la base SQLite del volumen.

    python -m fetch.sync
    python -m fetch.sync --scope health
    python -m fetch.sync --since 2026-01-01 --limit 20
    python -m fetch.sync --mfa-code 123456
    python -m fetch.login
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from api.app.clock import now, today
from api.app.db import init_db, session
from api.app.services.training import refresh_training_load
from fetch.garmin_auth import GarminLoginError, connect
from fetch.normalizer import normalize_hr_zones, normalize_laps, normalize_summary, samples_from_laps
from fetch.parse_health import (
    parse_body_battery,
    parse_hrv,
    parse_resting_hr,
    parse_sleep,
    parse_steps,
    parse_stress,
    parse_training_status,
    parse_vo2,
    parse_weight_entry,
)


def _status(conn, status: str, message: str, **extra) -> None:
    payload = {"status": status, "message": message, **extra}
    conn.execute(
        """
        INSERT INTO sync_state (key, value, updated_at) VALUES ('status', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """,
        (json.dumps(payload, ensure_ascii=False), now().isoformat(timespec="seconds")),
    )


def _try(fn, *args, label: str = "", **kwargs):
    for attempt in range(3):
        try:
            return fn(*args, **kwargs)
        except TypeError:
            if kwargs:
                try:
                    return fn(*args)
                except Exception as exc:
                    if attempt == 2 and label:
                        print(f"  aviso {label}: {exc}")
                    return None
            raise
        except Exception as exc:
            if attempt < 2:
                time.sleep(2**attempt)
            elif label:
                print(f"  aviso {label}: {exc}")
    return None


def _gpx_coords(api, activity_id: int) -> list[list[float]]:
    try:
        import garminconnect

        data = api.download_activity(
            activity_id,
            dl_fmt=garminconnect.Garmin.ActivityDownloadFormat.GPX,
        )
    except Exception:
        return []
    if not data:
        return []
    text = data.decode("utf-8", errors="ignore") if isinstance(data, bytes) else str(data)
    folder = Path(os.getenv("DATA_DIR") or "data") / "gpx"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{activity_id}.gpx").write_text(text, encoding="utf-8")
    except OSError:
        pass
    coords = re.findall(r'<trkpt lat="([\d.\-]+)" lon="([\d.\-]+)"', text)
    if len(coords) > 400:
        step = max(1, len(coords) // 400)
        coords = coords[::step]
    return [[round(float(lat), 5), round(float(lon), 5)] for lat, lon in coords]


def _upsert_activity(conn, summary: dict, detail: dict | None) -> None:
    conn.execute(
        """
        INSERT INTO activity (
          id, start_time, date, sport, title, duration_s, moving_s, distance_m,
          elevation_m, avg_hr, max_hr, avg_power, norm_power, avg_cadence, calories,
          tss, tss_source, aerobic_te, anaerobic_te, vo2max, avg_pace_s, avg_speed_kmh, source, raw_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'garmin', NULL)
        ON CONFLICT(id) DO UPDATE SET
          start_time = excluded.start_time,
          date = excluded.date,
          sport = excluded.sport,
          title = excluded.title,
          duration_s = excluded.duration_s,
          moving_s = excluded.moving_s,
          distance_m = excluded.distance_m,
          elevation_m = excluded.elevation_m,
          avg_hr = excluded.avg_hr,
          max_hr = excluded.max_hr,
          avg_power = excluded.avg_power,
          norm_power = excluded.norm_power,
          avg_cadence = excluded.avg_cadence,
          calories = excluded.calories,
          tss = COALESCE(excluded.tss, activity.tss),
          tss_source = COALESCE(excluded.tss_source, activity.tss_source),
          aerobic_te = excluded.aerobic_te,
          anaerobic_te = excluded.anaerobic_te,
          vo2max = excluded.vo2max,
          avg_pace_s = excluded.avg_pace_s,
          avg_speed_kmh = excluded.avg_speed_kmh,
          source = 'garmin'
        """,
        (
            summary["id"],
            summary["start_time"],
            summary["date"],
            summary["sport"],
            summary["title"],
            summary["duration_s"],
            summary["moving_s"],
            summary["distance_m"],
            summary["elevation_m"],
            summary["avg_hr"],
            summary["max_hr"],
            summary["avg_power"],
            summary["norm_power"],
            summary["avg_cadence"],
            summary["calories"],
            summary["tss"],
            summary["tss_source"],
            summary["aerobic_te"],
            summary["anaerobic_te"],
            summary["vo2max"],
            summary["avg_pace_s"],
            summary["avg_speed_kmh"],
        ),
    )
    if detail is None:
        return
    conn.execute(
        """
        INSERT INTO activity_detail (
          activity_id, laps_json, hr_zones_json, samples_json, route_json, fluids_ml, cho_consumed_g
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(activity_id) DO UPDATE SET
          laps_json = excluded.laps_json,
          hr_zones_json = excluded.hr_zones_json,
          samples_json = excluded.samples_json,
          route_json = excluded.route_json,
          fluids_ml = excluded.fluids_ml,
          cho_consumed_g = excluded.cho_consumed_g
        """,
        (
            summary["id"],
            json.dumps(detail["laps"], ensure_ascii=False),
            json.dumps(detail["hr_zones"], ensure_ascii=False),
            json.dumps(detail["samples"], ensure_ascii=False),
            json.dumps(detail["route"], ensure_ascii=False),
            summary.get("fluids_ml"),
            summary.get("cho_consumed_g"),
        ),
    )


def sync_activities(api, conn, *, limit: int | None, since: str | None, with_gpx: bool) -> int:
    known = {row["id"] for row in conn.execute("SELECT id FROM activity").fetchall()}
    print("Descargando actividades...")
    raw: list[dict] = []
    if limit:
        batch = _try(api.get_activities, 0, limit, label="actividades") or []
        raw.extend(batch)
    else:
        start = 0
        while True:
            batch = _try(api.get_activities, start, 100, label="actividades") or []
            if not batch:
                break
            raw.extend(batch)
            print(f"  {len(raw)} actividades listadas")
            if known and all(int(item.get("activityId") or 0) in known for item in batch):
                print("  Alcanzadas actividades ya guardadas.")
                break
            if len(batch) < 100:
                break
            start += 100
            time.sleep(0.3)
    if since:
        raw = [item for item in raw if (item.get("startTimeLocal") or "") >= since]

    saved = 0
    for item in raw:
        try:
            summary = normalize_summary(item)
        except Exception as exc:
            print(f"  aviso al normalizar {item.get('activityId')}: {exc}")
            continue
        if not summary["id"] or not summary["date"]:
            continue
        needs_detail = conn.execute(
            "SELECT 1 FROM activity_detail WHERE activity_id = ?",
            (summary["id"],),
        ).fetchone() is None
        detail = None
        if needs_detail:
            print(f"  detalle {summary['id']} {summary['title']}")
            splits = _try(api.get_activity_splits, summary["id"], label="parciales") or {}
            zones = _try(api.get_activity_hr_in_timezones, summary["id"], label="zonas") or []
            laps = normalize_laps(splits)
            route = _gpx_coords(api, summary["id"]) if with_gpx else []
            detail = {
                "laps": laps,
                "hr_zones": normalize_hr_zones(zones),
                "samples": samples_from_laps(laps),
                "route": route,
            }
            time.sleep(0.4)
        _upsert_activity(conn, summary, detail)
        saved += 1
    return saved


def _merge(bucket: dict, day: str, fields: dict) -> None:
    row = bucket.setdefault(day, {})
    for key, value in fields.items():
        if value is not None:
            row[key] = value


def sync_health(api, conn, *, days: int) -> int:
    end = today()
    start = end - timedelta(days=max(1, days) - 1)
    start_s, end_s = start.isoformat(), end.isoformat()
    print(f"Salud diaria {start_s} → {end_s}")
    bucket: dict[str, dict] = {}

    hrv_range = _try(api.get_hrv_data_range, start_s, end_s, label="hrv")
    if isinstance(hrv_range, dict):
        series = hrv_range.get("hrvSummaries") or hrv_range.get("hrvSummaryList") or []
        if isinstance(series, list):
            for item in series:
                if isinstance(item, dict):
                    day = str(item.get("calendarDate") or item.get("date") or "")[:10]
                    if day:
                        _merge(bucket, day, parse_hrv(item))
    rhr_range = _try(api.get_rhr_daily, start_s, end_s, label="fc reposo")
    if isinstance(rhr_range, list):
        for item in rhr_range:
            if isinstance(item, dict):
                day = str(item.get("calendarDate") or item.get("date") or "")[:10]
                if day:
                    _merge(bucket, day, {"resting_hr": parse_resting_hr(item)})
    bb = _try(api.get_body_battery, start_s, end_s, label="body battery")
    if isinstance(bb, list):
        for item in bb:
            if isinstance(item, dict):
                day = str(item.get("date") or item.get("calendarDate") or "")[:10]
                if day:
                    _merge(bucket, day, parse_body_battery(item, day))
    weight = _try(api.get_daily_last_weight, start_s, end_s, label="peso")
    if isinstance(weight, list):
        for item in weight:
            if isinstance(item, dict):
                day = str(item.get("calendarDate") or item.get("date") or "")[:10]
                if day:
                    _merge(bucket, day, {"weight_kg": parse_weight_entry(item)})
    steps = _try(api.get_daily_steps, start_s, end_s, label="pasos")
    if isinstance(steps, list):
        for item in steps:
            if isinstance(item, dict):
                day = str(item.get("calendarDate") or item.get("date") or "")[:10]
                if day:
                    _merge(bucket, day, {"steps": parse_steps(item)})

    # El día de hoy se completa con las llamadas diarias, que traen sueño y estrés.
    for offset in range((end - start).days + 1):
        day = (start + timedelta(days=offset)).isoformat()
        if offset == (end - start).days or day not in bucket:
            sleep = _try(api.get_sleep_data, day, label=f"sueño {day}")
            _merge(bucket, day, parse_sleep(sleep))
            if bucket.get(day, {}).get("hrv_ms") is None:
                _merge(bucket, day, parse_hrv(_try(api.get_hrv_data, day, label=f"hrv {day}")))
            if bucket.get(day, {}).get("resting_hr") is None:
                _merge(bucket, day, {"resting_hr": parse_resting_hr(_try(api.get_rhr_day, day, label=f"rhr {day}"))})
            _merge(bucket, day, {"stress_avg": parse_stress(_try(api.get_stress_data, day, label=f"estrés {day}"))})
            stats = _try(api.get_stats, day, label=f"stats {day}")
            if isinstance(stats, dict):
                _merge(bucket, day, {"steps": parse_steps(stats), "resting_hr": parse_resting_hr(stats)})
            time.sleep(0.2)

    vo2 = parse_vo2(_try(api.get_max_metrics, end_s, label="vo2"))
    status = parse_training_status(_try(api.get_training_status, end_s, label="estado"))
    _merge(bucket, end_s, {**vo2, "training_status": status})

    columns = [
        "sleep_s", "deep_s", "rem_s", "light_s", "sleep_score", "hrv_ms", "hrv_status",
        "hrv_low", "hrv_high", "resting_hr", "body_battery_wake", "body_battery_now",
        "body_battery_high", "stress_avg", "steps", "weight_kg", "vo2max_run",
        "vo2max_bike", "training_status", "sweat_ml",
    ]
    saved = 0
    for day, fields in bucket.items():
        if not any(fields.get(column) is not None for column in columns):
            continue
        existing = conn.execute("SELECT * FROM daily_health WHERE date = ?", (day,)).fetchone()
        merged = {column: fields.get(column) for column in columns}
        if existing is not None:
            for column in columns:
                if merged[column] is None:
                    merged[column] = existing[column]
        values = [day, *[merged[column] for column in columns], "garmin"]
        placeholders = ", ".join(["?"] * len(values))
        updates = ", ".join(f"{column} = excluded.{column}" for column in columns)
        conn.execute(
            f"""
            INSERT INTO daily_health (date, {", ".join(columns)}, source)
            VALUES ({placeholders})
            ON CONFLICT(date) DO UPDATE SET {updates}, source = 'garmin'
            """,
            values,
        )
        saved += 1
    return saved


def _sport_key(value) -> str | None:
    if isinstance(value, dict):
        value = value.get("sportTypeKey") or value.get("typeKey") or value.get("sportType") or ""
    text = str(value or "").lower()
    if "run" in text:
        return "running"
    if "bik" in text or "cycl" in text:
        return "cycling"
    if "swim" in text:
        return "swimming"
    if "strength" in text or "fitness" in text:
        return "strength"
    return "other" if text else None


def sync_planned(api, conn) -> int:
    start = today() - timedelta(days=7)
    end = today() + timedelta(days=21)
    items = _try(api.get_scheduled_workouts_by_period, start.isoformat(), end.isoformat(), label="plan")
    if not isinstance(items, list) or not items:
        month = _try(api.get_scheduled_workouts, today().year, today().month, label="calendario")
        items = (month or {}).get("calendarItems") if isinstance(month, dict) else []
    saved = 0
    for item in items or []:
        if not isinstance(item, dict):
            continue
        day = str(item.get("date") or item.get("calendarDate") or item.get("scheduledDate") or "")[:10]
        if len(day) != 10:
            continue
        title = item.get("title") or item.get("workoutName") or item.get("name") or "Entreno planificado"
        sport = _sport_key(item.get("sportType") or item.get("sport") or item.get("workoutSportType"))
        duration = item.get("estimatedDurationInSecs") or item.get("duration") or item.get("durationInSeconds")
        external = item.get("scheduledWorkoutId") or item.get("workoutScheduleId") or item.get("id")
        external_id = f"garmin-{external}" if external else f"garmin-{day}-{title}"
        is_key = 1 if (duration or 0) >= 5400 or any(word in title.lower() for word in ("larga", "largo", "test", "series")) else 0
        conn.execute(
            """
            INSERT INTO planned_workout (
              date, sport, title, duration_s, tss, start_time, source, external_id, is_key, notes
            ) VALUES (?, ?, ?, ?, ?, ?, 'garmin', ?, ?, ?)
            ON CONFLICT(external_id) DO UPDATE SET
              date = excluded.date,
              sport = excluded.sport,
              title = excluded.title,
              duration_s = excluded.duration_s,
              is_key = excluded.is_key
            """,
            (
                day,
                sport,
                title,
                int(duration) if duration else None,
                None,
                None,
                external_id,
                is_key,
                None,
            ),
        )
        saved += 1
    return saved


def run(
    *,
    scope: str = "all",
    since: str | None = None,
    limit: int | None = None,
    mfa_code: str | None = None,
    with_gpx: bool = True,
    health_days: int | None = None,
) -> None:
    init_db()
    with session() as conn:
        _status(conn, "running", "Conectando con Garmin Connect...", scope=scope)
    try:
        api = connect(mfa_code)
    except GarminLoginError as exc:
        with session() as conn:
            _status(conn, "error", str(exc), scope=scope)
        raise

    try:
        with session() as conn:
            messages = []
            if scope in {"all", "activities"}:
                count = sync_activities(api, conn, limit=limit, since=since, with_gpx=with_gpx)
                planned = sync_planned(api, conn)
                messages.append(f"{count} actividades, {planned} sesiones planificadas")
            if scope in {"all", "health"}:
                if health_days is None:
                    done = conn.execute(
                        "SELECT value FROM sync_state WHERE key = 'health_backfill_done'"
                    ).fetchone()
                    health_days = 3 if done else 60
                saved = sync_health(api, conn, days=health_days)
                conn.execute(
                    """
                    INSERT INTO sync_state (key, value, updated_at) VALUES ('health_backfill_done', '1', ?)
                    ON CONFLICT(key) DO UPDATE SET value = '1', updated_at = excluded.updated_at
                    """,
                    (now().isoformat(timespec="seconds"),),
                )
                messages.append(f"{saved} días de salud")
            refresh_training_load(conn)
            _status(conn, "ok", "Sincronización completada: " + "; ".join(messages), scope=scope)
        print("Sincronización completada.")
    except Exception as exc:
        with session() as conn:
            _status(conn, "error", str(exc), scope=scope)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sincroniza Garmin Connect con Endurance HQ")
    parser.add_argument("--scope", choices=["all", "activities", "health"], default="all")
    parser.add_argument("--since", help="Solo actividades desde esta fecha (AAAA-MM-DD)")
    parser.add_argument("--limit", type=int, help="Máximo de actividades a listar")
    parser.add_argument("--mfa-code", help="Código de un solo uso si Garmin pide MFA")
    parser.add_argument("--no-gpx", action="store_true", help="No descarga el GPX")
    parser.add_argument("--health-days", type=int, help="Días de salud a recuperar")
    args = parser.parse_args(argv)
    try:
        run(
            scope=args.scope,
            since=args.since,
            limit=args.limit,
            mfa_code=args.mfa_code,
            with_gpx=not args.no_gpx,
            health_days=args.health_days,
        )
    except GarminLoginError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
