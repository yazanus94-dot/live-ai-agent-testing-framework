from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_scenarios():
    r = client.get("/scenarios")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 34


def test_run_test_mock_subset():
    r = client.post("/run-test", json={"use_mock": True, "scenario_names": ["basic_greeting"], "max_parallel": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "mock"
    assert body["selected_scenarios"] == 1
    assert body["summary"]["total_scenarios"] == 1
