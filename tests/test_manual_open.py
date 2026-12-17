import time

from fastapi.testclient import TestClient

from app.factory import create_app
from tests.helpers import wait_for_events


def test_manual_open_records_event(client, fakes):
    r = client.post("/api/gate/open")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert len(fakes.gate.calls) == 1
    events = client.get("/api/events").json()
    assert events[0]["decision"] == "manual_open"
    assert events[0]["plate_normalized"] is None
    assert events[0]["gate_ok"] is True

def test_manual_open_without_pipeline(config):
    with TestClient(create_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        assert client.post("/api/gate/open").status_code == 503

def test_manual_open_driver_error(client, fakes):
    fakes.gate.raise_exc = RuntimeError("relay offline")
    r = client.post("/api/gate/open")
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "relay offline" in r.json()["detail"]

def test_manual_open_requires_auth(client_anon):
    assert client_anon.post("/api/gate/open").status_code == 401


def test_manual_open_bypasses_active_cooldown_and_saves_photo(
    client, fakes
):
    client.post("/api/permits", json={"plate": "A123BC77"})
    fakes.recognizer.plate = "A123BC77"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["decision"] == "opened"
    assert event["photo_path"] is not None

    r = client.post("/api/gate/open")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert len(fakes.gate.calls) == 2
    manual = client.get("/api/events").json()[0]
    assert manual["decision"] == "manual_open"
    assert manual["photo_path"] is not None
    assert manual["permit_id"] is None
    assert manual["plate_raw"] is None
    assert manual["confidence"] is None
    assert manual["reason"] is None


def test_manual_open_survives_photo_save_failure(
    client, fakes, monkeypatch
):
    fakes.camera.push()
    deadline = time.monotonic() + 5.0
    while client.app.state.pipeline.last_frame is None:
        if time.monotonic() >= deadline:
            raise AssertionError("Конвейер не получил кадр")
        time.sleep(0.05)

    def failing_save_photo(frame, photos_dir):
        raise RuntimeError("disk full")

    monkeypatch.setattr("app.pipeline.save_photo", failing_save_photo)
    r = client.post("/api/gate/open")
    assert r.status_code == 200
    assert r.json()["event_id"] > 0
    assert len(fakes.gate.calls) == 1
    event = client.get("/api/events").json()[0]
    assert event["decision"] == "manual_open"
    assert event["photo_path"] is None
    assert event["gate_ok"] is True
