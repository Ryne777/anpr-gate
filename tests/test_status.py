from fastapi.testclient import TestClient

from app.auth import hash_password
from app.config import Config
from app.factory import create_app


def test_status_reports_pipeline(client):
    data = client.get("/api/status").json()
    assert data["camera"]["ok"] is True
    assert data["pipeline"]["running"] is True
    assert data["gate"]["driver"] == "fake"


def test_status_requires_auth(client_anon):
    assert client_anon.get("/api/status").status_code == 401


def test_status_without_adapters_returns_defaults(tmp_path):
    config = Config(
        db_path=tmp_path / "app.db",
        photos_dir=tmp_path / "photos",
        operator_password_hash=hash_password("secret"),
    )
    with TestClient(create_app(config)) as client:
        response = client.post("/api/login", json={"password": "secret"})
        assert response.status_code == 200
        status = client.get("/api/status")
    assert status.status_code == 200
    assert status.json()["camera"] == {"ok": False, "detail": "не настроена"}
    assert status.json()["gate"] == {
        "driver": "none",
        "ok": False,
        "detail": "",
    }
    assert status.json()["pipeline"] == {"running": False, "recognizer": None}
