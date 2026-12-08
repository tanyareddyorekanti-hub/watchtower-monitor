import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "api_key", "test-ingest-key")
    monkeypatch.setattr(settings, "dashboard_token", "")
    monkeypatch.setattr(settings, "environment", "demo")
    with TestClient(main.app) as test_client:
        yield test_client


def event(level="info", service="checkout-api", **extra):
    base = {
        "service": service, "environment": "test", "level": level,
        "message": f"A {level} message", "duration_ms": 120.5,
        "status_code": 500 if level == "error" else 200,
        "method": "GET", "path": "/api/test", "metadata": {"case": "unit"},
    }
    base.update(extra)
    return base


def ingest(client, payload):
    return client.post("/api/v1/events", json=payload, headers={"X-API-Key": "test-ingest-key"})


def test_health_check(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ingestion_requires_api_key(client):
    response = client.post("/api/v1/events", json=event())
    assert response.status_code == 401


def test_event_ingestion_and_dashboard_metrics(client):
    response = ingest(client, event())
    assert response.status_code == 202
    assert response.json()["accepted"] == 1
    metrics = client.get("/api/v1/overview?range=1h").json()
    assert metrics["total_events"] == 1
    assert metrics["active_services"] == 1
    assert metrics["avg_latency_ms"] == 120.5
    log_result = client.get("/api/v1/logs?q=A%20info%20message").json()
    assert len(log_result["items"]) == 1
    assert log_result["items"][0]["metadata"] == {"case": "unit"}


def test_batch_ingestion_and_limit(client):
    batch = [event(service="checkout-api"), event(service="identity-service", level="warning")]
    response = client.post("/api/v1/events/bulk", json=batch, headers={"X-API-Key": "test-ingest-key"})
    assert response.status_code == 202
    assert response.json()["accepted"] == 2
    too_many = client.post("/api/v1/events/bulk", json=[event()] * 101, headers={"X-API-Key": "test-ingest-key"})
    assert too_many.status_code == 422


def test_log_filters_and_search(client):
    ingest(client, event(level="info", service="checkout-api"))
    ingest(client, event(level="warning", service="identity-service"))
    ingest(client, event(level="error", service="checkout-api"))
    result = client.get("/api/v1/logs?level=warning&service=identity-service").json()
    assert result["total"] == 1
    assert result["items"][0]["level"] == "warning"
    result = client.get("/api/v1/logs?q=not-a-real-message").json()
    assert result["items"] == []


def test_services_are_discovered_from_events(client):
    ingest(client, event(service="catalog-service"))
    result = client.get("/api/v1/services").json()
    assert len(result["items"]) == 1
    assert result["items"][0]["service"] == "catalog-service"
    assert result["items"][0]["status"] == "healthy"


def test_alert_rule_create_toggle_and_delete(client):
    created = client.post("/api/v1/alerts", json={
        "name": "Latency SLO", "metric": "latency_p95", "threshold": 700,
        "window_minutes": 5, "severity": "critical", "enabled": True,
    })
    assert created.status_code == 201
    rule_id = created.json()["id"]
    patched = client.patch(f"/api/v1/alerts/{rule_id}", json={"enabled": False})
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False
    deleted = client.delete(f"/api/v1/alerts/{rule_id}")
    assert deleted.status_code == 204
    assert client.delete(f"/api/v1/alerts/{rule_id}").status_code == 404


def test_error_event_opens_incident(client):
    # The seeded error-rate rule is >5%; a single error is enough in this fresh test DB.
    response = ingest(client, event(level="error"))
    assert response.status_code == 202
    incidents = client.get("/api/v1/alerts").json()["incidents"]
    assert any(item["status"] == "firing" and item["metric"] == "error_rate" for item in incidents)


def test_dashboard_token_protects_reads(client, monkeypatch):
    monkeypatch.setattr(settings, "dashboard_token", "private-dashboard-key")
    assert client.get("/api/v1/overview").status_code == 401
    assert client.get("/api/v1/overview", headers={"X-Dashboard-Token": "wrong"}).status_code == 401
    assert client.get("/api/v1/overview", headers={"X-Dashboard-Token": "private-dashboard-key"}).status_code == 200


def test_demo_test_event_is_not_ingestion_key_exposed(client):
    response = client.post("/api/v1/demo/test-event")
    assert response.status_code == 202
    assert client.get("/api/v1/overview").json()["total_events"] == 1


def test_websocket_receives_live_event(client):
    with client.websocket_connect("/api/v1/stream") as websocket:
        first = json.loads(websocket.receive_text())
        assert first["type"] == "connected"
        response = ingest(client, event(level="warning"))
        assert response.status_code == 202
        message = json.loads(websocket.receive_text())
        assert message["type"] == "event"
        assert message["data"]["service"] == "checkout-api"


def test_invalid_range_is_rejected(client):
    assert client.get("/api/v1/overview?range=7d").status_code == 422


def test_invalid_event_level_is_rejected(client):
    response = ingest(client, event(level="fatal"))
    assert response.status_code == 422


def test_alert_incident_resolves_after_window_expires(client):
    from datetime import datetime, timedelta, timezone
    from app.alerts import evaluate_rules

    created = client.post("/api/v1/alerts", json={
        "name": "Temporary error burst", "metric": "error_count", "threshold": 0.5,
        "window_minutes": 1, "severity": "warning", "enabled": True,
    })
    assert created.status_code == 201
    rule_id = created.json()["id"]
    ingest(client, event(level="error"))
    data = client.get("/api/v1/alerts").json()
    assert any(item["rule_id"] == rule_id and item["status"] == "firing" for item in data["incidents"])

    evaluate_rules(datetime.now(timezone.utc) + timedelta(minutes=2))
    data = client.get("/api/v1/alerts").json()
    assert any(item["rule_id"] == rule_id and item["status"] == "resolved" for item in data["incidents"])


def test_disabling_rule_resolves_its_open_incident(client):
    created = client.post("/api/v1/alerts", json={
        "name": "Pause test", "metric": "error_count", "threshold": 0.5,
        "window_minutes": 5, "severity": "warning", "enabled": True,
    })
    rule_id = created.json()["id"]
    ingest(client, event(level="error"))
    firing = client.get("/api/v1/alerts").json()["incidents"]
    assert any(item["rule_id"] == rule_id and item["status"] == "firing" for item in firing)
    client.patch(f"/api/v1/alerts/{rule_id}", json={"enabled": False})
    after = client.get("/api/v1/alerts").json()["incidents"]
    assert any(item["rule_id"] == rule_id and item["status"] == "resolved" for item in after)


def test_production_startup_rejects_placeholder_secrets(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "wt_demo_ingest_key_change_me")
    monkeypatch.setattr(settings, "dashboard_token", "")
    with pytest.raises(RuntimeError, match="WATCHTOWER_API_KEY"):
        main.validate_production_secrets()


def test_production_startup_accepts_long_distinct_tokens(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "ingest-" + "a" * 40)
    monkeypatch.setattr(settings, "dashboard_token", "dashboard-" + "b" * 40)
    main.validate_production_secrets()


def test_production_tokens_must_be_distinct(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    shared = "x" * 48
    monkeypatch.setattr(settings, "api_key", shared)
    monkeypatch.setattr(settings, "dashboard_token", shared)
    with pytest.raises(RuntimeError, match="must be different"):
        main.validate_production_secrets()


def test_oversized_metadata_is_rejected(client):
    response = ingest(client, event(metadata={"payload": "x" * 17_000}))
    assert response.status_code == 422
