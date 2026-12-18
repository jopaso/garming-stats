"""Carga de entrenamiento.

La estimación por pulso (TRIMP) y las medias móviles de CTL (42 días) y ATL
(7 días) siguen la lógica de garming-stats (`src/utils/calculations.ts`).
Si hay potencia o ritmo umbral, se usa TSS de potencia o de ritmo, que es la
misma familia de cálculo que TrainingPeaks, con los umbrales guardados en
la base de datos. La app lo muestra como su propia carga.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

# Bandas de FC del proyecto anterior, en fracción de la FC máxima.
HR_ZONE_FRACTIONS = (
    (1, "Recuperación", 0.0, 0.60),
    (2, "Aeróbico", 0.60, 0.70),
    (3, "Tempo", 0.70, 0.80),
    (4, "Umbral", 0.80, 0.90),
    (5, "VO2max", 0.90, 1.00),
)

# Coggan, en fracción del FTP.
POWER_ZONE_FRACTIONS = (
    (1, "Recuperación", 0.00, 0.55),
    (2, "Resistencia", 0.56, 0.75),
    (3, "Tempo", 0.76, 0.90),
    (4, "Umbral", 0.91, 1.05),
    (5, "VO2max", 1.06, 1.20),
    (6, "Anaeróbico", 1.21, 1.50),
)

CTL_DAYS = 42
ATL_DAYS = 7


def _round1(value: float) -> float:
    return round(value * 10) / 10


def estimate_trimp_tss(duration_s: float, avg_hr: float, max_hr: float, lthr: float) -> float | None:
    """TSS a partir de TRIMP, normalizado para que 1 h en umbral valga ~100."""
    if duration_s <= 0 or avg_hr <= 60 or max_hr <= 60 or lthr <= 60:
        return None
    duration_hours = duration_s / 3600
    hr_reserve = (avg_hr - 60) / (max_hr - 60)
    hr_reserve = max(0.0, min(hr_reserve, 1.5))
    trimp = duration_hours * 60 * hr_reserve * 0.64 * math.exp(1.92 * hr_reserve)
    threshold_reserve = (lthr - 60) / (max_hr - 60)
    if threshold_reserve <= 0:
        return None
    threshold_trimp = 60 * threshold_reserve * 0.64 * math.exp(1.92 * threshold_reserve)
    if threshold_trimp <= 0:
        return None
    return float(round((trimp / threshold_trimp) * 100))


def estimate_power_tss(duration_s: float, power: float, ftp: float) -> float | None:
    if duration_s <= 0 or power <= 0 or ftp <= 0:
        return None
    intensity = power / ftp
    return _round1((duration_s * power * intensity) / (ftp * 3600) * 100)


def estimate_pace_tss(duration_s: float, pace_s: float, threshold_pace_s: float) -> float | None:
    """rTSS: el factor de intensidad es umbral / ritmo (más rápido, más carga)."""
    if duration_s <= 0 or pace_s <= 0 or threshold_pace_s <= 0:
        return None
    intensity = threshold_pace_s / pace_s
    return _round1((duration_s / 3600) * intensity * intensity * 100)


def estimate_tss(activity: dict[str, Any], settings: dict[str, Any]) -> tuple[float, str]:
    """Devuelve (tss, origen). Respeta el TSS que ya vino de Garmin o del demo."""
    source = activity.get("tss_source")
    if activity.get("tss") is not None and source in {"garmin", "demo", "manual"}:
        return float(activity["tss"]), str(source)

    duration = float(activity.get("moving_s") or activity.get("duration_s") or 0)
    sport = activity.get("sport")
    ftp = settings.get("ftp_w")
    if sport == "cycling" and ftp:
        power = activity.get("norm_power") or activity.get("avg_power")
        if power:
            tss = estimate_power_tss(duration, float(power), float(ftp))
            if tss is not None:
                return tss, "power"

    if sport == "running" and settings.get("run_threshold_pace_s") and activity.get("avg_pace_s"):
        tss = estimate_pace_tss(
            duration, float(activity["avg_pace_s"]), float(settings["run_threshold_pace_s"])
        )
        if tss is not None:
            return tss, "pace"

    if sport == "swimming" and settings.get("swim_threshold_pace_s"):
        distance_m = float(activity.get("distance_m") or 0)
        if distance_m > 0 and duration > 0:
            pace_100 = duration / (distance_m / 100)
            tss = estimate_pace_tss(duration, pace_100, float(settings["swim_threshold_pace_s"]))
            if tss is not None:
                return tss, "pace"

    if settings.get("hr_max") and settings.get("lthr") and activity.get("avg_hr"):
        tss = estimate_trimp_tss(
            duration, float(activity["avg_hr"]), float(settings["hr_max"]), float(settings["lthr"])
        )
        if tss is not None:
            return tss, "trimp"

    if duration <= 0:
        return 0.0, "none"
    return _round1(duration / 3600 * 50), "duration"


def fitness_series(daily_tss: dict[str, float], start: date, end: date) -> list[dict[str, Any]]:
    """CTL = EMA de 42 días, ATL = EMA de 7 días, TSB = CTL − ATL."""
    if end < start:
        return []
    ctl_k = 2 / (CTL_DAYS + 1)
    atl_k = 2 / (ATL_DAYS + 1)
    ctl = 0.0
    atl = 0.0
    points: list[dict[str, Any]] = []
    day = start
    while day <= end:
        tss = float(daily_tss.get(day.isoformat(), 0) or 0)
        ctl = ctl + ctl_k * (tss - ctl)
        atl = atl + atl_k * (tss - atl)
        points.append(
            {
                "date": day.isoformat(),
                "tss": _round1(tss),
                "ctl": _round1(ctl),
                "atl": _round1(atl),
                "tsb": _round1(ctl - atl),
            }
        )
        day += timedelta(days=1)
    return points


def form_label(tsb: float, garmin_status: str | None = None) -> str:
    if garmin_status:
        known = {
            "PRODUCTIVE": "Productiva",
            "MAINTAINING": "Manteniendo",
            "RECOVERY": "Recuperación",
            "UNPRODUCTIVE": "Improductiva",
            "DETRAINING": "Desentrenamiento",
            "PEAKING": "Pico",
            "OVERREACHING": "Sobreentrenamiento",
        }
        label = known.get(garmin_status.upper())
        if label:
            return label
    if tsb > 15:
        return "Fresco"
    if tsb >= -10:
        return "Productiva"
    if tsb >= -30:
        return "Cansado"
    return "Sobreentrenado"


def hr_zones_from_max(hr_max: int) -> list[dict[str, int | str]]:
    zones = []
    for zone, name, low_pct, high_pct in HR_ZONE_FRACTIONS:
        low = round(hr_max * low_pct)
        high = hr_max if zone == 5 else round(hr_max * high_pct)
        zones.append({"zone": zone, "name": name, "min_bpm": low, "max_bpm": high})
    return zones


def power_zones_from_ftp(ftp: int) -> list[dict[str, int | str | None]]:
    zones = []
    previous_high = -1
    for zone, name, _low_pct, high_pct in POWER_ZONE_FRACTIONS:
        high = int(math.floor(ftp * high_pct + 0.5))
        low = 0 if zone == 1 else previous_high + 1
        zones.append({"zone": zone, "name": name, "min_w": low, "max_w": high})
        previous_high = high
    return zones


def default_hr_zone(bpm: float, hr_max: float) -> int:
    if hr_max <= 0:
        return 1
    pct = bpm / hr_max
    zone = 1
    for number, _name, low_pct, _high in HR_ZONE_FRACTIONS:
        if pct >= low_pct:
            zone = number
    return zone
