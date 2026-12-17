from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.api.auth import auth_router
from app.config import Config


def create_app(
    config: Config | None = None,
    *,
    source=None,
    recognizer=None,
    gate=None,
) -> FastAPI:
    app = FastAPI()
    config = config or Config()
    app.state.config = config
    app.state.source = source
    app.state.recognizer = recognizer
    app.state.gate = gate
    app.add_middleware(
        SessionMiddleware,
        secret_key=config.session_secret,
        session_cookie="session",
        same_site="lax",
        https_only=False,
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth_router)

    return app
