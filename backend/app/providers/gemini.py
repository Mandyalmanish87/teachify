"""Google Gemini AI provider implemented using the official google-genai SDK."""

import asyncio
from collections.abc import Callable
import re
import time
from typing import Any, TypeVar

import anyio
from google import genai
from google.genai import errors as genai_errors, types as genai_types
from pydantic import BaseModel, ValidationError

from app.core.exceptions import (
    AIAuthenticationError,
    AIConfigurationError,
    AIInvalidResponseError,
    AIProviderError,
    AIQuotaExceededError,
    AITimeoutError,
)
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult

TModel = TypeVar("TModel", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


def _strip_json_fences(raw_text: str) -> str:
    stripped = raw_text.strip()
    match = _CODE_FENCE_RE.match(stripped)
    return match.group(1).strip() if match else stripped


def _is_timeout_exception(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    return isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or (
        "timeout" in name or "timed out" in message or "deadline_exceeded" in message
    )


def _classify_api_error(exc: genai_errors.APIError) -> tuple[bool, Exception]:
    """Map Gemini SDK APIError to retryability and a domain exception (never exposing credentials)."""
    status_code = getattr(exc, "code", None)
    message = str(exc).lower()

    if status_code in (401, 403) or "api_key_invalid" in message or "permission_denied" in message:
        return False, AIAuthenticationError()
    if status_code == 429 or "resource_exhausted" in message or "quota" in message:
        return True, AIQuotaExceededError()
    if status_code in (408, 504) or "deadline_exceeded" in message or "timeout" in message:
        return True, AITimeoutError()
    if status_code in (500, 502, 503):
        return True, AIProviderError(f"Gemini service is temporarily unavailable (HTTP {status_code}).")
    return False, AIProviderError(f"Gemini API request failed (HTTP {status_code or 'unknown'}).")


class GeminiProvider(AIProvider):
    """Gemini adapter backed by the official Google Gen AI Python SDK (`google-genai`)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: int = 60,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.6,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_backoff_seconds = retry_backoff_seconds
        self._client_factory = client_factory
        self._client: Any | None = None

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def _get_client(self) -> Any:
        if not self._api_key and self._client_factory is None:
            raise AIConfigurationError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in backend/.env."
            )
        if self._client is None:
            if self._client_factory is not None:
                self._client = self._client_factory()
            else:
                http_options = genai_types.HttpOptions(timeout=self._timeout_seconds * 1000)
                self._client = genai.Client(api_key=self._api_key, http_options=http_options)
        return self._client

    def _call_sdk(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        temperature: float,
    ) -> Any:
        client = self._get_client()
        config = genai_types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            response_mime_type="application/json",
            response_json_schema=response_model.model_json_schema(),
        )
        return client.models.generate_content(
            model=self._model,
            contents=user_prompt,
            config=config,
        )

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        temperature: float = 0.2,
    ) -> StructuredGenerationResult[TModel]:
        started = time.perf_counter()
        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = await anyio.to_thread.run_sync(
                    lambda: self._call_sdk(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        response_model=response_model,
                        temperature=temperature,
                    )
                )
                raw_text = str(getattr(response, "text", None) or "").strip()
                if not raw_text:
                    raise AIInvalidResponseError("Gemini returned an empty response body.")

                cleaned_json = _strip_json_fences(raw_text)
                try:
                    parsed = response_model.model_validate_json(cleaned_json)
                except ValidationError as exc:
                    raise AIInvalidResponseError(
                        f"AI response failed structured schema validation: {exc.error_count()} validation error(s)."
                    ) from exc

                usage_meta = getattr(response, "usage_metadata", None)
                latency_ms = max(0, int((time.perf_counter() - started) * 1000))
                return StructuredGenerationResult(
                    parsed=parsed,
                    raw_text=raw_text,
                    usage=AIUsageMetadata(
                        provider=self.provider_name,
                        model=self._model,
                        latency_ms=latency_ms,
                        input_tokens=getattr(usage_meta, "prompt_token_count", None),
                        output_tokens=getattr(usage_meta, "candidates_token_count", None),
                    ),
                )
            except (AIConfigurationError, AIAuthenticationError, AIInvalidResponseError):
                raise
            except genai_errors.APIError as exc:
                retryable, mapped = _classify_api_error(exc)
                last_error = mapped
                if not retryable or attempt >= self._max_retries:
                    raise mapped from exc
            except Exception as exc:
                if _is_timeout_exception(exc):
                    last_error = AITimeoutError()
                    if attempt >= self._max_retries:
                        raise last_error from exc
                else:
                    raise AIProviderError("Unexpected error communicating with Gemini API.") from exc

            await asyncio.sleep(self._retry_backoff_seconds * (2**attempt))

        assert last_error is not None
        raise last_error
