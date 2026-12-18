from __future__ import annotations

import json
from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query

from api.app.clock import today
from api.app.db import session
from api.app.errors import APIError
from api.app.schemas import GoalIn, SettingsIn
from api.app.services.nutrition import parse_date
from api.app.services.training import (
    analysis_view,
    dashboard,
    get_activity,
    goal_view,
    health_days,
    is_demo,
    list_activities,
    list_planned,
    load_settings,
    performance_view,
    save_goal,
    save_settings,
    settings_history,
)

router = APIRouter(prefix="/api/v1", tags=["web"])


@router.get("/activities")
def activities(
    sport: str | None = None,
    start: Annotated[str | None, Query(alias="from")] = None,
    end: Annotated[str | None, Query(alias="to")] = None,
    limit: int = 200,
):
    start_iso = parse_date(start, field="from").isoformat() if start else None
    end_iso = parse_date(end, field="to").isoformat() if end else None
    limit = min(max(limit, 1), 500)
    sport_map = {"bici": "cycling", "bike": "cycling", "correr": "running", "run": "running", "nadar": "swimming", "swim": "swimming", "fuerza": "strength"}
    internal = sport_map.get(sport or "", sport)
    with session() as conn:
        items = list_activities(conn, sport=internal, start=start_iso, end=end_iso, limit=limit)
    return {"activities": items}


@router.get("/activities/{activity_id}")
def activity_detail(activity_id: int):
    with session() as conn:
        item = get_activity(conn, activity_id)
    if item is None:
        raise APIError(404, "not_found", "No existe esa actividad")
    return item


@router.get("/health/daily")
def daily_health(
    start: Annotated[str | None, Query(alias="from")] = None,
    end: Annotated[str | None, Query(alias="to")] = None,
):
    end_day = parse_date(end, field="to") if end else today()
    start_day = parse_date(start, field="from") if start else end_day.fromordinal(end_day.toordinal() - 29)
    with session() as conn:
        days = health_days(conn, start_day.isoformat(), end_day.isoformat())
        settings = load_settings(conn)
    return {"days": days, "weight_goal_kg": settings.get("weight_kg")}


@router.get("/performance")
def performance(sport: str = "all", days: int = 180):
    days = min(max(days, 7), 800)
    with session() as conn:
        return performance_view(conn, sport, days)


@router.get("/training/planned")
def planned(
    day_text: Annotated[str | None, Query(alias="date")] = None,
    start: Annotated[str | None, Query(alias="from")] = None,
    end: Annotated[str | None, Query(alias="to")] = None,
):
    if day_text:
        start_iso = end_iso = parse_date(day_text, field="date").isoformat()
    else:
        start_day = parse_date(start, field="from") if start else today()
        end_day = parse_date(end, field="to") if end else start_day
        start_iso, end_iso = start_day.isoformat(), end_day.isoformat()
    with session() as conn:
        return {"workouts": list_planned(conn, start_iso, end_iso)}


@router.get("/goals/vihalf")
def goal():
    with session() as conn:
        return goal_view(conn)


@router.put("/goals/vihalf")
def update_goal(body: GoalIn):
    try:
        date.fromisoformat(body.race_date)
        for phase in body.phases:
            date.fromisoformat(phase.start)
            date.fromisoformat(phase.end)
    except ValueError as exc:
        raise APIError(
            422,
            "validation_error",
            "Los datos no cumplen las reglas de validación",
            [{"field": "race_date", "problem": "fecha no válida"}],
        ) from exc
    with session() as conn:
        return save_goal(conn, body.model_dump())


@router.get("/settings")
def read_settings():
    with session() as conn:
        current = load_settings(conn)
        current["history"] = settings_history(conn)
        return current


@router.put("/settings")
def update_settings(body: SettingsIn):
    data = body.model_dump(exclude_unset=True)
    if "hr_zones" in data and data["hr_zones"] is not None:
        data["hr_zones"] = [zone.model_dump() if hasattr(zone, "model_dump") else zone for zone in data["hr_zones"]]
    with session() as conn:
        saved = save_settings(conn, data)
        saved["history"] = settings_history(conn)
        return saved


@router.get("/dashboard")
def home(day_text: Annotated[str | None, Query(alias="date")] = None):
    day = parse_date(day_text, field="date") if day_text else today()
    with session() as conn:
        return dashboard(conn, day)


@router.get("/analysis")
def analysis():
    with session() as conn:
        return analysis_view(conn)


@router.get("/sync/status")
def sync_status():
    with session() as conn:
        row = conn.execute("SELECT value, updated_at FROM sync_state WHERE key = 'status'").fetchone()
        demo = is_demo(conn)
    payload = json.loads(row["value"]) if row and row["value"] else {"status": "idle", "message": "Aún no hay sincronización"}
    payload["updated_at"] = None if row is None else row["updated_at"]
    payload["demo"] = demo
    return payload


@router.post("/sync")
def start_sync(background: BackgroundTasks, scope: str = "all"):
    if scope not in {"all", "activities", "health"}:
        raise APIError(400, "bad_request", "scope debe ser all, activities o health")

    def _run() -> None:
        from fetch.sync import run

        run(scope=scope)

    background.add_task(_run)
    return {"status": "started", "scope": scope}
