import time

from fastapi.testclient import TestClient

from tests.helpers import wait_for_events


def test_valid_permit_opens_gate(client, fakes):
    client.post("/api/permits", json={"plate": "А123ВС77"})
    fakes.recognizer.plate = "А123ВС77"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["decision"] == "opened"
    assert event["plate_raw"] == "А123ВС77"
    assert event["plate_normalized"] == "A123BC77"
    assert event["direction"] == "entry"
    assert event["gate_ok"] is True
    assert len(fakes.gate.calls) == 1

def test_unknown_plate_denied(client, fakes):
    fakes.recognizer.plate = "X999XX99"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["decision"] == "denied"
    assert event["reason"] == "not_found"
    assert fakes.gate.calls == []

def test_expired_permit_denied(client, fakes):
    pid = client.post("/api/permits", json={"plate": "A123BC77"}).json()["id"]
    client.patch(f"/api/permits/{pid}", json={"valid_until": "2020-01-01"})
    fakes.recognizer.plate = "A123BC77"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["decision"] == "denied"
    assert event["reason"] == "expired"

def test_low_confidence_denied(client, fakes):
    client.post("/api/permits", json={"plate": "A123BC77"})
    fakes.recognizer.plate = "A123BC77"
    fakes.recognizer.confidence = 0.3
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["reason"] == "low_confidence"
    assert fakes.gate.calls == []

def test_cooldown_suppresses_repeat(client, fakes):
    client.post("/api/permits", json={"plate": "A123BC77"})
    fakes.recognizer.plate = "A123BC77"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    wait_for_events(client)
    time.sleep(0.7)  # окно агрегации тестовой конфигурации — 0.5 с
    for _ in range(5):
        fakes.camera.push()
    time.sleep(0.3)
    assert len(client.get("/api/events").json()) == 1
    assert len(fakes.gate.calls) == 1

def test_reopens_after_cooldown(config, fakes, make_app):
    config.cooldown_seconds = 0.1
    with TestClient(make_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        client.post("/api/permits", json={"plate": "A123BC77"})
        fakes.recognizer.plate = "A123BC77"
        fakes.recognizer.confidence = 0.9
        for _ in range(5):
            fakes.camera.push()
        wait_for_events(client)
        time.sleep(0.7)
        for _ in range(5):
            fakes.camera.push()
        events = wait_for_events(client, count=2)
        assert [e["decision"] for e in events] == ["opened", "opened"]
        assert len(fakes.gate.calls) == 2

def test_gate_exception_recorded_and_system_survives(config, fakes, make_app):
    config.cooldown_seconds = 0.1
    with TestClient(make_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        client.post("/api/permits", json={"plate": "A123BC77"})
        fakes.recognizer.plate = "A123BC77"
        fakes.recognizer.confidence = 0.9
        fakes.gate.raise_exc = RuntimeError("relay offline")
        for _ in range(5):
            fakes.camera.push()
        event = wait_for_events(client)[0]
        assert event["decision"] == "opened"
        assert event["gate_ok"] is False
        assert "relay offline" in event["gate_detail"]
        assert client.get("/api/status").status_code == 200
        fakes.gate.raise_exc = None
        time.sleep(0.7)
        for _ in range(5):
            fakes.camera.push()
        events = wait_for_events(client, count=2)
        assert events[0]["gate_ok"] is True

def test_no_frames_no_events(client, fakes):
    time.sleep(0.2)
    assert client.get("/api/events").json() == []

def test_pipeline_recovers_after_recognizer_exception(
    config, fakes, make_app
):
    original_read = fakes.recognizer.read
    calls = {"count": 0}

    def flaky_read(frame):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("model download failed")
        return original_read(frame)

    fakes.recognizer.read = flaky_read
    with TestClient(make_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        client.post("/api/permits", json={"plate": "A123BC77"})
        fakes.recognizer.plate = "A123BC77"
        fakes.recognizer.confidence = 0.9
        for _ in range(6):
            fakes.camera.push()
        event = wait_for_events(client)[0]
        assert event["decision"] == "opened"
        assert len(fakes.gate.calls) == 1
        assert client.app.state.pipeline.running is True

def test_pipeline_recovers_after_camera_exception(config, fakes, make_app):
    original_read = fakes.camera.read
    calls = {"count": 0}

    def flaky_read():
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("camera read failed")
        return original_read()

    fakes.camera.read = flaky_read
    with TestClient(make_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        client.post("/api/permits", json={"plate": "A123BC77"})
        fakes.recognizer.plate = "A123BC77"
        fakes.recognizer.confidence = 0.9
        for _ in range(5):
            fakes.camera.push()
        event = wait_for_events(client)[0]
        assert event["decision"] == "opened"
        assert len(fakes.gate.calls) == 1
        assert client.app.state.pipeline.running is True

def test_pipeline_event_survives_photo_save_failure(
    config, fakes, make_app, monkeypatch
):
    def failing_save_photo(frame, photos_dir):
        raise RuntimeError("disk full")

    monkeypatch.setattr("app.pipeline.save_photo", failing_save_photo)
    with TestClient(make_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        client.post("/api/permits", json={"plate": "A123BC77"})
        fakes.recognizer.plate = "A123BC77"
        fakes.recognizer.confidence = 0.9
        for _ in range(5):
            fakes.camera.push()
        event = wait_for_events(client)[0]
        assert event["decision"] == "opened"
        assert event["photo_path"] is None
        assert len(fakes.gate.calls) == 1
