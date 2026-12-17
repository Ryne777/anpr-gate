from datetime import date, datetime

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from pydantic import BaseModel, ConfigDict

from app.auth import require_operator
from app.services.permits import (
    DuplicatePermit,
    InvalidPermitRange,
    PermitNotFound,
    PermitService,
)

permits_router = APIRouter(
    prefix="/api/permits",
    dependencies=[Depends(require_operator)],
)


class PermitCreate(BaseModel):
    plate: str
    valid_from: date | None = None
    valid_until: date | None = None
    note: str | None = None


class PermitPatch(BaseModel):
    plate: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    note: str | None = None


class PermitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plate_normalized: str
    valid_from: date | None
    valid_until: date | None
    note: str | None
    created_at: datetime


class ImportRowErrorOut(BaseModel):
    line: int
    message: str


class ImportReportOut(BaseModel):
    added: int
    duplicates: int
    errors: list[ImportRowErrorOut]


def _get_service(request: Request) -> PermitService:
    return request.app.state.permits


@permits_router.get("", response_model=list[PermitOut])
def list_permits(
    service: PermitService = Depends(_get_service),
) -> list:
    return service.list()


@permits_router.post("", response_model=PermitOut, status_code=201)
def create_permit(
    payload: PermitCreate,
    service: PermitService = Depends(_get_service),
) -> PermitOut:
    try:
        return service.create(
            payload.plate,
            valid_from=payload.valid_from,
            valid_until=payload.valid_until,
            note=payload.note,
        )
    except DuplicatePermit:
        raise HTTPException(
            status_code=409, detail="Пропуск с таким номером уже существует"
        )
    except InvalidPermitRange as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@permits_router.post("/import", response_model=ImportReportOut)
def import_permits(
    file: UploadFile = File(...),
    service: PermitService = Depends(_get_service),
) -> ImportReportOut:
    report = service.import_csv(file.file.read())
    return ImportReportOut(
        added=report.added,
        duplicates=report.duplicates,
        errors=[
            ImportRowErrorOut(line=error.line, message=error.message)
            for error in report.errors
        ],
    )


@permits_router.patch("/{permit_id}", response_model=PermitOut)
def update_permit(
    permit_id: int,
    payload: PermitPatch,
    service: PermitService = Depends(_get_service),
) -> PermitOut:
    try:
        return service.update(
            permit_id, payload.model_dump(exclude_unset=True)
        )
    except PermitNotFound:
        raise HTTPException(status_code=404, detail="Пропуск не найден")
    except DuplicatePermit:
        raise HTTPException(
            status_code=409, detail="Пропуск с таким номером уже существует"
        )
    except InvalidPermitRange as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@permits_router.delete("/{permit_id}", status_code=204)
def delete_permit(
    permit_id: int,
    service: PermitService = Depends(_get_service),
) -> Response:
    try:
        service.delete(permit_id)
    except PermitNotFound:
        raise HTTPException(status_code=404, detail="Пропуск не найден")
    return Response(status_code=204)
