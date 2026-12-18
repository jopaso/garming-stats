from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from api.app.config import get_settings
from api.app.db import init_db, session
from api.app.errors import APIError
from api.app.limiter import allow
from api.app.routers import nutrition, web
from api.app.seed import seed_if_empty
from api.app.services.training import apply_goal_from_env, is_demo

MUTATIONS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_BODY = 64 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    settings = get_settings()
    with session() as conn:
        if settings.demo_seed:
            seed_if_empty(conn)
        apply_goal_from_env(conn)
    yield


app = FastAPI(
    title="Endurance HQ",
    version=get_settings().app_version,
    summary="API personal de entrenamiento. La nutrición exige X-API-Key.",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or path == "/api/v1/health" or not path.startswith("/api/"):
        return await call_next(request)

    is_nutrition = path.startswith("/api/v1/nutrition")
    if is_nutrition and request.method in MUTATIONS:
        body = await request.body()
        if len(body) > MAX_BODY:
            return JSONResponse(
                status_code=413,
                content={"error": "payload_too_large", "message": "El cuerpo supera 64 KB"},
            )

    if is_nutrition:
        ip = request.client.host if request.client else "local"
        if not allow(ip):
            return JSONResponse(
                status_code=429,
                content={"error": "rate_limited", "message": "Demasiadas peticiones"},
            )

    key = request.headers.get("x-api-key")
    configured = get_settings().nutrition_api_key
    if key is not None:
        valid = bool(configured) and secrets.compare_digest(key, configured)
        if not valid:
            return JSONResponse(
                status_code=401,
                content={"error": "unauthorized", "message": "Falta la cabecera X-API-Key o no es válida"},
            )
        if not is_nutrition:
            return JSONResponse(
                status_code=403,
                content={
                    "error": "forbidden",
                    "message": "Esta clave solo puede gestionar planes de nutrición",
                },
            )
    elif is_nutrition and request.method in MUTATIONS:
        return JSONResponse(
            status_code=401,
            content={"error": "unauthorized", "message": "Falta la cabecera X-API-Key o no es válida"},
        )
    return await call_next(request)


@app.exception_handler(APIError)
async def handle_api_error(_request: Request, exc: APIError):
    return JSONResponse(status_code=exc.status, content=exc.body())


@app.exception_handler(RequestValidationError)
async def handle_validation(_request: Request, exc: RequestValidationError):
    errors = exc.errors()
    if any(str(err.get("type", "")).startswith("json") for err in errors):
        return JSONResponse(
            status_code=400,
            content={"error": "bad_request", "message": "JSON mal formado"},
        )
    details = []
    for err in errors:
        loc = [str(part) for part in err.get("loc", []) if part not in {"body", "query", "path"}]
        details.append({"field": ".".join(loc) or "body", "problem": str(err.get("msg", "no válido"))})
    return JSONResponse(
        status_code=422,
        content={
            "error": "validation_error",
            "message": "Los datos no cumplen las reglas de validación",
            "details": details,
        },
    )


@app.exception_handler(Exception)
async def handle_unexpected(_request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "Petición no válida"
        return JSONResponse(status_code=exc.status_code, content={"error": "http_error", "message": detail})
    logging.getLogger("endurance").exception("error interno")
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "message": "Error interno"},
    )


@app.get("/api/v1/health", tags=["sistema"])
def health():
    with session() as conn:
        demo = is_demo(conn)
    return {"status": "ok", "version": get_settings().app_version, "demo": demo}


app.include_router(nutrition.router)
app.include_router(web.router)

_dist = Path("dist")
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="spa")
