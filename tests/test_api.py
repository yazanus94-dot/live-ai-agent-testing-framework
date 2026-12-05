import os

os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("OTEL_TRACES_EXPORTER", "none")
os.environ.setdefault("OTEL_METRICS_EXPORTER", "none")
os.environ.setdefault("OTEL_LOGS_EXPORTER", "none")
os.environ.setdefault("FASTAPI_TELEMETRY_ENABLED", "false")

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    from app import app

    return TestClient(app)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_scenarios(client):
    r = client.get("/scenarios")
    assert r.status_code == 200
    assert r.json()["count"] == 34


def test_run_test_mock_subset(client):
    r = client.post("/run-test", json={"use_mock": True, "scenario_names": ["basic_greeting"], "max_parallel": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "mock"
    assert body["selected_scenarios"] == 1
    assert body["summary"]["total_scenarios"] == 1


def test_run_test_unknown_scenario_returns_404(client):
    r = client.post("/run-test", json={"use_mock": True, "scenario_names": ["nope_scenario"]})
    assert r.status_code == 404


def test_run_test_invalid_payload_422(client):
    r = client.post("/run-test", json={"use_mock": "not-bool"})
    assert r.status_code == 422


def test_run_test_live_missing_credentials_400(client):
    old = os.environ.pop("OPENAI_API_KEY", None)
    try:
        r = client.post("/run-test", json={"use_mock": False, "scenario_names": ["basic_greeting"]})
    finally:
        if old is not None:
            os.environ["OPENAI_API_KEY"] = old
    assert r.status_code == 400
    assert "OPENAI_API_KEY" in r.json()["detail"]


def test_run_test_reports_actual_failure_outcome(client):
    r = client.post("/run-test", json={"use_mock": True, "scenario_names": ["simple_math"], "max_parallel": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["total_scenarios"] == 1
    assert body["summary"]["failed"] == 1 or body["summary"]["errors"] == 1
    assert body["results"][0]["status"] in ("fail", "error")
