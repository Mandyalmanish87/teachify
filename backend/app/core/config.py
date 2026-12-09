"""Application configuration loaded via environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Runtime settings for AI Learning Studio backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="AI Learning Studio")
    app_version: str = Field(default="0.1.0")
    environment: str = Field(default="development")
    storage_dir: Path = Field(default=BACKEND_ROOT / "storage")
    database_path: Path = Field(default=BACKEND_ROOT / "storage" / "learning_studio.db")
    max_upload_mb: int = Field(default=30, ge=1, le=200)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Provider-independent AI config (populated and consumed from Phase 2 onward)
    ai_provider: str = Field(default="gemini")
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")

    def resolve_storage_dir(self) -> Path:
        path = self.storage_dir
        return path if path.is_absolute() else (BACKEND_ROOT / path).resolve()

    def resolve_uploads_dir(self) -> Path:
        return self.resolve_storage_dir() / "uploads"

    def resolve_database_path(self) -> Path:
        path = self.database_path
        return path if path.is_absolute() else (BACKEND_ROOT / path).resolve()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
