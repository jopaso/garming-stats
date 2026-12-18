from datetime import date, timedelta

from api.app.calculations import estimate_trimp_tss, fitness_series
from api.app.db import session
from api.app.seed import seed_if_empty
from api.tests.conftest import KEY
from fetch.parse_health import parse_hrv, parse_resting_hr, parse_sleep, parse_vo2


def test_trimp_and_ema_match_the_previous_formula():
    tss = estimate_trimp_tss(3600, 160, 188, 168)
    assert tss is not None and tss > 50

    start = date(2026, 12, 1)
    series = fitness_series({start.isoformat(): 100}, start, start)
    assert series[0]["ctl"] == round((2 / 43) * 100, 1)
    assert series[0]["atl"] == 25.0
    assert series[0]["tsb"] == round(series[0]["ctl"] - 25, 1)

    day2 = start + timedelta(days=1)
    longer = fitness_series({}, start, day2)
    assert longer[0]["tss"] == 0
    assert longer[1]["ctl"] < longer[0]["ctl"] or longer[0]["ctl"] == 0


def test_health_parsers_accept_garmin_shapes():
    sleep = parse_sleep(
        {"dailySleepDTO": {"sleepTimeSeconds": 30000, "deepSleepSeconds": 6000, "sleepScores": {"overall": {"value": 80}}}}
    )
    assert sleep["sleep_s"] == 30000
    assert sleep["sleep_score"] == 80
    hrv = parse_hrv({"hrvSummary": {"lastNightAvg": 61, "status": "BALANCED", "baseline": {"balancedLow": 48, "balancedUpper": 70}}})
    assert hrv["hrv_ms"] == 61
    assert parse_resting_hr({"allMetrics": {"metricsMap": {"WELLNESS_RESTING_HEART_RATE": [{"value": 49}]}}}) == 49
    vo2 = parse_vo2([{"sport": "RUNNING", "vo2MaxPreciseValue": 51}, {"sport": "CYCLING", "vo2MaxValue": 48}])
    assert vo2 == {"vo2max_run": 51, "vo2max_bike": 48}


def test_settings_live_in_the_database(client):
    empty = client.get("/api/v1/settings")
    assert empty.status_code == 200
    assert empty.json()["ftp_w"] is None

    saved = client.put(
        "/api/v1/settings",
        json={"ftp_w": 250, "hr_max": 188, "lthr": 168, "weight_kg": 72.4, "run_threshold_pace_s": 280},
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["ftp_w"] == 250
    assert body["hr_zones"][4]["max_bpm"] == 188
    assert len(body["history"]) == 1

    rejected = client.put("/api/v1/settings", json={"hr_max": 150, "lthr": 160})
    assert rejected.status_code == 422

    performance = client.get("/api/v1/performance")
    assert performance.status_code == 200
    assert performance.json()["ftp_w"] == 250
    assert performance.json()["power_zones"]


def test_empty_database_has_no_personal_data(client):
    activities = client.get("/api/v1/activities")
    assert activities.status_code == 200
    assert activities.json()["activities"] == []
    goal = client.get("/api/v1/goals/vihalf")
    assert goal.json()["configured"] is False
    dashboard = client.get("/api/v1/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["demo"] is False
    assert dashboard.json()["nutrition"] is None


def test_demo_seed_is_explicit_and_synthetic(client):
    with session() as conn:
        assert seed_if_empty(conn) is True
        assert seed_if_empty(conn) is False
    home = client.get("/api/v1/dashboard")
    assert home.status_code == 200
    payload = home.json()
    assert payload["demo"] is True
    assert payload["nutrition"]["source"] == "demo"
    assert payload["nutrition"]["notes"].lower().find("ficticio") >= 0 or "sintético" in payload["nutrition"]["notes"].lower() or "sint" in payload["nutrition"]["notes"].lower()
    assert payload["fitness"]["ctl"] is not None
    activities = client.get("/api/v1/activities")
    assert len(activities.json()["activities"]) > 5
    first = activities.json()["activities"][0]
    detail = client.get(f"/api/v1/activities/{first['id']}")
    assert detail.status_code == 200
    assert detail.json()["source"] == "demo"
    goal = client.get("/api/v1/goals/vihalf")
    assert goal.json()["configured"] is True
    assert goal.json()["race_name"] == "Vihalf"
