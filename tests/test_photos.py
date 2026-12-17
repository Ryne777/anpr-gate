import numpy as np

from app.interfaces import Frame
from app.photos import save_photo


def test_save_photo_writes_jpeg(tmp_path):
    path = save_photo(Frame(np.zeros((48, 64, 3), np.uint8)), tmp_path)
    file = tmp_path / path
    assert file.exists()
    assert file.suffix == ".jpg"
    assert file.read_bytes()[:2] == b"\xff\xd8"


def test_photo_route_serves_and_rejects(client):
    photos_dir = client.app.state.config.photos_dir
    path = save_photo(Frame(np.zeros((48, 64, 3), np.uint8)), photos_dir)
    r = client.get(f"/photos/{path}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert client.get("/photos/2020-01-01/missing.jpg").status_code == 404
    assert client.get("/photos/2020-01-01/..%2F..%2Fapp.db").status_code == 404


def test_photo_route_requires_auth(client_anon):
    photos_dir = client_anon.app.state.config.photos_dir
    path = save_photo(Frame(np.zeros((48, 64, 3), np.uint8)), photos_dir)
    assert client_anon.get(f"/photos/{path}").status_code == 401


def test_photo_route_rejects_invalid_day_or_filename(client):
    for url in (
        "/photos/2020-1-01/abc.jpg",
        "/photos/bad-day/abc.jpg",
        "/photos/2020-01-01/abc.png",
        "/photos/2020-01-01/UPPER.jpg",
        "/photos/2020-01-01/abc_def.jpg",
    ):
        assert client.get(url).status_code == 404
