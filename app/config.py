from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    camera_index: int = 0
    camera_width: int = 1280
    camera_height: int = 720
    confidence_threshold: float = 0.7
    aggregation_window_seconds: float = 2.0
    aggregation_min_reads: int = 3
    cooldown_seconds: float = 60.0
    retention_days: int = 90
    session_secret: str = "dev-secret-change-me"
    operator_password_hash: str = ""
    db_path: Path = Path("data/app.db")
    photos_dir: Path = Path("data/photos")
    gate_driver: str = "mock"

    model_config = SettingsConfigDict(env_prefix="ANPR_", env_file=".env", extra="ignore")
