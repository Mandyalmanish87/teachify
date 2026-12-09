"""Registry and factory for creating replaceable AI providers from settings."""

from collections.abc import Callable

from app.core.config import Settings
from app.core.exceptions import AIConfigurationError
from app.providers.base import AIProvider
from app.providers.gemini import GeminiProvider

ProviderFactory = Callable[[Settings], AIProvider]


def _build_gemini_provider(settings: Settings) -> AIProvider:
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        fallback_models=settings.gemini_fallback_model_list,
        timeout_seconds=settings.ai_timeout_seconds,
        max_retries=settings.ai_max_retries,
        max_output_tokens=settings.ai_max_output_tokens,
    )


_PROVIDER_REGISTRY: dict[str, ProviderFactory] = {
    "gemini": _build_gemini_provider,
}


def register_ai_provider(name: str, factory: ProviderFactory) -> None:
    """Register a named AI provider factory without modifying planner logic."""
    _PROVIDER_REGISTRY[name.strip().lower()] = factory


def list_registered_providers() -> list[str]:
    """Return available provider identifiers."""
    return sorted(_PROVIDER_REGISTRY.keys())


def create_ai_provider(settings: Settings) -> AIProvider:
    """Instantiate the configured AIProvider based on backend settings."""
    key = settings.ai_provider.strip().lower()
    factory = _PROVIDER_REGISTRY.get(key)
    if factory is None:
        supported = ", ".join(list_registered_providers())
        raise AIConfigurationError(
            f"Unsupported AI_PROVIDER '{settings.ai_provider}'. Supported providers: {supported}."
        )
    return factory(settings)
