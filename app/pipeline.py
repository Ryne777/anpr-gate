import logging
import threading
import time
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import cv2
import numpy as np

from app.config import Config
from app.interfaces import (
    Frame,
    FrameSource,
    GateDriver,
    GateResult,
    PlateRead,
    PlateRecognizer,
)
from app.models import Event
from app.normalization import normalize_plate
from app.photos import save_photo
from app.services.events import EventService
from app.services.permits import PermitService

logger = logging.getLogger(__name__)


@dataclass
class Candidate:
    plate_normalized: str
    plate_raw: str
    confidence: float


class Aggregator:
    def __init__(self, window_seconds: float, min_reads: int) -> None:
        self._window_seconds = window_seconds
        self._min_reads = min_reads
        self._buffer: deque[tuple[float, str, str, float]] = deque()
        self._last_emit: dict[str, float] = {}

    def add(self, reads: list[PlateRead], now: float) -> Candidate | None:
        cutoff = now - self._window_seconds
        self._buffer = deque(r for r in self._buffer if r[0] >= cutoff)
        for read in reads:
            self._buffer.append(
                (now, normalize_plate(read.text), read.text, read.confidence)
            )

        groups: dict[str, list[tuple[float, str, str, float]]] = {}
        for record in self._buffer:
            groups.setdefault(record[1], []).append(record)

        for plate, records in groups.items():
            if len(records) < self._min_reads:
                continue
            last_emit = self._last_emit.get(plate)
            if last_emit is not None and now - last_emit < self._window_seconds:
                continue
            best = max(records, key=lambda r: r[3])
            self._buffer = deque(r for r in self._buffer if r[1] != plate)
            self._last_emit[plate] = now
            return Candidate(plate, best[2], best[3])
        return None


class AccessPipeline:
    def __init__(
        self,
        source: FrameSource,
        recognizer: PlateRecognizer,
        gate: GateDriver,
        permits: PermitService,
        events: EventService,
        photos_dir: Path,
        config: Config,
    ) -> None:
        self._source = source
        self._recognizer = recognizer
        self._gate = gate
        self._permits = permits
        self._events = events
        self._photos_dir = photos_dir
        self._config = config
        self._aggregator = Aggregator(
            config.aggregation_window_seconds, config.aggregation_min_reads
        )
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_decision: dict[str, float] = {}
        self.last_frame: Frame | None = None
        self.last_reads: list[PlateRead] = []

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="access-pipeline", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=2.0)
        self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                frame = self._source.read()
                if frame is None:
                    time.sleep(0.05)
                    continue
                reads = self._recognizer.read(frame)
            except Exception:
                logger.exception("Ошибка чтения кадра или распознавания")
                self._stop.wait(0.2)
                continue
            self.last_frame = frame
            self.last_reads = list(reads)
            candidate = self._aggregator.add(reads, time.monotonic())
            if candidate is not None:
                try:
                    self._decide(candidate, frame)
                except Exception:
                    logger.exception(
                        "Ошибка обработки решения для номера %s",
                        candidate.plate_normalized,
                    )

    def _decide(self, candidate: Candidate, frame: Frame) -> None:
        now = time.monotonic()
        plate = candidate.plate_normalized
        last = self._last_decision.get(plate)
        if last is not None and now - last < self._config.cooldown_seconds:
            return
        self._last_decision[plate] = now

        try:
            photo_path = save_photo(frame, self._photos_dir)
        except Exception:
            logger.exception("Не удалось сохранить фото события")
            photo_path = None

        if candidate.confidence < self._config.confidence_threshold:
            self._events.create(
                decision="denied",
                reason="low_confidence",
                plate_raw=candidate.plate_raw,
                plate_normalized=plate,
                confidence=candidate.confidence,
                photo_path=photo_path,
            )
            return

        permit = self._permits.get_by_plate(plate)
        if permit is None:
            self._events.create(
                decision="denied",
                reason="not_found",
                plate_raw=candidate.plate_raw,
                plate_normalized=plate,
                confidence=candidate.confidence,
                photo_path=photo_path,
            )
            return

        if not self._permits.is_active(permit, date.today()):
            self._events.create(
                decision="denied",
                reason="expired",
                plate_raw=candidate.plate_raw,
                plate_normalized=plate,
                confidence=candidate.confidence,
                permit_id=permit.id,
                photo_path=photo_path,
            )
            return

        try:
            result = self._gate.open()
        except Exception as exc:
            result = GateResult(False, str(exc))

        self._events.create(
            decision="opened",
            plate_raw=candidate.plate_raw,
            plate_normalized=plate,
            confidence=candidate.confidence,
            permit_id=permit.id,
            photo_path=photo_path,
            gate_ok=result.ok,
            gate_detail=result.detail,
        )

    def manual_open(self) -> Event:
        try:
            result = self._gate.open()
        except Exception as exc:
            result = GateResult(False, str(exc))

        frame = self.last_frame
        photo_path: str | None = None
        if frame is not None:
            try:
                photo_path = save_photo(frame, self._photos_dir)
            except Exception:
                logger.exception("Не удалось сохранить фото ручного открытия")
        return self._events.create(
            decision="manual_open",
            plate_raw=None,
            plate_normalized=None,
            confidence=None,
            reason=None,
            permit_id=None,
            photo_path=photo_path,
            gate_ok=result.ok,
            gate_detail=result.detail,
        )


def build_mjpeg_stream(
    pipeline: AccessPipeline, max_frames: int | None = None
) -> Iterator[bytes]:
    yielded = 0
    while max_frames is None or yielded < max_frames:
        if yielded:
            time.sleep(0.1)

        frame = pipeline.last_frame
        if frame is not None:
            image = frame.image.copy()
            for read in list(pipeline.last_reads):
                if read.bbox is None:
                    continue
                x1, y1, x2, y2 = read.bbox
                cv2.rectangle(image, (x1, y1), (x2, y2), (0, 255, 0), 2)
                label = normalize_plate(read.text)
                text_y = max(y1 - 8, 12)
                cv2.putText(
                    image,
                    label,
                    (x1, text_y),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2,
                    cv2.LINE_AA,
                )
        else:
            image = np.full((360, 640, 3), 128, np.uint8)
            cv2.putText(
                image,
                "NO SIGNAL",
                (200, 190),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.2,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

        ok, buffer = cv2.imencode(
            ".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80]
        )
        if not ok:
            raise RuntimeError("Не удалось закодировать кадр в JPEG")
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + buffer.tobytes()
            + b"\r\n"
        )
        yielded += 1
