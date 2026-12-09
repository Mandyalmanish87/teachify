"""Local Windows System.Speech offline fallback TTS adapter."""

from __future__ import annotations

import asyncio
import base64
import io
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import ClassVar

from app.core.exceptions import AudioGenerationError, TTSTimeoutError, TTSUnavailableError
from app.providers.tts_base import (
    TTSCapabilities,
    TTSHealthStatus,
    TTSProvider,
    TTSSynthesisRequest,
    TTSSynthesisResult,
    TTSVoiceInfo,
    compute_effective_rate,
)


def parse_wav_duration_seconds(data: bytes) -> float:
    """Compute exact WAV playback duration via standard-library wave module."""
    with wave.open(io.BytesIO(data), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        if rate <= 0 or frames <= 0:
            return 0.0
        return round(frames / float(rate), 2)


class WindowsSAPITTSProvider(TTSProvider):
    """Offline fallback TTS adapter backed by Windows System.Speech."""

    provider_name: ClassVar[str] = "windows_sapi"

    VOICES: ClassVar[list[TTSVoiceInfo]] = [
        TTSVoiceInfo(
            voice_id="Microsoft David Desktop",
            label="David — Offline Local",
            language="en-US",
            gender="male",
            provider="windows_sapi",
            description="Local Windows speech voice usable without internet connectivity.",
        ),
        TTSVoiceInfo(
            voice_id="Microsoft Zira Desktop",
            label="Zira — Offline Local",
            language="en-US",
            gender="female",
            provider="windows_sapi",
            description="Local Windows speech voice usable without internet connectivity.",
        ),
    ]

    def __init__(
        self,
        *,
        default_voice: str = "Microsoft Zira Desktop",
        max_text_chars: int = 4000,
    ) -> None:
        self._default_voice = default_voice or "Microsoft Zira Desktop"
        self._max_text_chars = max_text_chars
        self._is_windows = os.name == "nt"

    def _resolve_voice(self, requested_voice: str | None) -> str:
        candidate = (requested_voice or "").strip()
        known = {v.voice_id for v in self.VOICES}
        return candidate if candidate in known else self._default_voice

    def get_capabilities(self) -> TTSCapabilities:
        return TTSCapabilities(
            provider=self.provider_name,
            available=self._is_windows,
            supports_styles=True,
            supports_speed=True,
            supported_formats=["wav"],
            default_voice=self._default_voice,
            max_text_chars=self._max_text_chars,
            voices=list(self.VOICES),
            status_message=(
                "Windows offline SpeechSynthesizer ready"
                if self._is_windows
                else "Windows SAPI fallback is only available on Windows hosts"
            ),
        )

    async def health_check(self) -> TTSHealthStatus:
        return TTSHealthStatus(
            provider=self.provider_name,
            available=self._is_windows,
            default_voice=self._default_voice,
            status_message=(
                "Windows offline SpeechSynthesizer ready"
                if self._is_windows
                else "Unavailable on non-Windows host"
            ),
        )

    def _synthesize_sync(
        self,
        *,
        text: str,
        voice: str,
        effective_rate: float,
        timeout_seconds: int,
    ) -> bytes:
        # Map multiplier [0.5, 2.0] to SAPI Rate [-6, 6]
        sapi_rate = max(-6, min(6, round((effective_rate - 1.0) * 6)))
        encoded_text = base64.b64encode(text.encode("utf-8")).decode("ascii")
        encoded_voice = base64.b64encode(voice.encode("utf-8")).decode("ascii")

        fd, tmp_wav = tempfile.mkstemp(prefix="ais_sapi_", suffix=".wav")
        os.close(fd)
        wav_path = Path(tmp_wav)
        try:
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$text = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('" + encoded_text + "')); "
                "$voiceName = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('" + encoded_voice + "')); "
                "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$installed = $synth.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }; "
                "if ($installed -contains $voiceName) { $synth.SelectVoice($voiceName) }; "
                f"$synth.Rate = {sapi_rate}; "
                f"$synth.SetOutputToWaveFile('{str(wav_path)}'); "
                "$synth.Speak($text); "
                "$synth.Dispose();"
            )
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            if completed.returncode != 0 or not wav_path.exists():
                raise TTSUnavailableError("Windows offline speech synthesis failed.")
            data = wav_path.read_bytes()
            if len(data) <= 44:
                raise AudioGenerationError("Windows offline speech synthesis produced an empty WAV file.")
            return data
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except OSError:
                pass

    async def generate_audio(self, request: TTSSynthesisRequest) -> TTSSynthesisResult:
        if not self._is_windows:
            raise TTSUnavailableError("Windows SAPI TTS is not available on this operating system.")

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

        try:
            wav_bytes = await asyncio.to_thread(
                self._synthesize_sync,
                text=cleaned,
                voice=voice,
                effective_rate=effective_rate,
                timeout_seconds=request.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise TTSTimeoutError("Windows offline speech synthesis timed out.") from exc

        try:
            duration = parse_wav_duration_seconds(wav_bytes)
        except Exception as exc:
            raise AudioGenerationError("Generated WAV audio header was invalid.") from exc

        if duration <= 0.0:
            raise AudioGenerationError("Generated WAV audio had zero duration.")

        return TTSSynthesisResult(
            audio_bytes=wav_bytes,
            mime_type="audio/wav",
            audio_format="wav",
            duration_seconds=duration,
            byte_size=len(wav_bytes),
            provider=self.provider_name,
            voice=voice,
            style=request.style,
            speaking_rate=request.speaking_rate,
        )
