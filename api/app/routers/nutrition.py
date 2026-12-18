from __future__ import annotations

import json

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from api.app.db import session
from api.app.errors import APIError
from api.app.services.nutrition import (
    delete_plan,
    get_plan,
    list_plans,
    parse_date,
    parse_plan,
    upsert_plan,
)

router = APIRouter(prefix="/api/v1/nutrition/plans", tags=["nutrición"])


async def _body(request: Request) -> object:
    raw = await request.body()
    if not raw:
        raise APIError(400, "bad_request", "JSON mal formado")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise APIError(400, "bad_request", "JSON mal formado") from exc


def _resolve_date(path_date: str | None, body_date: str | None, *, require_body: bool):
    if require_body and not body_date:
        raise APIError(
            422,
            "validation_error",
            "El plan no cumple las reglas de validación",
            [{"field": "date", "problem": "obligatorio"}],
        )
    if path_date and body_date and path_date != body_date:
        raise APIError(400, "bad_request", "La fecha de la ruta no coincide con date")
    return parse_date(path_date or body_date or "")


@router.put("/{date}", status_code=200)
async def put_plan(date: str, request: Request, response: Response):
    """Crea o reemplaza el plan de un día. Idempotente. Requiere X-API-Key."""
    payload = await _body(request)
    plan = parse_plan(payload)
    day = _resolve_date(date, plan.date, require_body=False)
    with session() as conn:
        stored, created = upsert_plan(conn, plan, day)
    response.status_code = 201 if created else 200
    return stored


@router.post("", status_code=200)
async def post_plan(request: Request, response: Response):
    """Upsert por la fecha que viene dentro del JSON. Requiere X-API-Key."""
    payload = await _body(request)
    plan = parse_plan(payload)
    day = _resolve_date(None, plan.date, require_body=True)
    with session() as conn:
        stored, created = upsert_plan(conn, plan, day)
    response.status_code = 201 if created else 200
    return stored


@router.get("/{date}")
def read_plan(date: str):
    """Plan de un día. La web puede leerlo sin clave dentro de la red."""
    day = parse_date(date)
    with session() as conn:
        stored = get_plan(conn, day)
    if stored is None:
        raise APIError(404, "not_found", "No hay plan de nutrición para esa fecha")
    return stored


@router.get("")
def read_range(
    start: Annotated[str | None, Query(alias="from")] = None,
    end: Annotated[str | None, Query(alias="to")] = None,
):
    """Planes entre dos fechas, inclusive. Máximo 62 días."""
    if not start or not end:
        raise APIError(400, "bad_request", "Indica from y to con fechas AAAA-MM-DD")
    start_day = parse_date(start, field="from")
    end_day = parse_date(end, field="to")
    with session() as conn:
        return list_plans(conn, start_day, end_day)


@router.delete("/{date}", status_code=204)
def remove_plan(date: str):
    """Borra el plan de un día. Requiere X-API-Key."""
    day = parse_date(date)
    with session() as conn:
        deleted = delete_plan(conn, day)
    if not deleted:
        raise APIError(404, "not_found", "No hay plan de nutrición para esa fecha")
    return Response(status_code=204)
