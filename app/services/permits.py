from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Permit
from app.normalization import normalize_plate


class DuplicatePermit(Exception):
    pass


class PermitNotFound(Exception):
    pass


class InvalidPermitRange(ValueError):
    pass


class PermitService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _validate_range(
        valid_from: date | None, valid_until: date | None
    ) -> None:
        if (
            valid_from is not None
            and valid_until is not None
            and valid_until < valid_from
        ):
            raise InvalidPermitRange(
                "Дата окончания не может быть раньше даты начала"
            )

    def create(
        self,
        plate: str,
        valid_from: date | None = None,
        valid_until: date | None = None,
        note: str | None = None,
    ) -> Permit:
        plate_normalized = normalize_plate(plate)
        self._validate_range(valid_from, valid_until)
        with self._session_factory() as session:
            existing = session.scalar(
                select(Permit).where(
                    Permit.plate_normalized == plate_normalized
                )
            )
            if existing is not None:
                raise DuplicatePermit(plate_normalized)
            permit = Permit(
                plate_normalized=plate_normalized,
                valid_from=valid_from,
                valid_until=valid_until,
                note=note,
            )
            session.add(permit)
            session.commit()
            return permit

    def list(self) -> list[Permit]:
        with self._session_factory() as session:
            return list(session.scalars(select(Permit).order_by(Permit.id)))

    def update(self, permit_id: int, changes: dict) -> Permit:
        with self._session_factory() as session:
            permit = session.get(Permit, permit_id)
            if permit is None:
                raise PermitNotFound(permit_id)

            allowed = {"plate", "valid_from", "valid_until", "note"}
            applied = {k: v for k, v in changes.items() if k in allowed}

            if applied.get("plate") is not None:
                new_plate = normalize_plate(applied["plate"])
                conflict = session.scalar(
                    select(Permit).where(
                        Permit.plate_normalized == new_plate,
                        Permit.id != permit_id,
                    )
                )
                if conflict is not None:
                    raise DuplicatePermit(new_plate)
                permit.plate_normalized = new_plate

            new_valid_from = (
                applied["valid_from"]
                if "valid_from" in applied
                else permit.valid_from
            )
            new_valid_until = (
                applied["valid_until"]
                if "valid_until" in applied
                else permit.valid_until
            )
            self._validate_range(new_valid_from, new_valid_until)

            permit.valid_from = new_valid_from
            permit.valid_until = new_valid_until
            if "note" in applied:
                permit.note = applied["note"]

            session.commit()
            return permit

    def delete(self, permit_id: int) -> None:
        with self._session_factory() as session:
            permit = session.get(Permit, permit_id)
            if permit is None:
                raise PermitNotFound(permit_id)
            session.delete(permit)
            session.commit()

    def get_by_plate(self, plate_normalized: str) -> Permit | None:
        with self._session_factory() as session:
            return session.scalar(
                select(Permit).where(
                    Permit.plate_normalized == plate_normalized
                )
            )

    def is_active(self, permit: Permit, on_date: date) -> bool:
        return (
            permit.valid_from is None or permit.valid_from <= on_date
        ) and (
            permit.valid_until is None or on_date <= permit.valid_until
        )
