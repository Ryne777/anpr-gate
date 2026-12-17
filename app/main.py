from app.adapters.camera_opencv import OpenCVCamera
from app.adapters.gate_mock import MockGateDriver
from app.adapters.recognizer_fast_alpr import FastAlprRecognizer
from app.config import Config
from app.factory import create_app

config = Config()
app = create_app(
    config,
    source=OpenCVCamera(
        config.camera_index, config.camera_width, config.camera_height
    ),
    recognizer=FastAlprRecognizer(),
    gate=MockGateDriver(),
)
