"""Provider-independent Text-to-Speech (TTS) interface and shared models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel, Field

NarrationStyle = Literal["calm_teacher", "clear_slow", "focused_review"]

STYLE_RATE_MULTIPLIER: dict[str, float] = {
    "calm_teacher": 1.0,
    "clear_slow": 0.86,
    "focused_review": 1.06,
}


def compute_effective_rate(speaking_rate: float, style: str) -> float:
    """Combine user speaking speed and teaching style multiplier safely within [0.5, 2.0]."""
    multiplier = STYLE_RATE_MULTIPLIER.get(style, 1.0)
    combined = speaking_rate * multiplier
    return round(max(0.5, min(2.0, combined)), 3)


class TTSVoiceInfo(BaseModel):
    """Metadata describing an available speech synthesis voice."""

    voice_id: str = Field(..., min_length=1, max_length=120)
    label: str = Field(..., min_length=1, max_length=120)
    language: str = Field(default="en-US", min_length=2, max_length=32)
    gender: str = Field(default="neutral", min_length=1, max_length=32)
    provider: str = Field(..., min_length=1, max_length=64)
    description: str = Field(default="", max_length=240)
    style_support: list[NarrationStyle] = Field(
        default_factory=lambda: ["calm_teacher", "clear_slow", "focused_review"]
    )


class TTSCapabilities(BaseModel):
    """Capabilities reported by a TTS provider."""

    provider: str = Field(..., min_length=1, max_length=64)
    available: bool
    supports_styles: bool = True
    supports_speed: bool = True
    supported_formats: list[str] = Field(default_factory=lambda: ["mp3"])
    default_voice: str = Field(..., min_length=1, max_length=120)
    max_text_chars: int = Field(default=4000, ge=200, le=15000)
    voices: list[TTSVoiceInfo] = Field(default_factory=list)
    status_message: str = Field(default="Ready")


class TTSHealthStatus(BaseModel):
    """Health check response for a TTS provider."""

    provider: str = Field(..., min_length=1, max_length=64)
    available: bool
    default_voice: str = Field(..., min_length=1, max_length=120)
    status_message: str = Field(default="Ready")


class TTSSynthesisRequest(BaseModel):
    """Normalized request passed to a concrete TTSProvider."""

    text: str = Field(..., min_length=1, max_length=15000)
    voice: str = Field(..., min_length=1, max_length=120)
    style: NarrationStyle = "calm_teacher"
    speaking_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    audio_format: str = Field(default="mp3", min_length=2, max_length=16)
    timeout_seconds: int = Field(default=30, ge=5, le=180)


class TTSBoundaryEvent(BaseModel):
    """Provider-emitted sentence or word timing marker converted to milliseconds."""

    kind: Literal["sentence", "word"] = "sentence"
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., gt=0)
    text: str = Field(..., min_length=1, max_length=2000)


class TTSSynthesisResult(BaseModel):
    """Synthesized audio payload and metadata returned by a TTSProvider."""

    audio_bytes: bytes = Field(..., min_length=1)
    mime_type: str = Field(..., min_length=3, max_length=64)
    audio_format: str = Field(..., min_length=2, max_length=16)
    duration_seconds: float = Field(..., gt=0.0)
    byte_size: int = Field(..., gt=0)
    provider: str = Field(..., min_length=1, max_length=64)
    voice: str = Field(..., min_length=1, max_length=120)
    style: NarrationStyle = "calm_teacher"
    speaking_rate: float = Field(..., ge=0.5, le=2.0)
    boundaries: list[TTSBoundaryEvent] = Field(default_factory=list)


class TTSProvider(ABC):
    """Replaceable Text-to-Speech provider contract."""

    provider_name: str = "base"

    @abstractmethod
    def get_capabilities(self) -> TTSCapabilities:
        """Return provider metadata, supported formats, and available voices."""

    @abstractmethod
    async def generate_audio(self, request: TTSSynthesisRequest) -> TTSSynthesisResult:
        """Synthesize spoken audio bytes from plain narration text."""

    @abstractmethod
    async def health_check(self) -> TTSHealthStatus:
        """Check whether the TTS provider is currently reachable and ready."""
