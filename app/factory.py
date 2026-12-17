from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.api.auth import auth_router
from app.api.events import events_router, photos_router
from app.api.permits import permits_router
from app.config import Config
from app.db import create_db_engine, create_sessionmaker, init_db
from app.services.events import EventService
from app.services.permits import PermitService


def create_app(
    config: Config | None = None,
    *,
    source=None,
    recognizer=None,
    gate=None,
) -> FastAPI:
    config = config or Config()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config.db_path.parent.mkdir(parents=True, exist_ok=True)
        config.photos_dir.mkdir(parents=True, exist_ok=True)
        engine = create_db_engine(config)
        init_db(engine)
        session_factory = create_sessionmaker(engine)
        app.state.permits = PermitService(session_factory)
        app.state.events = EventService(
            session_factory, photos_dir=config.photos_dir
        )
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(lifespan=lifespan)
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
    app.include_router(permits_router)
    app.include_router(events_router)
    app.include_router(photos_router)

    return app
