from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta

from pydantic import ValidationError

from api.app.clock import now, today
from api.app.errors import APIError
from api.app.schemas import NutritionPlanIn

DATE_WINDOW_DAYS = 14
MAX_RANGE_DAYS = 62


def parse_date(value: str, *, field: str = "date") -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise APIError(
            400,
            "bad_request",
            "La fecha debe tener el formato AAAA-MM-DD y ser un día válido",
            [{"field": field, "problem": "fecha no válida"}],
        ) from exc


def _validation_error(exc: ValidationError) -> APIError:
    details = []
    for err in exc.errors():
        loc = [str(part) for part in err["loc"] if part != "body"]
        field = ".".join(loc) or "body"
        problem = err["msg"].removeprefix("Value error, ")
        details.append({"field": field, "problem": problem})
    return APIError(
        422,
        "validation_error",
        "El plan no cumple las reglas de validación",
        details,
    )


def parse_plan(payload: object) -> NutritionPlanIn:
    if not isinstance(payload, dict):
        raise APIError(400, "bad_request", "El cuerpo debe ser un objeto JSON")
    try:
        return NutritionPlanIn.model_validate(payload)
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def _check_generated_at(value: str | None) -> None:
    if not value:
        return
    text = value.replace("Z", "+00:00")
    try:
        datetime.fromisoformat(text)
    except ValueError as exc:
        raise APIError(
            422,
            "validation_error",
            "El plan no cumple las reglas de validación",
            [{"field": "generated_at", "problem": "fecha y hora no válidas"}],
        ) from exc


def _warnings(plan: NutritionPlanIn) -> list[str]:
    warnings: list[str] = []
    totals = plan.totals
    macro_kcal = 4 * totals.cho_g + 4 * totals.protein_g + 9 * totals.fat_g
    if totals.kcal == 0 and macro_kcal > 0:
        warnings.append(
            "La energía de los macros (4·CHO + 4·proteína + 9·grasa) difiere de kcal en más de un 15 %"
        )
    elif totals.kcal > 0 and abs(macro_kcal - totals.kcal) / totals.kcal > 0.15:
        warnings.append(
            "La energía de los macros (4·CHO + 4·proteína + 9·grasa) difiere de kcal en más de un 15 %"
        )
    meal_cho = sum(meal.cho_g for meal in plan.meals)
    if totals.cho_g == 0 and meal_cho > 0:
        warnings.append("La suma de carbohidratos de las comidas difiere del total en más de un 10 %")
    elif totals.cho_g > 0 and abs(meal_cho - totals.cho_g) / totals.cho_g > 0.10:
        warnings.append("La suma de carbohidratos de las comidas difiere del total en más de un 10 %")
    return warnings


def _check_cho_density(plan: NutritionPlanIn) -> None:
    expected = plan.totals.cho_g / plan.body_weight_kg
    if abs(expected - plan.totals.cho_g_per_kg) > 0.2:
        raise APIError(
            422,
            "validation_error",
            "El plan no cumple las reglas de validación",
            [
                {
                    "field": "totals.cho_g_per_kg",
                    "problem": (
                        "debe cuadrar con cho_g / body_weight_kg "
                        f"({expected:.2f}), con un margen de 0,2"
                    ),
                }
            ],
        )


def _check_window(day: date) -> None:
    current = today()
    if day < current - timedelta(days=DATE_WINDOW_DAYS) or day > current + timedelta(days=DATE_WINDOW_DAYS):
        raise APIError(
            422,
            "validation_error",
            "El plan no cumple las reglas de validación",
            [
                {
                    "field": "date",
                    "problem": "solo se aceptan planes de hasta 14 días hacia atrás y 14 hacia delante",
                }
            ],
        )


def canonical_plan(plan: NutritionPlanIn, day: str) -> dict:
    data = plan.model_dump(mode="json", exclude_none=True)
    data["date"] = day
    return data


def upsert_plan(conn: sqlite3.Connection, plan: NutritionPlanIn, day: date) -> tuple[dict, bool]:
    _check_generated_at(plan.generated_at)
    _check_window(day)
    _check_cho_density(plan)
    warnings = _warnings(plan)
    payload = canonical_plan(plan, day.isoformat())
    payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    existing = conn.execute(
        "SELECT payload_json, updated_at, warnings_json FROM nutrition_day WHERE date = ?",
        (day.isoformat(),),
    ).fetchone()
    created = existing is None
    if existing is not None and existing["payload_json"] == payload_json:
        stored = json.loads(existing["payload_json"])
        stored["updated_at"] = existing["updated_at"]
        stored["warnings"] = json.loads(existing["warnings_json"] or "[]")
        return stored, False

    updated_at = now().isoformat(timespec="seconds")
    hydration = plan.hydration
    conn.execute("DELETE FROM nutrition_day WHERE date = ?", (day.isoformat(),))
    conn.execute(
        """
        INSERT INTO nutrition_day (
          date, body_weight_kg, kcal, cho_g, cho_g_per_kg, protein_g, fat_g,
          hydration_l, sodium_mg, hydration_notes, notes, source, schema_version,
          generated_at, updated_at, warnings_json, payload_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            day.isoformat(),
            plan.body_weight_kg,
            plan.totals.kcal,
            plan.totals.cho_g,
            plan.totals.cho_g_per_kg,
            plan.totals.protein_g,
            plan.totals.fat_g,
            None if hydration is None else hydration.daily_target_l,
            None if hydration is None else hydration.sodium_mg,
            None if hydration is None else hydration.notes,
            plan.notes,
            plan.source,
            plan.schema_version,
            plan.generated_at,
            updated_at,
            json.dumps(warnings, ensure_ascii=False),
            payload_json,
        ),
    )
    for meal in plan.meals:
        conn.execute(
            """
            INSERT INTO nutrition_item (date, time, type, name, cho_g, protein_g, fat_g, foods, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day.isoformat(),
                meal.time,
                meal.type,
                meal.name,
                meal.cho_g,
                meal.protein_g,
                meal.fat_g,
                meal.foods,
                meal.notes,
            ),
        )
    for session in plan.sessions:
        conn.execute(
            """
            INSERT INTO fueling_session (
              date, title, sport, start, duration_min, cho_per_hour_g,
              gels_json, bottles_json, water_ml, sodium_mg, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day.isoformat(),
                session.title,
                session.sport,
                session.start,
                session.duration_min,
                session.cho_per_hour_g,
                json.dumps(session.gels.model_dump() if session.gels else None),
                json.dumps([bottle.model_dump() for bottle in session.bottles]),
                session.water_ml,
                session.sodium_mg,
                session.notes,
            ),
        )
    payload["updated_at"] = updated_at
    payload["warnings"] = warnings
    return payload, created


def get_plan(conn: sqlite3.Connection, day: date) -> dict | None:
    row = conn.execute(
        "SELECT payload_json, updated_at, warnings_json FROM nutrition_day WHERE date = ?",
        (day.isoformat(),),
    ).fetchone()
    if row is None:
        return None
    payload = json.loads(row["payload_json"])
    payload["updated_at"] = row["updated_at"]
    payload["warnings"] = json.loads(row["warnings_json"] or "[]")
    return payload


def list_plans(conn: sqlite3.Connection, start: date, end: date) -> list[dict]:
    if end < start:
        raise APIError(400, "bad_request", "from no puede ser posterior a to")
    span = (end - start).days + 1
    if span > MAX_RANGE_DAYS:
        raise APIError(
            422,
            "validation_error",
            "El rango supera el máximo de 62 días",
            [{"field": "from", "problem": "el rango máximo es de 62 días"}],
        )
    rows = conn.execute(
        """
        SELECT payload_json, updated_at, warnings_json
        FROM nutrition_day
        WHERE date >= ? AND date <= ?
        ORDER BY date
        """,
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    plans = []
    for row in rows:
        payload = json.loads(row["payload_json"])
        payload["updated_at"] = row["updated_at"]
        payload["warnings"] = json.loads(row["warnings_json"] or "[]")
        plans.append(payload)
    return plans


def delete_plan(conn: sqlite3.Connection, day: date) -> bool:
    cur = conn.execute("DELETE FROM nutrition_day WHERE date = ?", (day.isoformat(),))
    return cur.rowcount > 0
