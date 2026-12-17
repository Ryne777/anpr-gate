import time

from fastapi.testclient import TestClient

from app.factory import create_app
from app.pipeline import build_mjpeg_stream


def test_pages_require_login(client_anon):
    r = client_anon.get("/", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert r.headers["location"] == "/login"
    assert client_anon.get("/login").status_code == 200

def test_pages_render_after_login(client):
    assert "Пульт" in client.get("/").text
    assert "Пропуска" in client.get("/permits").text

def test_stream_requires_auth(client_anon):
    assert client_anon.get("/stream").status_code == 401

def test_mjpeg_generator_yields_jpeg(client, fakes):
    fakes.camera.push()
    pipeline = client.app.state.pipeline
    deadline = time.monotonic() + 2
    while pipeline.last_frame is None and time.monotonic() < deadline:
        time.sleep(0.02)
    chunk = next(build_mjpeg_stream(pipeline, max_frames=1))
    assert b"\xff\xd8" in chunk

def test_mjpeg_placeholder_without_frames(config, fakes, make_app):
    with TestClient(make_app(config)) as client:
        chunk = next(build_mjpeg_stream(client.app.state.pipeline, max_frames=1))
        assert b"\xff\xd8" in chunk


def test_static_files_public(client_anon):
    assert client_anon.get("/static/app.js").status_code == 200
    assert client_anon.get("/static/style.css").status_code == 200


def test_stream_without_pipeline_returns_503(config):
    with TestClient(create_app(config)) as client:
        response = client.post("/api/login", json={"password": "secret"})
        assert response.status_code == 200
        assert client.get("/stream").status_code == 503
