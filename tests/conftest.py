from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.config import Config
from app.factory import create_app
from tests.fakes import FakeCamera, FakeGateDriver, FakeRecognizer


@pytest.fixture
def config(tmp_path):
    return Config(
        db_path=tmp_path / "app.db",
        photos_dir=tmp_path / "photos",
        operator_password_hash=hash_password("secret"),
        aggregation_window_seconds=0.5,
    )


@pytest.fixture
def fakes():
    return SimpleNamespace(
        camera=FakeCamera(),
        recognizer=FakeRecognizer(),
        gate=FakeGateDriver(),
    )


@pytest.fixture
def make_app(fakes):
    def _make_app(config):
        return create_app(
            config,
            source=fakes.camera,
            recognizer=fakes.recognizer,
            gate=fakes.gate,
        )

    return _make_app


@pytest.fixture
def client_anon(make_app, config):
    app = make_app(config)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def client(make_app, config):
    app = make_app(config)
    with TestClient(app) as client:
        response = client.post("/api/login", json={"password": "secret"})
        assert response.status_code == 200
        yield client
