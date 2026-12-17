import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime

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


@dataclass
class CsvRowError:
    line: int
    message: str


@dataclass
class ImportReport:
    added: int = 0
    duplicates: int = 0
    errors: list[CsvRowError] = field(default_factory=list)


_HEADER_FIRST_CELLS = {"номер", "plate", "number"}


def _parse_csv_date(value: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        pass
    try:
        return datetime.strptime(value, "%d.%m.%Y").date()
    except ValueError:
        raise ValueError(f"Некорректная дата: {value}") from None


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

    def import_csv(self, data: bytes) -> ImportReport:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1251")

        report = ImportReport()
        reader = csv.reader(io.StringIO(text, newline=""))
        header_checked = False
        for row in reader:
            line = reader.line_num
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            if not header_checked:
                header_checked = True
                if row[0].strip().lower() in _HEADER_FIRST_CELLS:
                    continue

            plate = row[0].strip() if len(row) > 0 else ""
            raw_from = row[1].strip() if len(row) > 1 else ""
            raw_until = row[2].strip() if len(row) > 2 else ""
            note = row[3].strip() if len(row) > 3 else ""

            if not normalize_plate(plate):
                report.errors.append(CsvRowError(line, "Пустой номер"))
                continue

            try:
                valid_from = _parse_csv_date(raw_from)
                valid_until = _parse_csv_date(raw_until)
            except ValueError as exc:
                report.errors.append(CsvRowError(line, str(exc)))
                continue

            try:
                self.create(
                    plate,
                    valid_from=valid_from,
                    valid_until=valid_until,
                    note=note or None,
                )
            except DuplicatePermit:
                report.duplicates += 1
            except InvalidPermitRange as exc:
                report.errors.append(CsvRowError(line, str(exc)))
            else:
                report.added += 1

        return report
