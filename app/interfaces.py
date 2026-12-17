from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np


@dataclass
class Frame:
    image: np.ndarray


@dataclass
class PlateRead:
    text: str
    confidence: float
    bbox: tuple[int, int, int, int] | None = None


@dataclass
class GateResult:
    ok: bool
    detail: str = ""


class FrameSource(Protocol):
    def read(self) -> Frame | None: ...

    def close(self) -> None: ...

    def status(self) -> dict[str, Any]: ...


class PlateRecognizer(Protocol):
    def read(self, frame: Frame) -> list[PlateRead]: ...


@runtime_checkable
class GateDriver(Protocol):
    def open(self) -> GateResult: ...

    def status(self) -> dict[str, Any]: ...
