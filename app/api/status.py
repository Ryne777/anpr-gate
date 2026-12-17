from fastapi import APIRouter, Depends, Request

from app.auth import require_operator

status_router = APIRouter(
    prefix="/api",
    dependencies=[Depends(require_operator)],
)


@status_router.get("/status")
def get_status(request: Request) -> dict:
    state = request.app.state
    source = state.source
    gate = state.gate
    recognizer = state.recognizer
    pipeline = getattr(state, "pipeline", None)
    return {
        "camera": (
            source.status()
            if source is not None
            else {"ok": False, "detail": "не настроена"}
        ),
        "gate": (
            gate.status()
            if gate is not None
            else {"driver": "none", "ok": False, "detail": ""}
        ),
        "pipeline": {
            "running": pipeline.running if pipeline is not None else False,
            "recognizer": (
                type(recognizer).__name__ if recognizer is not None else None
            ),
        },
    }
