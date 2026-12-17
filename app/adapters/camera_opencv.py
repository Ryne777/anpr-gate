from typing import Any

import cv2

from app.interfaces import Frame


class OpenCVCamera:
    def __init__(self, index: int, width: int, height: int):
        self._cap = cv2.VideoCapture(index)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def read(self) -> Frame | None:
        ok, image = self._cap.read()
        if ok and image is not None:
            return Frame(image=image)
        return None

    def status(self) -> dict[str, Any]:
        return {"ok": bool(self._cap.isOpened()), "detail": ""}

    def close(self) -> None:
        self._cap.release()
