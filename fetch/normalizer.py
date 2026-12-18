from __future__ import annotations

"""Convierte respuestas de Garmin Connect al formato que guarda la base."""

SPORT_MAP = {
    "running": "running",
    "trail_running": "running",
    "treadmill_running": "running",
    "cycling": "cycling",
    "road_biking": "cycling",
    "road_cycling": "cycling",
    "indoor_cycling": "cycling",
    "virtual_ride": "cycling",
    "mountain_biking": "cycling",
    "swimming": "swimming",
    "open_water_swimming": "swimming",
    "lap_swimming": "swimming",
    "pool_swimming": "swimming",
    "strength_training": "strength",
    "indoor_cardio": "strength",
    "fitness_equipment": "strength",
}


def sport_of(activity: dict) -> str:
    raw = (activity.get("activityType") or {}).get("typeKey") or activity.get("sportTypeKey") or "other"
    return SPORT_MAP.get(str(raw).lower(), "other")


def _num(value, default=None):
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_summary(activity: dict) -> dict:
    sport = sport_of(activity)
    avg_speed = _num(activity.get("averageSpeed"), 0) or 0
    distance_m = _num(activity.get("distance"), 0) or 0
    duration = int(round(_num(activity.get("duration"), 0) or 0))
    moving = int(round(_num(activity.get("movingDuration"), duration) or duration))
    avg_pace = round(1000 / avg_speed) if avg_speed > 0 and sport != "cycling" else None
    if sport == "swimming" and distance_m > 0 and duration > 0:
        avg_pace = round(duration / (distance_m / 1000))
    summary = {
        "id": int(activity["activityId"]),
        "title": activity.get("activityName") or "Actividad",
        "sport": sport,
        "start_time": activity.get("startTimeLocal") or activity.get("startTimeGMT") or "",
        "distance_m": round(distance_m, 1),
        "duration_s": duration,
        "moving_s": moving,
        "elevation_m": round(_num(activity.get("elevationGain"), 0) or 0),
        "avg_hr": _int(activity.get("averageHR")),
        "max_hr": _int(activity.get("maxHR")),
        "calories": _int(activity.get("calories")),
        "tss": _num(activity.get("trainingStressScore") or activity.get("activityTrainingLoad")),
        "avg_pace_s": avg_pace,
        "avg_speed_kmh": round(avg_speed * 3.6, 1) if avg_speed and sport == "cycling" else None,
        "avg_power": _int(activity.get("avgPower")),
        "norm_power": _int(activity.get("normPower")),
        "avg_cadence": _int(
            activity.get("averageRunningCadenceInStepsPerMinute")
            or activity.get("averageBikingCadenceInRevPerMinute")
            or activity.get("averageSwimCadenceInStrokesPerMinute")
        ),
        "vo2max": _num(activity.get("vO2MaxValue")),
        "aerobic_te": _num(activity.get("aerobicTrainingEffect")),
        "anaerobic_te": _num(activity.get("anaerobicTrainingEffect")),
        "fluids_ml": _int(
            activity.get("waterEstimatedInML")
            or activity.get("fluidsConsumed")
            or activity.get("waterConsumed")
        ),
        "cho_consumed_g": _num(
            activity.get("carbConsumed")
            or activity.get("consumedCarbs")
            or activity.get("carbohydratesConsumed")
        ),
    }
    if summary["start_time"]:
        summary["date"] = summary["start_time"][:10]
    else:
        summary["date"] = ""
    if summary["tss"] is not None:
        summary["tss_source"] = "garmin"
    else:
        summary["tss_source"] = None
    return summary


def normalize_laps(splits_raw) -> list[dict]:
    if isinstance(splits_raw, dict):
        laps_data = splits_raw.get("lapDTOs") or splits_raw.get("splits") or []
    elif isinstance(splits_raw, list):
        laps_data = splits_raw
    else:
        laps_data = []
    laps = []
    for index, lap in enumerate(laps_data):
        if not isinstance(lap, dict):
            continue
        speed = _num(lap.get("averageSpeed"), 0) or 0
        distance = _num(lap.get("distance"), 0) or 0
        duration = _num(lap.get("duration") or lap.get("elapsedDuration"), 0) or 0
        pace = round(1000 / speed) if speed > 0 else None
        laps.append(
            {
                "index": lap.get("lapIndex", index + 1),
                "distance": round(distance / 1000, 3),
                "duration": int(round(duration)),
                "avgHR": _int(lap.get("averageHR")),
                "avgPace": pace,
                "avgPower": _int(lap.get("avgPower") or lap.get("averagePower")),
            }
        )
    return laps


def normalize_hr_zones(hr_zones) -> list[dict]:
    if isinstance(hr_zones, dict):
        hr_zones = hr_zones.get("heartRateZones") or hr_zones.get("zones") or hr_zones.get("zoneTime") or []
    if not isinstance(hr_zones, list):
        return []
    result = []
    for zone in hr_zones:
        if not isinstance(zone, dict):
            continue
        number = zone.get("zoneNumber") or zone.get("zone")
        seconds = zone.get("secsInZone") or zone.get("seconds") or zone.get("secs") or 0
        result.append(
            {
                "zone": number,
                "name": zone.get("zoneName") or zone.get("name") or (f"Zona {number}" if number else "Zona"),
                "seconds": int(round(_num(seconds, 0) or 0)),
                "lowBPM": zone.get("zoneLowBoundary") or zone.get("lowBPM"),
                "highBPM": zone.get("zoneHighBoundary") or zone.get("highBPM"),
            }
        )
    return result


def samples_from_laps(laps: list[dict]) -> list[dict]:
    samples = []
    minute = 0.0
    for lap in laps:
        duration = lap.get("duration") or 0
        if duration <= 0:
            continue
        samples.append(
            {
                "minute": round(minute, 2),
                "hr": lap.get("avgHR"),
                "pace_s": lap.get("avgPace"),
                "power": lap.get("avgPower"),
            }
        )
        minute += duration / 60
    return samples


def _int(value):
    number = _num(value)
    if number is None:
        return None
    rounded = int(round(number))
    return rounded or None
