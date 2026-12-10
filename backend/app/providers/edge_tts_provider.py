"""Microsoft Edge Neural TTS adapter using edge-tts."""

from __future__ import annotations

import asyncio
import importlib.util
import random
from typing import ClassVar

from app.core.exceptions import (
    AudioGenerationError,
    TTSRateLimitError,
    TTSTimeoutError,
    TTSUnavailableError,
)
from app.providers.tts_base import (
    TTSBoundaryEvent,
    TTSCapabilities,
    TTSHealthStatus,
    TTSProvider,
    TTSSynthesisRequest,
    TTSSynthesisResult,
    TTSVoiceInfo,
    compute_effective_rate,
)

_MPEG1_BITRATES = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
_MPEG2_BITRATES = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0]
_MPEG1_RATES = [44100, 48000, 32000]
_MPEG2_RATES = [22050, 24000, 16000]
_MPEG25_RATES = [11025, 12000, 8000]


def estimate_mp3_duration_seconds(data: bytes) -> float:
    """Parse MPEG audio frames when possible to compute accurate MP3 duration."""
    if not data:
        return 0.0

    offset = 0
    total = len(data)
    if total >= 10 and data[:3] == b"ID3":
        tag_size = (
            ((data[6] & 0x7F) << 21)
            | ((data[7] & 0x7F) << 14)
            | ((data[8] & 0x7F) << 7)
            | (data[9] & 0x7F)
        )
        offset = min(total, 10 + tag_size)

    duration = 0.0
    parsed_frames = 0

    while offset + 4 <= total:
        if data[offset] != 0xFF or (data[offset + 1] & 0xE0) != 0xE0:
            offset += 1
            continue

        b1, b2 = data[offset + 1], data[offset + 2]
        version_id = (b1 >> 3) & 0x03
        layer = (b1 >> 1) & 0x03
        bitrate_idx = (b2 >> 4) & 0x0F
        sr_idx = (b2 >> 2) & 0x03
        padding = (b2 >> 1) & 0x01

        if version_id == 1 or layer != 1 or bitrate_idx in (0, 15) or sr_idx == 3:
            offset += 1
            continue

        if version_id == 3:  # MPEG 1 Layer III
            sample_rate = _MPEG1_RATES[sr_idx]
            bitrate = _MPEG1_BITRATES[bitrate_idx] * 1000
            samples_per_frame = 1152
            frame_size = int((144 * bitrate) / sample_rate) + padding
        else:  # MPEG 2 / 2.5 Layer III
            sample_rate = _MPEG2_RATES[sr_idx] if version_id == 2 else _MPEG25_RATES[sr_idx]
            bitrate = _MPEG2_BITRATES[bitrate_idx] * 1000
            samples_per_frame = 576
            frame_size = int((72 * bitrate) / sample_rate) + padding

        if frame_size < 24:
            offset += 1
            continue

        duration += samples_per_frame / sample_rate
        parsed_frames += 1
        offset += frame_size

    if parsed_frames > 0 and duration > 0.0:
        return round(duration, 2)

    # Conservative fallback for Edge TTS (~48 kbps MP3)
    return round(max(0.5, (total * 8.0) / 48000.0), 2)


def is_valid_mp3_bytes(data: bytes) -> bool:
    """Verify non-empty MP3 frame sync or ID3 header."""
    if len(data) < 32:
        return False
    if data[:3] == b"ID3":
        return True
    for idx in range(min(64, len(data) - 1)):
        if data[idx] == 0xFF and (data[idx + 1] & 0xE0) == 0xE0:
            return True
    return False


def format_edge_rate(effective_rate: float) -> str:
    """Convert numeric rate multiplier (0.5..2.0) to Edge TTS signed percentage string."""
    pct = round((effective_rate - 1.0) * 100)
    pct = max(-50, min(100, pct))
    return f"{pct:+d}%"


