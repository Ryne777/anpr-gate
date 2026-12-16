from fastapi.testclient import TestClient
from app.config import Config
from app.factory import create_app


def test_health(tmp_path):
    config = Config(db_path=tmp_path / "app.db", photos_dir=tmp_path / "photos")
    with TestClient(create_app(config)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
