import re
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from app.auth import require_operator
from app.services.events import EventService

events_router = APIRouter(
    prefix="/api/events",
    dependencies=[Depends(require_operator)],
)

photos_router = APIRouter(
    prefix="/photos",
    dependencies=[Depends(require_operator)],
)

_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FILENAME_RE = re.compile(r"^[0-9a-f-]+\.jpg$")


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    direction: str
    plate_raw: str | None
    plate_normalized: str | None
    confidence: float | None
    decision: str
    reason: str | None
    permit_id: int | None
    photo_path: str | None
    gate_ok: bool | None
    gate_detail: str | None


def _get_events(request: Request) -> EventService:
    return request.app.state.events


@events_router.get("", response_model=list[EventOut])
def list_events(
    limit: int = Query(50, ge=1, le=500),
    plate: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    service: EventService = Depends(_get_events),
) -> list:
    return service.list(
        limit=limit, plate=plate, date_from=date_from, date_to=date_to
    )


@photos_router.get("/{day}/{filename}")
def get_photo(day: str, filename: str, request: Request) -> FileResponse:
    if not _DAY_RE.fullmatch(day) or not _FILENAME_RE.fullmatch(filename):
        raise HTTPException(status_code=404, detail="Фото не найдено")
    path = request.app.state.config.photos_dir / day / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Фото не найдено")
    return FileResponse(path, media_type="image/jpeg")
