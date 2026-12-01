"""Тесты HTTP-интерфейса сервиса телеметрии; выполняются в конвейере до сборки образа."""
import pytest
from fastapi.testclient import TestClient

from telemetry.main import app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ALERT_THRESHOLD_C", "30")
    monkeypatch.setenv("STU_VARIANT", "26")
    monkeypatch.setenv("APP_VERSION", "test")
    monkeypatch.setenv("WARMUP_SECONDS", "0")
    with TestClient(app) as test_client:
        yield test_client


def test_liveness(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_info_reports_version_and_variant(client):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "smarthome-telemetry"
    assert body["version"] == "test"
    assert body["stu_variant"] == "26"
    assert response.headers["X-App-Version"] == "test"


@pytest.mark.parametrize(
    "temperature, severity",
    [(21.5, "ok"), (30.0, "ok"), (30.1, "warning"), (39.9, "warning"), (40.0, "critical")],
)
def test_severity_thresholds(client, temperature, severity):
    response = client.post("/readings/evaluate", json={"sensor_id": "temp-01", "temperature_c": temperature})
    assert response.status_code == 200
    assert response.json()["severity"] == severity


def test_critical_reading_has_recommendation(client):
    response = client.post("/readings/evaluate", json={"sensor_id": "temp-01", "temperature_c": 43.5})
    assert response.json()["recommendation"] == "отключить нагреватель и проверить помещение"
    assert response.json()["excess_c"] == 13.5
    assert client.get("/").json()["release"] == "excess-value"


def test_invalid_reading_is_rejected(client):
    response = client.post("/readings/evaluate", json={"sensor_id": "bad id", "temperature_c": 20})
    assert response.status_code == 422


def test_metrics_exposition(client):
    client.post("/readings/evaluate", json={"sensor_id": "temp-01", "temperature_c": 45})
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "smarthome_threshold_alerts_total 1" in response.text
