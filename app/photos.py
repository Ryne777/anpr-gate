import uuid
from datetime import datetime
from pathlib import Path

import cv2

from app.interfaces import Frame


def save_photo(
    frame: Frame, photos_dir: Path, now: datetime | None = None
) -> str:
    ok, buffer = cv2.imencode(
        ".jpg", frame.image, [cv2.IMWRITE_JPEG_QUALITY, 90]
    )
    if not ok:
        raise RuntimeError("Не удалось сохранить фото")
    now = now or datetime.now()
    day = now.strftime("%Y-%m-%d")
    directory = Path(photos_dir) / day
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4()}.jpg"
    (directory / filename).write_bytes(buffer.tobytes())
    return f"{day}/{filename}"
