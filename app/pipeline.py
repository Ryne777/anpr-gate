from collections import deque
from dataclasses import dataclass

from app.interfaces import PlateRead
from app.normalization import normalize_plate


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
