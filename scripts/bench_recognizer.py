"""Ручной замер распознавания fast-alpr на кадрах с USB-камеры."""

import time

from app.adapters.camera_opencv import OpenCVCamera
from app.adapters.recognizer_fast_alpr import FastAlprRecognizer
from app.config import Config
from app.interfaces import Frame

MAX_FRAMES = 100
MAX_MISSES = 20
MISS_SLEEP_SECONDS = 0.05


def main() -> int:
    config = Config()
    camera = OpenCVCamera(config.camera_index, config.camera_width, config.camera_height)
    try:
        if not camera.status()["ok"]:
            print(f"Камера не открылась (индекс {config.camera_index}). Проверьте подключение.")
            return 1

        frame = _read_frame(camera)
        if frame is None:
            print("Камера не отдаёт кадры. Проверьте подключение.")
            return 1

        print("Загрузка моделей fast-alpr...")
        recognizer = FastAlprRecognizer()
        recognizer.read(frame)  # прогрев вне замера: загрузка моделей не входит в задержку
        print("Модели загружены, прогрев выполнен.")

        latencies: list[float] = []
        plates: dict[str, int] = {}
        misses = 0
        while len(latencies) < MAX_FRAMES and misses < MAX_MISSES:
            frame = camera.read()
            if frame is None:
                misses += 1
                time.sleep(MISS_SLEEP_SECONDS)
                continue
            misses = 0
            started = time.perf_counter()
            reads = recognizer.read(frame)
            latencies.append(time.perf_counter() - started)
            for read in reads:
                plates[read.text] = plates.get(read.text, 0) + 1

        if not latencies:
            print("Не удалось обработать ни одного кадра.")
            return 1

        average = sum(latencies) / len(latencies)
        print(f"Обработано кадров: {len(latencies)}")
        print(f"Средняя задержка распознавания: {average * 1000:.1f} мс")
        print(f"FPS распознавания: {1 / average:.1f}")
        if plates:
            print("Распознанные номера:")
            for text, count in plates.items():
                print(f"  {text}: {count}")
        else:
            print("Номера не распознаны.")
        return 0
    finally:
        camera.close()


def _read_frame(camera) -> Frame | None:
    for _ in range(MAX_MISSES):
        frame = camera.read()
        if frame is not None:
            return frame
        time.sleep(MISS_SLEEP_SECONDS)
    return None


if __name__ == "__main__":
    raise SystemExit(main())
