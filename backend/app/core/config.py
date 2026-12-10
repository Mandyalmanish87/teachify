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
    app_version: str = Field(default="0.2.0")
    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")
    storage_dir: Path = Field(default=BACKEND_ROOT / "storage")
    database_path: Path = Field(default=BACKEND_ROOT / "storage" / "learning_studio.db")
    max_upload_mb: int = Field(default=30, ge=1, le=200)
    max_json_body_mb: int = Field(default=2, ge=1, le=20)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Authentication & rate limiting
    auth_required: bool = Field(default=False)
    session_ttl_hours: int = Field(default=168, ge=1, le=720)
    session_cookie_name: str = Field(default="ais_session", min_length=3, max_length=64)
    session_cookie_secure: bool = Field(default=False)
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_auth_per_minute: int = Field(default=20, ge=1, le=1000)
    rate_limit_generation_per_minute: int = Field(default=30, ge=1, le=1000)

    # Provider-independent AI configuration (backend-only)
    ai_provider: str = Field(default="gemini")
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.7-flash")
    gemini_fallback_models: str = Field(
        default="gemini-3.1-flash-lite,gemini-3.5-flash-lite,gemini-3.6-flash,gemini-3.5-flash"
    )
    ai_timeout_seconds: int = Field(default=60, ge=1, le=300)
    ai_max_retries: int = Field(default=2, ge=0, le=5)
    ai_max_output_tokens: int = Field(default=8192, ge=512, le=65536)
    lesson_context_max_chars: int = Field(default=24000, ge=1500, le=200000)
    lesson_context_max_pages: int = Field(default=12, ge=1, le=100)
    tts_provider: str = Field(default="edge", min_length=1, max_length=64)
    tts_fallback_provider: str = Field(default="windows_sapi", max_length=64)
    tts_default_voice: str = Field(default="en-US-AriaNeural", min_length=1, max_length=120)
    tts_default_style: str = Field(default="calm_teacher", min_length=1, max_length=40)
    tts_default_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    tts_audio_format: str = Field(default="mp3", min_length=2, max_length=16)
    tts_timeout_seconds: int = Field(default=30, ge=5, le=180)
    tts_max_retries: int = Field(default=2, ge=0, le=5)
    tts_max_text_chars: int = Field(default=4000, ge=200, le=15000)
    tts_lecture_max_segments_per_job: int = Field(default=60, ge=1, le=200)

    def resolve_storage_dir(self) -> Path:
        path = self.storage_dir
        return path if path.is_absolute() else (BACKEND_ROOT / path).resolve()

    def resolve_uploads_dir(self) -> Path:
        return self.resolve_storage_dir() / "uploads"

    def resolve_audio_dir(self) -> Path:
        return self.resolve_storage_dir() / "audio"

    def resolve_database_path(self) -> Path:
        path = self.database_path
        return path if path.is_absolute() else (BACKEND_ROOT / path).resolve()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_json_body_bytes(self) -> int:
        return self.max_json_body_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def effective_cookie_secure(self) -> bool:
        return self.session_cookie_secure or self.is_production

    def validate_production_config(self) -> None:
        """Fail fast at startup if production configuration violates security invariants."""
        if not self.is_production:
            return
        if not self.auth_required:
            raise ValueError(
                "Production deployments must enable AUTH_REQUIRED=true to protect user workspaces."
            )
        origins = self.cors_origin_list
        if not origins or any(origin == "*" for origin in origins):
            raise ValueError(
                "CORS_ORIGINS must specify explicit allowed origins (never '*') in production."
            )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def gemini_fallback_model_list(self) -> list[str]:
        primary = self.gemini_model.strip()
        seen = {primary} if primary else set()
        models: list[str] = []
        for item in self.gemini_fallback_models.split(","):
            name = item.strip()
            if name and name not in seen:
                seen.add(name)
                models.append(name)
        return models


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
