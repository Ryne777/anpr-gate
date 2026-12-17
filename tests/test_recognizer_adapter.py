import numpy as np
from types import SimpleNamespace
from app.adapters.recognizer_fast_alpr import FastAlprRecognizer
from app.interfaces import Frame, PlateRead

class FakeEngine:
    def __init__(self, results):
        self.results = results
    def predict(self, image):
        return self.results

def test_maps_engine_results():
    result = SimpleNamespace(
        detector=SimpleNamespace(bounding_box=(1, 2, 30, 40)),
        ocr=SimpleNamespace(text="А123ВС77", confidence=0.93),
    )
    recognizer = FastAlprRecognizer(alpr=FakeEngine([result]))
    reads = recognizer.read(Frame(np.zeros((10, 10, 3), np.uint8)))
    assert reads == [PlateRead(text="А123ВС77", confidence=0.93, bbox=(1, 2, 30, 40))]

def test_empty_results():
    recognizer = FastAlprRecognizer(alpr=FakeEngine([]))
    assert recognizer.read(Frame(np.zeros((10, 10, 3), np.uint8))) == []

def test_maps_object_bounding_box():
    result = SimpleNamespace(
        detector=SimpleNamespace(bounding_box=SimpleNamespace(x1=1, y1=2, x2=30, y2=40)),
        ocr=SimpleNamespace(text="В456ОР77", confidence=0.88),
    )
    recognizer = FastAlprRecognizer(alpr=FakeEngine([result]))
    reads = recognizer.read(Frame(np.zeros((10, 10, 3), np.uint8)))
    assert reads == [PlateRead(text="В456ОР77", confidence=0.88, bbox=(1, 2, 30, 40))]

def test_maps_installed_fast_alpr_result_shape():
    result = SimpleNamespace(
        detection=SimpleNamespace(bounding_box=SimpleNamespace(x1=1, y1=2, x2=30, y2=40)),
        ocr=SimpleNamespace(text="Е789КХ77", confidence=[0.8, 1.0]),
    )
    no_ocr = SimpleNamespace(
        detection=SimpleNamespace(bounding_box=SimpleNamespace(x1=1, y1=2, x2=30, y2=40)),
        ocr=None,
    )
    recognizer = FastAlprRecognizer(alpr=FakeEngine([result, no_ocr]))
    reads = recognizer.read(Frame(np.zeros((10, 10, 3), np.uint8)))
    assert reads == [PlateRead(text="Е789КХ77", confidence=0.9, bbox=(1, 2, 30, 40))]
