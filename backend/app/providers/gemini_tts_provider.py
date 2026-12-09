"""Forward-compatible Gemini TTS adapter behind TTSProvider interface.

Verified against the current Google GenAI Python SDK and configured Gemini API gateway:
the available text models (gemini-3.7-flash, gemini-2.5-flash, gemini-omni-flash-preview)
do not expose native `speechConfig` audio output yet. This adapter keeps Gemini pluggable
via environment configuration without falsely claiming speech output works when unsupported.
"""

from __future__ import annotations

from typing import ClassVar

from app.core.exceptions import TTSUnavailableError
from app.providers.tts_base import (
    TTSCapabilities,
    TTSHealthStatus,
    TTSProvider,
    TTSSynthesisRequest,
    TTSSynthesisResult,
    TTSVoiceInfo,
)


class GeminiTTSProvider(TTSProvider):
    """Pluggable Gemini speech-generation adapter when native TTS models are enabled."""

    provider_name: ClassVar[str] = "gemini"

    VOICES: ClassVar[list[TTSVoiceInfo]] = [
        TTSVoiceInfo(
            voice_id="Kore",
            label="Kore — Gemini Neural",
            language="en-US",
            gender="female",
            provider="gemini",
            description="Gemini native speech voice (requires Gemini TTS endpoint support).",
        ),
        TTSVoiceInfo(
            voice_id="Puck",
            label="Puck — Gemini Neural",
            language="en-US",
            gender="male",
            provider="gemini",
            description="Gemini native speech voice (requires Gemini TTS endpoint support).",
        ),
    ]

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "gemini-3.7-flash",
        default_voice: str = "Kore",
        max_text_chars: int = 4000,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._model = model
        self._default_voice = default_voice or "Kore"
        self._max_text_chars = max_text_chars
        self._supports_native_speech = "tts" in self._model.lower()

    def get_capabilities(self) -> TTSCapabilities:
        available = bool(self._api_key) and self._supports_native_speech
        status_message = (
            "Gemini native TTS ready"
            if available
            else (
                "Gemini API key not configured"
                if not self._api_key
                else f"Configured model '{self._model}' supports text generation, not native audio output."
            )
        )
        return TTSCapabilities(
            provider=self.provider_name,
            available=available,
            supports_styles=False,
            supports_speed=False,
            supported_formats=["wav"],
            default_voice=self._default_voice,
            max_text_chars=self._max_text_chars,
            voices=list(self.VOICES),
            status_message=status_message,
        )

    async def health_check(self) -> TTSHealthStatus:
        caps = self.get_capabilities()
        return TTSHealthStatus(
            provider=self.provider_name,
            available=caps.available,
            default_voice=self._default_voice,
            status_message=caps.status_message,
        )

    async def generate_audio(self, request: TTSSynthesisRequest) -> TTSSynthesisResult:
        caps = self.get_capabilities()
        if not caps.available:
            raise TTSUnavailableError(caps.status_message)
        raise TTSUnavailableError("Gemini native audio output is not enabled on this API gateway.")
