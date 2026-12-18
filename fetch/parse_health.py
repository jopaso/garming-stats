"""Lectura defensiva de las respuestas de Garmin Connect.

Las formas cambian según el reloj y la versión de la API. Cada función acepta
el JSON habitual y devuelve None en los campos que no reconoce.
"""

from __future__ import annotations

from typing import Any


def _first(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if payload.get(key) not in (None, ""):
            return payload[key]
    return None


def as_kg(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    if number > 500:
        number = number / 1000
    return round(number, 2)


def parse_sleep(payload: Any) -> dict[str, int | None]:
    dto = {}
    if isinstance(payload, dict):
        dto = payload.get("dailySleepDTO") or payload
    if not isinstance(dto, dict):
        dto = {}
    score = None
    scores = dto.get("sleepScores")
    if isinstance(scores, dict):
        overall = scores.get("overall")
        if isinstance(overall, dict):
            score = overall.get("value")
        elif isinstance(overall, (int, float)):
            score = overall
    if score is None:
        score = dto.get("sleepScore")
    return {
        "sleep_s": _as_int(_first(dto, "sleepTimeSeconds", "sleepTimeInSeconds")),
        "deep_s": _as_int(_first(dto, "deepSleepSeconds")),
        "rem_s": _as_int(_first(dto, "remSleepSeconds")),
        "light_s": _as_int(_first(dto, "lightSleepSeconds")),
        "sleep_score": _as_int(score),
    }


def parse_hrv(payload: Any) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    if isinstance(payload, dict):
        summary = payload.get("hrvSummary") or payload
    if not isinstance(summary, dict):
        summary = {}
    baseline = summary.get("baseline") if isinstance(summary.get("baseline"), dict) else {}
    return {
        "hrv_ms": _as_int(_first(summary, "lastNightAvg", "weeklyAvg", "hrvValue")),
        "hrv_status": summary.get("status") or summary.get("hrvStatus"),
        "hrv_low": _as_int(_first(baseline, "balancedLow", "lowUpper", "markerLow")),
        "hrv_high": _as_int(_first(baseline, "balancedUpper", "markerHigh")),
    }


def parse_resting_hr(payload: Any) -> int | None:
    if not isinstance(payload, dict):
        return None
    direct = _first(payload, "restingHeartRate", "currentDayRestingHeartRate", "value")
    if direct is not None:
        return _as_int(direct)
    metrics = (
        payload.get("allMetrics", {}).get("metricsMap", {}).get("WELLNESS_RESTING_HEART_RATE")
        if isinstance(payload.get("allMetrics"), dict)
        else None
    )
    if isinstance(metrics, list) and metrics:
        last = metrics[-1]
        if isinstance(last, dict):
            return _as_int(last.get("value") or last.get("restingHeartRate"))
    return None


def parse_body_battery(payload: Any, day: str | None = None) -> dict[str, int | None]:
    item = _pick_day(payload, day)
    if not isinstance(item, dict):
        return {"body_battery_wake": None, "body_battery_now": None, "body_battery_high": None}
    values: list[int] = []
    series = item.get("bodyBatteryValuesArray") or item.get("bodyBatteryValues") or []
    if isinstance(series, list):
        for point in series:
            if isinstance(point, (list, tuple)) and len(point) >= 2:
                number = _as_int(point[1])
            elif isinstance(point, dict):
                number = _as_int(point.get("value") or point.get("level"))
            else:
                number = None
            if number is not None:
                values.append(number)
    current = _as_int(_first(item, "currentLevel", "endOfDayBodyBattery"))
    high = _as_int(item.get("highLevel")) or _as_int(item.get("charged"))
    if values:
        return {
            "body_battery_wake": values[0],
            "body_battery_now": current if current is not None else values[-1],
            "body_battery_high": max(values) if high is None else high,
        }
    return {
        "body_battery_wake": _as_int(item.get("charged")),
        "body_battery_now": current,
        "body_battery_high": high,
    }


def parse_stress(payload: Any) -> int | None:
    if not isinstance(payload, dict):
        return None
    return _as_int(_first(payload, "avgStressLevel", "averageStressLevel", "overallStressLevel"))


def parse_steps(payload: Any) -> int | None:
    if isinstance(payload, list) and payload:
        payload = payload[-1]
    if not isinstance(payload, dict):
        return None
    return _as_int(_first(payload, "totalSteps", "steps", "stepCount"))


def parse_weight_entry(payload: Any) -> float | None:
    if isinstance(payload, list) and payload:
        payload = payload[-1]
    if not isinstance(payload, dict):
        return as_kg(payload)
    if "dateWeightList" in payload and isinstance(payload["dateWeightList"], list) and payload["dateWeightList"]:
        last = payload["dateWeightList"][-1]
        if isinstance(last, dict):
            return as_kg(last.get("weight") or last.get("weightInGrams"))
    return as_kg(_first(payload, "weight", "weightInGrams", "value"))


def parse_vo2(payload: Any) -> dict[str, float | None]:
    found = {"vo2max_run": None, "vo2max_bike": None}
    _walk_vo2(payload, found)
    return found


def parse_training_status(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    direct = payload.get("trainingStatusTypeKey") or payload.get("trainingStatus")
    if isinstance(direct, str):
        return direct
    latest = payload.get("mostRecentTrainingStatus") or payload.get("latestTrainingStatus")
    if isinstance(latest, dict):
        phrase = latest.get("trainingStatusTypeKey") or latest.get("status")
        if isinstance(phrase, str):
            return phrase
        data = latest.get("latestTrainingStatusData")
        if isinstance(data, dict):
            for value in data.values():
                if isinstance(value, dict) and isinstance(value.get("trainingStatusTypeKey"), str):
                    return value["trainingStatusTypeKey"]
    return None


def _walk_vo2(node: Any, found: dict[str, float | None]) -> None:
    if isinstance(node, dict):
        sport = str(node.get("sport") or node.get("sportKey") or node.get("deviceSport") or "").upper()
        value = node.get("vo2MaxPreciseValue") or node.get("vo2MaxValue") or node.get("vo2Max")
        if value is not None:
            number = _as_float(value)
            if "BIKE" in sport or "CYCL" in sport:
                found["vo2max_bike"] = number
            elif "RUN" in sport or sport in {"", "GENERIC"}:
                if found["vo2max_run"] is None:
                    found["vo2max_run"] = number
        for child in node.values():
            _walk_vo2(child, found)
    elif isinstance(node, list):
        for child in node:
            _walk_vo2(child, found)


def _pick_day(payload: Any, day: str | None) -> Any:
    if isinstance(payload, list):
        if day:
            for item in payload:
                if isinstance(item, dict) and str(item.get("date") or item.get("calendarDate") or "").startswith(day):
                    return item
        return payload[-1] if payload else None
    if isinstance(payload, dict) and isinstance(payload.get("bodyBatteryValuesArray"), list):
        return payload
    if isinstance(payload, dict):
        for key in ("bodyBattery", "values"):
            if isinstance(payload.get(key), list):
                return _pick_day(payload[key], day)
    return payload


def _as_int(value: Any) -> int | None:
    number = _as_float(value)
    if number is None:
        return None
    return int(round(number))


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
