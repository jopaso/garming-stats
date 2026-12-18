from datetime import date

import pytest

from api.tests.conftest import KEY, plan


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch):
    monkeypatch.setattr("api.app.services.nutrition.today", lambda: date(2026, 12, 14))


def test_health_is_public(client):
    response = client.get("/api/v1/health", headers={"X-API-Key": "no-vale"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]
    assert body["demo"] is False


def test_put_creates_then_replaces_idempotently(client):
    created = client.put("/api/v1/nutrition/plans/2026-12-14", json=plan(), headers=KEY)
    assert created.status_code == 201
    saved = created.json()
    assert saved["date"] == "2026-12-14"
    assert saved["totals"]["kcal"] == 3010
    assert saved["warnings"] == []
    assert "campo_desconocido" not in saved
    assert saved["updated_at"]

    again = client.put("/api/v1/nutrition/plans/2026-12-14", json=plan(), headers=KEY)
    assert again.status_code == 200
    assert again.json()["updated_at"] == saved["updated_at"]
    assert again.json()["totals"] == saved["totals"]


def test_post_upserts_by_body_date(client):
    response = client.post("/api/v1/nutrition/plans", json=plan(), headers=KEY)
    assert response.status_code == 201
    second = client.post("/api/v1/nutrition/plans", json=plan(), headers=KEY)
    assert second.status_code == 200


def test_get_without_key_and_missing_plan(client):
    missing = client.get("/api/v1/nutrition/plans/2026-12-14")
    assert missing.status_code == 404
    assert missing.json()["error"] == "not_found"

    client.put("/api/v1/nutrition/plans/2026-12-14", json=plan(), headers=KEY)
    found = client.get("/api/v1/nutrition/plans/2026-12-14")
    assert found.status_code == 200
    assert found.json()["source"] == "nutricionista-bot"


def test_get_range_is_ordered_and_capped(client):
    client.put("/api/v1/nutrition/plans/2026-12-13", json=plan(date="2026-12-13"), headers=KEY)
    client.put("/api/v1/nutrition/plans/2026-12-14", json=plan(), headers=KEY)
    listed = client.get("/api/v1/nutrition/plans", params={"from": "2026-12-13", "to": "2026-12-14"})
    assert listed.status_code == 200
    assert [item["date"] for item in listed.json()] == ["2026-12-13", "2026-12-14"]

    too_wide = client.get("/api/v1/nutrition/plans", params={"from": "2026-10-01", "to": "2026-12-14"})
    assert too_wide.status_code == 422
    assert too_wide.json()["error"] == "validation_error"

    missing = client.get("/api/v1/nutrition/plans")
    assert missing.status_code == 400


def test_delete_requires_key_and_is_idempotent_status(client):
    client.put("/api/v1/nutrition/plans/2026-12-14", json=plan(), headers=KEY)
    denied = client.delete("/api/v1/nutrition/plans/2026-12-14")
    assert denied.status_code == 401
    removed = client.delete("/api/v1/nutrition/plans/2026-12-14", headers=KEY)
    assert removed.status_code == 204
    assert removed.content == b""
    missing = client.delete("/api/v1/nutrition/plans/2026-12-14", headers=KEY)
    assert missing.status_code == 404


def test_auth_missing_invalid_and_scope(client):
    missing = client.put("/api/v1/nutrition/plans/2026-12-14", json=plan())
    assert missing.status_code == 401
    assert missing.json()["error"] == "unauthorized"

    invalid = client.put(
        "/api/v1/nutrition/plans/2026-12-14",
        json=plan(),
        headers={"X-API-Key": "otra"},
    )
    assert invalid.status_code == 401

    bad_read = client.get("/api/v1/nutrition/plans/2026-12-14", headers={"X-API-Key": "otra"})
    assert bad_read.status_code == 401

    forbidden = client.put(
        "/api/v1/settings",
        json={"ftp_w": 250},
        headers=KEY,
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"] == "forbidden"

    activities = client.get("/api/v1/activities", headers=KEY)
    assert activities.status_code == 403


def test_date_mismatch_and_malformed_json(client):
    mismatch = client.put(
        "/api/v1/nutrition/plans/2026-12-14",
        json=plan(date="2026-12-15"),
        headers=KEY,
    )
    assert mismatch.status_code == 400
    broken = client.put(
        "/api/v1/nutrition/plans/2026-12-14",
        content=b"{esto no es json",
        headers={**KEY, "Content-Type": "application/json"},
    )
    assert broken.status_code == 400
    assert broken.json()["error"] == "bad_request"


def test_validation_rules_and_warnings(client):
    heavy = client.put(
        "/api/v1/nutrition/plans/2026-12-14",
        json=plan(body_weight_kg=10),
        headers=KEY,
    )
    assert heavy.status_code == 422
    assert heavy.json()["details"]

    density = plan()
    density["totals"] = {**density["totals"], "cho_g_per_kg": 2.0}
    bad_density = client.put("/api/v1/nutrition/plans/2026-12-14", json=density, headers=KEY)
    assert bad_density.status_code == 422
    assert bad_density.json()["details"][0]["field"] == "totals.cho_g_per_kg"

    outside = client.put(
        "/api/v1/nutrition/plans/2026-11-01",
        json=plan(date="2026-11-01"),
        headers=KEY,
    )
    assert outside.status_code == 422

    empty = plan()
    empty["meals"] = []
    assert client.put("/api/v1/nutrition/plans/2026-12-14", json=empty, headers=KEY).status_code == 422

    bad_sport = plan()
    bad_sport["sessions"] = [{**bad_sport["sessions"][0], "sport": "football"}]
    assert client.put("/api/v1/nutrition/plans/2026-12-14", json=bad_sport, headers=KEY).status_code == 422

    warned = plan()
    warned["totals"] = {**warned["totals"], "kcal": 1000}
    response = client.put("/api/v1/nutrition/plans/2026-12-14", json=warned, headers=KEY)
    assert response.status_code == 201
    assert any("macros" in item for item in response.json()["warnings"])

    meals = plan()
    meals["meals"] = [{**meals["meals"][0], "cho_g": 10, "time": "08:00"}]
    meal_warn = client.put("/api/v1/nutrition/plans/2026-12-14", json=meals, headers=KEY)
    assert meal_warn.status_code == 200
    assert any("comidas" in item for item in meal_warn.json()["warnings"])


def test_payload_too_large_and_rate_limit(client):
    huge = b'{"date":"2026-12-14","pad":"' + b"a" * 70000 + b'"}'
    large = client.put(
        "/api/v1/nutrition/plans/2026-12-14",
        content=huge,
        headers={**KEY, "Content-Type": "application/json"},
    )
    assert large.status_code == 413

    last = None
    for _ in range(20):
        last = client.get("/api/v1/nutrition/plans/2026-12-14")
    assert last is not None
    assert last.status_code == 429
    assert last.json()["error"] == "rate_limited"


def test_openapi_lists_nutrition(client):
    spec = client.get("/api/openapi.json")
    assert spec.status_code == 200
    paths = spec.json()["paths"]
    assert "/api/v1/nutrition/plans/{date}" in paths
    assert "put" in paths["/api/v1/nutrition/plans/{date}"]
    assert "/api/v1/training/sessions" not in paths
    assert "/api/v1/health" in paths
