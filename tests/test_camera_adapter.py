import cv2
import numpy as np
from app.adapters.camera_opencv import OpenCVCamera

class FakeCapture:
    def __init__(self, opened=True, frame=None):
        self.opened = opened
        self.frame = frame
        self.released = False
    def isOpened(self):
        return self.opened
    def set(self, prop, value):
        return True
    def read(self):
        return (self.frame is not None, self.frame)
    def release(self):
        self.released = True

def test_status_when_not_opened(monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", lambda index: FakeCapture(opened=False))
    camera = OpenCVCamera(0, 1280, 720)
    assert camera.status()["ok"] is False
    assert camera.read() is None

def test_read_returns_frame(monkeypatch):
    frame = np.zeros((48, 64, 3), np.uint8)
    monkeypatch.setattr(cv2, "VideoCapture", lambda index: FakeCapture(frame=frame))
    camera = OpenCVCamera(0, 1280, 720)
    assert camera.status()["ok"] is True
    assert camera.read().image.shape == (48, 64, 3)
    camera.close()

def test_status_route_reflects_camera_problem(client, fakes):
    fakes.camera.status_value = {"ok": False, "detail": "камера не открылась"}
    data = client.get("/api/status").json()
    assert data["camera"]["ok"] is False
    assert data["camera"]["detail"] == "камера не открылась"

def test_close_releases_capture(monkeypatch):
    cap = FakeCapture()
    monkeypatch.setattr(cv2, "VideoCapture", lambda index: cap)
    camera = OpenCVCamera(0, 1280, 720)
    camera.close()
    assert cap.released is True
