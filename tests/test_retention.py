from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.db import create_db_engine, create_sessionmaker, init_db
from app.services.events import EventService


def test_cleanup_removes_old_events_and_photos(client):
    events = client.app.state.events
    photos_dir = client.app.state.config.photos_dir
    old_photo = photos_dir / "2020-01-01" / "old.jpg"
    old_photo.parent.mkdir(parents=True, exist_ok=True)
    old_photo.write_bytes(b"jpg")
    events.create(decision="denied", reason="not_found",
                  photo_path="2020-01-01/old.jpg",
                  created_at=datetime.now() - timedelta(days=91))
    fresh = events.create(decision="denied", reason="not_found",
                          created_at=datetime.now() - timedelta(days=89))
    removed = events.cleanup(datetime.now(), retention_days=90)
    assert removed == 1
    assert old_photo.exists() is False
    ids = [e["id"] for e in client.get("/api/events").json()]
    assert ids == [fresh.id]


def test_cleanup_tolerates_missing_photo(client):
    events = client.app.state.events
    events.create(decision="denied", reason="not_found", photo_path="2020-01-01/gone.jpg",
                  created_at=datetime.now() - timedelta(days=91))
    assert events.cleanup(datetime.now(), retention_days=90) == 1


def test_cleanup_keeps_event_exactly_at_cutoff(client):
    events = client.app.state.events
    now = datetime(2026, 3, 10, 12, 0, 0)
    boundary = events.create(
        decision="denied",
        created_at=now - timedelta(days=90),
    )
    events.create(
        decision="denied",
        created_at=now - timedelta(days=90, seconds=1),
    )
    removed = events.cleanup(now, retention_days=90)
    assert removed == 1
    ids = [e["id"] for e in client.get("/api/events").json()]
    assert ids == [boundary.id]


def test_startup_cleanup_removes_expired_events_and_photo(config, make_app):
    engine = create_db_engine(config)
    init_db(engine)
    session_factory = create_sessionmaker(engine)
    events = EventService(session_factory, config.photos_dir)
    old_photo = config.photos_dir / "2020-01-01" / "old.jpg"
    old_photo.parent.mkdir(parents=True, exist_ok=True)
    old_photo.write_bytes(b"jpg")
    events.create(
        decision="denied",
        reason="not_found",
        photo_path="2020-01-01/old.jpg",
        created_at=datetime.now() - timedelta(days=91),
    )
    engine.dispose()

    with TestClient(make_app(config)) as client:
        response = client.post("/api/login", json={"password": "secret"})
        assert response.status_code == 200
        assert client.get("/api/events").json() == []
        assert not old_photo.exists()


def test_startup_cleanup_failure_does_not_abort_boot(
    config, make_app, monkeypatch
):
    def failing_cleanup(self, now, retention_days):
        raise RuntimeError("locked photo")

    monkeypatch.setattr(EventService, "cleanup", failing_cleanup)
    with TestClient(make_app(config)) as client:
        response = client.post(
            "/api/login", json={"password": "secret"}
        )
        assert response.status_code == 200
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/events").status_code == 200
