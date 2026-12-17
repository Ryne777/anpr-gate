from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Event
from app.normalization import normalize_plate


class EventService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        photos_dir: Path | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._photos_dir = photos_dir

    def create(
        self,
        *,
        decision: str,
        direction: str = "entry",
        plate_raw: str | None = None,
        plate_normalized: str | None = None,
        confidence: float | None = None,
        reason: str | None = None,
        permit_id: int | None = None,
        photo_path: str | None = None,
        gate_ok: bool | None = None,
        gate_detail: str | None = None,
        created_at: datetime | None = None,
    ) -> Event:
        with self._session_factory() as session:
            event = Event(
                decision=decision,
                direction=direction,
                plate_raw=plate_raw,
                plate_normalized=plate_normalized,
                confidence=confidence,
                reason=reason,
                permit_id=permit_id,
                photo_path=photo_path,
                gate_ok=gate_ok,
                gate_detail=gate_detail,
                created_at=created_at if created_at is not None else datetime.now(),
            )
            session.add(event)
            session.commit()
            return event

    def list(
        self,
        limit: int = 50,
        plate: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[Event]:
        stmt = select(Event)
        if plate:
            stmt = stmt.where(
                Event.plate_normalized == normalize_plate(plate)
            )
        if date_from is not None:
            stmt = stmt.where(
                Event.created_at >= datetime.combine(date_from, time.min)
            )
        if date_to is not None:
            next_day = date_to + timedelta(days=1)
            stmt = stmt.where(
                Event.created_at < datetime.combine(next_day, time.min)
            )
        stmt = stmt.order_by(
            Event.created_at.desc(), Event.id.desc()
        ).limit(limit)
        with self._session_factory() as session:
            return list(session.scalars(stmt))

    def cleanup(self, now: datetime, retention_days: int) -> int:
        cutoff = now - timedelta(days=retention_days)
        with self._session_factory() as session:
            events = list(
                session.scalars(
                    select(Event).where(Event.created_at < cutoff)
                )
            )
            for event in events:
                if self._photos_dir is not None and event.photo_path:
                    (self._photos_dir / event.photo_path).unlink(
                        missing_ok=True
                    )
                session.delete(event)
            session.commit()
            return len(events)
