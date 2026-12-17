import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.config import Config
from app.factory import create_app


@pytest.fixture
def config(tmp_path):
    return Config(
        db_path=tmp_path / "app.db",
        photos_dir=tmp_path / "photos",
        operator_password_hash=hash_password("secret"),
    )


@pytest.fixture
def client_anon(config):
    app = create_app(config)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def client(config):
    app = create_app(config)
    with TestClient(app) as client:
        response = client.post("/api/login", json={"password": "secret"})
        assert response.status_code == 200
        yield client
