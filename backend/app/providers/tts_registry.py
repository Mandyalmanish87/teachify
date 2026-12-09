"""Registry and factory for replaceable TTSProvider implementations."""

from __future__ import annotations

from typing import Callable

from app.core.config import Settings
from app.core.exceptions import TTSUnavailableError
from app.providers.edge_tts_provider import EdgeTTSProvider
from app.providers.gemini_tts_provider import GeminiTTSProvider
from app.providers.tts_base import TTSProvider
from app.providers.windows_sapi_tts import WindowsSAPITTSProvider

TTSProviderFactory = Callable[[Settings], TTSProvider]

_TTS_PROVIDER_REGISTRY: dict[str, TTSProviderFactory] = {}


def register_tts_provider(name: str, factory: TTSProviderFactory) -> None:
    """Register a TTS provider factory under a normalized lowercase name."""
    normalized = name.strip().lower()
    if not normalized:
        raise ValueError("TTS provider name cannot be empty.")
    _TTS_PROVIDER_REGISTRY[normalized] = factory


def _build_edge_provider(settings: Settings) -> TTSProvider:
    return EdgeTTSProvider(
        default_voice=settings.tts_default_voice,
        max_text_chars=settings.tts_max_text_chars,
        max_retries=settings.tts_max_retries,
    )


def _build_windows_sapi_provider(settings: Settings) -> TTSProvider:
    return WindowsSAPITTSProvider(
        max_text_chars=settings.tts_max_text_chars,
    )


def _build_gemini_tts_provider(settings: Settings) -> TTSProvider:
    return GeminiTTSProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        max_text_chars=settings.tts_max_text_chars,
    )


register_tts_provider("edge", _build_edge_provider)
register_tts_provider("windows_sapi", _build_windows_sapi_provider)
register_tts_provider("gemini", _build_gemini_tts_provider)


def list_registered_tts_providers() -> list[str]:
    """Return registered TTS provider keys in registration order."""
    return list(_TTS_PROVIDER_REGISTRY.keys())


def create_tts_provider(settings: Settings, provider_name: str | None = None) -> TTSProvider:
    """Instantiate the configured or explicitly requested TTS provider."""
    target = (provider_name or settings.tts_provider).strip().lower()
    factory = _TTS_PROVIDER_REGISTRY.get(target)
    if factory is None:
        supported = ", ".join(sorted(_TTS_PROVIDER_REGISTRY.keys()))
        raise TTSUnavailableError(
            f"Unsupported TTS provider '{target}'. Supported providers: {supported}."
        )
    return factory(settings)


def create_fallback_tts_provider(settings: Settings) -> TTSProvider | None:
    """Instantiate the configured fallback TTS provider when distinct and valid."""
    fallback = (settings.tts_fallback_provider or "").strip().lower()
    primary = settings.tts_provider.strip().lower()
    if not fallback or fallback == primary:
        return None
    factory = _TTS_PROVIDER_REGISTRY.get(fallback)
    return factory(settings) if factory is not None else None
