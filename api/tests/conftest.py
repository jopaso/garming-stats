import os
import tempfile
from pathlib import Path

_root = Path(tempfile.mkdtemp(prefix="endurance-hq-test-"))
os.environ["DATABASE_PATH"] = str(_root / "test.db")
os.environ["DATA_DIR"] = str(_root)
os.environ["GARMIN_TOKEN_DIR"] = str(_root / "garmin")
os.environ["NUTRITION_API_KEY"] = "test-nutrition-key"
os.environ["DEMO_SEED"] = "0"
os.environ["RATE_LIMIT_PER_MINUTE"] = "12"
os.environ["TZ"] = "Europe/Madrid"
os.environ["GOAL_RACE_NAME"] = ""
os.environ["GOAL_RACE_DATE"] = ""

import pytest

from api.app.db import init_db
from api.app.limiter import reset_rate_limit
from api.app.main import app
from fastapi.testclient import TestClient

KEY = {"X-API-Key": "test-nutrition-key"}


@pytest.fixture(autouse=True)
def fresh_db():
    path = Path(os.environ["DATABASE_PATH"])
    for suffix in ("", "-wal", "-shm"):
        file = Path(str(path) + suffix)
        if file.exists():
            file.unlink()
    init_db()
    reset_rate_limit()
    yield


@pytest.fixture
def client(fresh_db):
    with TestClient(app) as test_client:
        yield test_client


def plan(**overrides):
    body = {
        "date": "2026-12-14",
        "body_weight_kg": 72.4,
        "totals": {"kcal": 3010, "cho_g": 450, "cho_g_per_kg": 6.2, "protein_g": 145, "fat_g": 70},
        "meals": [
            {"time": "08:00", "type": "meal", "name": "Desayuno", "cho_g": 200, "protein_g": 30, "fat_g": 15, "foods": "Avena"},
            {"time": "14:00", "type": "meal", "name": "Comida", "cho_g": 150, "protein_g": 70, "fat_g": 30, "foods": "Arroz"},
            {"time": "21:00", "type": "meal", "name": "Cena", "cho_g": 100, "protein_g": 45, "fat_g": 25, "foods": "Pasta"},
        ],
        "sessions": [
            {
                "title": "Rodaje",
                "sport": "run",
                "start": "09:30",
                "duration_min": 50,
                "cho_per_hour_g": 0,
                "water_ml": 400,
                "sodium_mg": 200,
            }
        ],
        "hydration": {"daily_target_l": 3.0, "sodium_mg": 1000, "notes": "demo"},
        "notes": "plan de prueba",
        "source": "nutricionista-bot",
        "schema_version": "1.0",
        "generated_at": "2026-12-13T21:00:00+01:00",
        "campo_desconocido": "se ignora",
    }
    body.update(overrides)
    return body
