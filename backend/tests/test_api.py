"""HTTP integration tests (FastAPI TestClient). Skipped if FastAPI/httpx aren't installed."""

from datetime import date

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def new_dog(client, **extra):
    payload = {"name": "Max", "birth_date": "2021-05-05", "feeding_schedules": [{"label": "בוקר", "time_of_day": "07:30"}]}
    payload.update(extra)
    res = client.post("/api/dogs", json=payload)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_health_and_config(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    cfg = client.get("/api/config").json()
    assert cfg["web_push_configured"] is False and cfg["walk_overdue_hours"] == 5


def test_dashboard_and_quick_actions(client):
    dog_id = new_dog(client, initial_weight_kg=20)
    assert client.post(f"/api/dogs/{dog_id}/walks", json={"duration_minutes": 30}).status_code == 201
    assert client.post(f"/api/dogs/{dog_id}/meals", json={}).status_code == 201
    assert client.post(f"/api/dogs/{dog_id}/weights", json={"weight_kg": 20.4}).status_code == 201
    assert client.post(f"/api/dogs/{dog_id}/health-records", json={
        "kind": "vaccine", "title": "כלבת", "record_date": str(date.today()), "next_due_date": "2099-01-01"}).status_code == 201
    assert client.post(f"/api/dogs/{dog_id}/appointments", json={
        "scheduled_at": "2099-01-01T10:00:00+02:00", "reason": "Checkup"}).status_code == 201

    [dog] = client.get("/api/dogs").json()
    assert dog["name"] == "Max" and dog["latest_weight"]["weight_kg"] == 20.4
    assert dog["walk"]["overdue"] is False and dog["meals"]["ate_today"] is True

    detail = client.get(f"/api/dogs/{dog_id}").json()
    assert len(detail["weights"]) == 2 and len(detail["appointments"]) == 1


def test_validation_and_not_found(client):
    assert client.post("/api/dogs", json={"name": "", "birth_date": "2020-01-01"}).status_code == 422
    assert client.post("/api/dogs/999/walks", json={}).status_code == 404
    dog_id = new_dog(client)
    assert client.post(f"/api/dogs/{dog_id}/weights", json={"weight_kg": -1}).status_code == 422
    assert client.post(f"/api/dogs/{dog_id}/walks", json={"walked_at": "2099-01-01T00:00:00Z"}).status_code == 422


def test_update_and_delete(client):
    dog_id = new_dog(client)
    assert client.patch(f"/api/dogs/{dog_id}", json={"name": "Maxi"}).status_code == 204
    assert client.get(f"/api/dogs/{dog_id}").json()["name"] == "Maxi"
    assert client.delete(f"/api/dogs/{dog_id}").status_code == 204
    assert client.get(f"/api/dogs/{dog_id}").status_code == 404


def test_push_subscription_and_check(client):
    sub = {"endpoint": "https://push.example/abc", "keys": {"p256dh": "k", "auth": "a"}}
    assert client.post("/api/push/subscribe", json=sub).status_code == 201
    assert client.get("/api/push/vapid-public-key").json() == {"public_key": None}
    new_dog(client)
    report = client.post("/api/notifications/check").json()
    assert "sent" in report and "suppressed" in report
    assert isinstance(client.get("/api/notifications").json(), list)
    assert client.post("/api/push/unsubscribe", json={"endpoint": sub["endpoint"]}).status_code == 204


def test_frontend_is_served(client):
    res = client.get("/")
    assert res.status_code == 200 and "PawTrack" in res.text
    assert client.get("/manifest.json").json()["short_name"] == "PawTrack"
