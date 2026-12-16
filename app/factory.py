from fastapi import FastAPI

from app.config import Config


def create_app(
    config: Config | None = None,
    *,
    source=None,
    recognizer=None,
    gate=None,
) -> FastAPI:
    app = FastAPI()
    app.state.config = config or Config()
    app.state.source = source
    app.state.recognizer = recognizer
    app.state.gate = gate

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
