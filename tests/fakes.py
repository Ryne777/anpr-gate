import queue
import time
import numpy as np
from app.interfaces import Frame, GateResult, PlateRead

class FakeCamera:
    def __init__(self):
        self._queue: queue.Queue[Frame] = queue.Queue()
        self.status_value = {"ok": True, "detail": ""}
    def push(self):
        self._queue.put(Frame(image=np.zeros((48, 64, 3), np.uint8)))
    def read(self):
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None
    def close(self):
        pass
    def status(self):
        return self.status_value

class FakeRecognizer:
    def __init__(self):
        self.plate: str | None = None
        self.confidence: float = 0.0
    def read(self, frame):
        if self.plate is None:
            return []
        return [PlateRead(text=self.plate, confidence=self.confidence, bbox=(1, 1, 20, 20))]

class FakeGateDriver:
    def __init__(self):
        self.calls: list[float] = []
        self.result = GateResult(ok=True, detail="mock opened")
        self.raise_exc: Exception | None = None
    def open(self):
        self.calls.append(time.monotonic())
        if self.raise_exc is not None:
            raise self.raise_exc
        return self.result
    def status(self):
        return {"driver": "fake", "ok": True, "detail": ""}
