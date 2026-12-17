from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from app.auth import require_operator
from app.pipeline import build_mjpeg_stream

_APP_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(_APP_DIR / "templates"))

web_router = APIRouter()


def _logged_in(request: Request) -> bool:
    return bool(request.session.get("operator"))


@web_router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(
        request, "login.html", {"page": "login", "logged_in": False}
    )


@web_router.get("/")
def dashboard_page(request: Request):
    if not _logged_in(request):
        return RedirectResponse("/login")
    return templates.TemplateResponse(
        request, "dashboard.html", {"page": "dashboard", "logged_in": True}
    )


@web_router.get("/permits")
def permits_page(request: Request):
    if not _logged_in(request):
        return RedirectResponse("/login")
    return templates.TemplateResponse(
        request, "permits.html", {"page": "permits", "logged_in": True}
    )


@web_router.get("/stream")
def stream(
    request: Request, _: None = Depends(require_operator)
) -> StreamingResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Конвейер не запущен")
    return StreamingResponse(
        build_mjpeg_stream(pipeline),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )
