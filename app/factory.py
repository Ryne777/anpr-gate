import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.api.auth import auth_router
from app.api.events import events_router, photos_router
from app.api.gate import gate_router
from app.api.permits import permits_router
from app.api.status import status_router
from app.config import Config
from app.db import create_db_engine, create_sessionmaker, init_db
from app.pipeline import AccessPipeline
from app.services.events import EventService
from app.services.permits import PermitService
from app.web.routes import web_router

_APP_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)


async def _daily_cleanup(events: EventService, config: Config) -> None:
    while True:
        await asyncio.sleep(24 * 60 * 60)
        try:
            await asyncio.to_thread(
                events.cleanup, datetime.now(), config.retention_days
            )
        except Exception:
            logger.exception("Ошибка ежедневной очистки старых событий")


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
        pipeline: AccessPipeline | None = None
        cleanup_task: asyncio.Task[None] | None = None
        try:
            init_db(engine)
            session_factory = create_sessionmaker(engine)
            app.state.permits = PermitService(session_factory)
            app.state.events = EventService(
                session_factory, photos_dir=config.photos_dir
            )
            try:
                app.state.events.cleanup(
                    datetime.now(), config.retention_days
                )
            except Exception:
                logger.exception(
                    "Ошибка очистки старых событий при старте"
                )
            if (
                source is not None
                and recognizer is not None
                and gate is not None
            ):
                pipeline = AccessPipeline(
                    source,
                    recognizer,
                    gate,
                    app.state.permits,
                    app.state.events,
                    config.photos_dir,
                    config,
                )
                app.state.pipeline = pipeline
                pipeline.start()
            cleanup_task = asyncio.create_task(
                _daily_cleanup(app.state.events, config)
            )
            yield
        finally:
            if cleanup_task is not None:
                cleanup_task.cancel()
                with suppress(asyncio.CancelledError):
                    await cleanup_task
            if pipeline is not None:
                pipeline.stop()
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

    app.mount(
        "/static", StaticFiles(directory=_APP_DIR / "static"), name="static"
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth_router)
    app.include_router(permits_router)
    app.include_router(events_router)
    app.include_router(photos_router)
    app.include_router(status_router)
    app.include_router(gate_router)
    app.include_router(web_router)

    return app
