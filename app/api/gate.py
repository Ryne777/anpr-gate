from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth import require_operator

gate_router = APIRouter(
    prefix="/api/gate",
    dependencies=[Depends(require_operator)],
)


@gate_router.post("/open")
def open_gate(request: Request) -> dict:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Конвейер не запущен")
    event = pipeline.manual_open()
    return {
        "ok": event.gate_ok,
        "detail": event.gate_detail or "",
        "event_id": event.id,
    }