class EdgeTTSProvider(TTSProvider):
    """Primary neural TTS provider backed by edge-tts."""

    provider_name: ClassVar[str] = "edge"

    CURATED_VOICES: ClassVar[list[TTSVoiceInfo]] = [
        TTSVoiceInfo(
            voice_id="en-US-AriaNeural",
            label="Aria — Calm Classroom",
            language="en-US",
            gender="female",
            provider="edge",
            description="Warm, balanced instructional voice suited for step-by-step explanations.",
        ),
        TTSVoiceInfo(
            voice_id="en-US-GuyNeural",
            label="Guy — Clear Technical",
            language="en-US",
            gender="male",
            provider="edge",
            description="Crisp technical pacing for engineering derivations and worked examples.",
        ),
        TTSVoiceInfo(
            voice_id="en-US-JennyNeural",
            label="Jenny — Conversational Tutor",
            language="en-US",
            gender="female",
            provider="edge",
            description="Friendly tutor voice suited for introductions, checkpoints, and recaps.",
        ),
        TTSVoiceInfo(
            voice_id="en-US-AndrewNeural",
            label="Andrew — Steady Lecturer",
            language="en-US",
            gender="male",
            provider="edge",
            description="Measured academic tone for equations and detailed circuit analysis.",
        ),
        TTSVoiceInfo(
            voice_id="en-GB-SoniaNeural",
            label="Sonia — Academic British",
            language="en-GB",
            gender="female",
            provider="edge",
            description="Clear British English pronunciation for structured lectures.",
        ),
    ]

    def __init__(
        self,
        *,
        default_voice: str = "en-US-AriaNeural",
        max_text_chars: int = 4000,
        max_retries: int = 2,
    ) -> None:
        self._default_voice = default_voice or "en-US-AriaNeural"
        self._max_text_chars = max_text_chars
        self._max_retries = max_retries
        self._package_installed = importlib.util.find_spec("edge_tts") is not None

    def _resolve_voice(self, requested_voice: str | None) -> str:
        candidate = (requested_voice or "").strip()
        if not candidate:
            return self._default_voice
        known = {v.voice_id for v in self.CURATED_VOICES}
        if candidate in known or candidate.endswith("Neural"):
            return candidate
        return self._default_voice

    def get_capabilities(self) -> TTSCapabilities:
        return TTSCapabilities(
            provider=self.provider_name,
            available=self._package_installed,
            supports_styles=True,
            supports_speed=True,
            supported_formats=["mp3"],
            default_voice=self._default_voice,
            max_text_chars=self._max_text_chars,
            voices=list(self.CURATED_VOICES),
            status_message=(
                "Microsoft Edge Neural TTS ready"
                if self._package_installed
                else "edge-tts package is not installed in backend environment"
            ),
        )

    async def health_check(self) -> TTSHealthStatus:
        if not self._package_installed:
            return TTSHealthStatus(
                provider=self.provider_name,
                available=False,
                default_voice=self._default_voice,
                status_message="edge-tts package is not installed.",
            )
        return TTSHealthStatus(
            provider=self.provider_name,
            available=True,
            default_voice=self._default_voice,
            status_message="Edge Neural TTS configured and ready.",
        )

    async def _synthesize_once(
        self,
        *,
        text: str,
        voice: str,
        rate_arg: str,
        timeout_seconds: int,
    ) -> tuple[bytes, list[TTSBoundaryEvent]]:
        import edge_tts

        communicate = edge_tts.Communicate(
            text=text,
            voice=voice,
            rate=rate_arg,
            boundary="SentenceBoundary",
            connect_timeout=min(10, timeout_seconds),
            receive_timeout=timeout_seconds,
            max_retries=0,
        )

        chunks: list[bytes] = []
        boundaries: list[TTSBoundaryEvent] = []

        async def _collect() -> tuple[bytes, list[TTSBoundaryEvent]]:
            async for chunk in communicate.stream():
                ctype = chunk.get("type")
                if ctype == "audio":
                    data = chunk.get("data")
                    if isinstance(data, (bytes, bytearray)) and data:
                        chunks.append(bytes(data))
                elif ctype in ("SentenceBoundary", "WordBoundary"):
                    b_text = str(chunk.get("text") or "").strip()
                    offset_ticks = chunk.get("offset")
                    dur_ticks = chunk.get("duration")
                    if b_text and isinstance(offset_ticks, (int, float)) and isinstance(dur_ticks, (int, float)):
                        start_ms = max(0, int(offset_ticks // 10_000))
                        end_ms = max(start_ms + 80, int((offset_ticks + dur_ticks) // 10_000))
                        boundaries.append(
                            TTSBoundaryEvent(
                                kind="sentence" if ctype == "SentenceBoundary" else "word",
                                start_ms=start_ms,
                                end_ms=end_ms,
                                text=b_text[:2000],
                            )
                        )
            return b"".join(chunks), boundaries

        return await asyncio.wait_for(_collect(), timeout=float(timeout_seconds))

    async def generate_audio(self, request: TTSSynthesisRequest) -> TTSSynthesisResult:
        if not self._package_installed:
            raise TTSUnavailableError("Edge TTS library is not installed on the server.")

        cleaned = request.text.strip()
        if not cleaned:
            raise AudioGenerationError("Cannot synthesize empty narration text.", status_code=422)
        if len(cleaned) > self._max_text_chars:
            raise AudioGenerationError(
                f"Narration text exceeds the {self._max_text_chars}-character limit.",
                status_code=422,
            )

        voice = self._resolve_voice(request.voice)
        effective_rate = compute_effective_rate(request.speaking_rate, request.style)
        rate_arg = format_edge_rate(effective_rate)

        last_exc: Exception | None = None
        attempts = self._max_retries + 1

        for attempt in range(attempts):
            try:
                audio_bytes, boundaries = await self._synthesize_once(
                    text=cleaned,
                    voice=voice,
                    rate_arg=rate_arg,
                    timeout_seconds=request.timeout_seconds,
                )
                if not is_valid_mp3_bytes(audio_bytes):
                    raise AudioGenerationError("Edge TTS returned empty or invalid MP3 audio bytes.")

                duration = estimate_mp3_duration_seconds(audio_bytes)
                return TTSSynthesisResult(
                    audio_bytes=audio_bytes,
                    mime_type="audio/mpeg",
                    audio_format="mp3",
                    duration_seconds=duration,
                    byte_size=len(audio_bytes),
                    provider=self.provider_name,
                    voice=voice,
                    style=request.style,
                    speaking_rate=request.speaking_rate,
                    boundaries=boundaries,
                )
            except asyncio.TimeoutError as exc:
                last_exc = exc
                if attempt + 1 >= attempts:
                    raise TTSTimeoutError("Edge TTS timed out while generating speech.") from exc
            except AudioGenerationError:
                raise
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                if "429" in msg or "too many requests" in msg or "rate" in msg:
                    if attempt + 1 >= attempts:
                        raise TTSRateLimitError() from exc
                elif attempt + 1 >= attempts:
                    if any(tok in msg for tok in ("no audio was received", "connect", "dns", "network", "name or service", "503", "502")):
                        raise TTSUnavailableError(
                            "Neural TTS service could not be reached right now."
                        ) from exc
                    raise AudioGenerationError("Speech synthesis failed cleanly.") from exc

            # Bounded exponential backoff with jitter
            backoff = min(4.0, (0.6 * (2**attempt)) + random.uniform(0.05, 0.25))
            await asyncio.sleep(backoff)

        raise TTSUnavailableError("Text-to-speech synthesis failed after retries.") from last_exc
