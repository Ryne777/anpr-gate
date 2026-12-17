from app.interfaces import Frame, PlateRead

DETECTOR_MODEL = "yolo-v9-t-384-license-plate-end2end"
OCR_MODEL = "cct-xs-v2-global-model"


class FastAlprRecognizer:
    def __init__(self, alpr=None):
        self._alpr = alpr

    def _engine(self):
        if self._alpr is None:
            from fast_alpr import ALPR

            self._alpr = ALPR(detector_model=DETECTOR_MODEL, ocr_model=OCR_MODEL)
        return self._alpr

    def read(self, frame: Frame) -> list[PlateRead]:
        reads: list[PlateRead] = []
        for result in self._engine().predict(frame.image):
            if result.ocr is None:
                continue
            reads.append(
                PlateRead(
                    text=result.ocr.text,
                    confidence=_confidence(result.ocr.confidence),
                    bbox=_bounding_box(result),
                )
            )
        return reads


def _bounding_box(result) -> tuple[int, int, int, int] | None:
    # fast-alpr 0.4.0 exposes `detection`; the brief's fake result shape uses `detector`.
    detection = getattr(result, "detection", None)
    if detection is None:
        detection = result.detector
    bbox = getattr(detection, "bounding_box", None)
    if bbox is None:
        return None
    if isinstance(bbox, (tuple, list)):
        x1, y1, x2, y2 = bbox
        return (int(x1), int(y1), int(x2), int(y2))
    return (int(bbox.x1), int(bbox.y1), int(bbox.x2), int(bbox.y2))


def _confidence(value: float | list[float]) -> float:
    # fast-alpr 0.4.0 returns per-character confidences for the default OCR model.
    if isinstance(value, list):
        return sum(value) / len(value) if value else 0.0
    return float(value)
