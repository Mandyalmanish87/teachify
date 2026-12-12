"""Google Gemini AI provider implemented using the official google-genai SDK."""

import asyncio
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import random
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
    AIInvalidModelError,
    AIInvalidResponseError,
    AIProviderError,
    AIProviderOverloadedError,
    AIQuotaExceededError,
    AITimeoutError,
    AppError,
)
from app.providers.base import (
    AIProvider,
    AIProviderStatus,
    AIUsageMetadata,
    StructuredGenerationResult,
    TextGenerationResult,
)

TModel = TypeVar("TModel", bound=BaseModel)
TParsed = TypeVar("TParsed")

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)
_MAX_RETRY_AFTER_SECONDS = 30.0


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


def _extract_retry_after_seconds(exc: Exception) -> float | None:
    """Parse HTTP Retry-After header from google-genai APIError response if available."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None

    raw_value = None
    for key, value in headers.items():
        if str(key).lower() == "retry-after":
            raw_value = str(value).strip()
            break
    if not raw_value:
        return None

    try:
        seconds = float(raw_value)
        return max(0.1, min(seconds, _MAX_RETRY_AFTER_SECONDS))
    except ValueError:
        pass

    try:
        dt = parsedate_to_datetime(raw_value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.1, min(delta, _MAX_RETRY_AFTER_SECONDS))
    except Exception:
        return None


def _classify_api_error(exc: genai_errors.APIError, model: str) -> tuple[str, AppError]:
    """Classify Gemini APIError into ('permanent' | 'fallback' | 'transient' | 'timeout', AppError)."""
    status_code = getattr(exc, "code", None)
    message = str(exc).lower()

    if status_code in (401, 403) or "api_key_invalid" in message or "permission_denied" in message:
        return "permanent", AIAuthenticationError()

    if status_code == 404 or (
        status_code == 400
        and any(tok in message for tok in ("model", "not found", "not supported", "thinking", "too many states", "constraint"))
    ):
        return (
            "fallback",
            AIInvalidModelError(
                f"Model '{model}' is unavailable or does not support the requested configuration."
            ),
        )

    if status_code == 429 or "resource_exhausted" in message or "quota" in message:
        return "transient", AIQuotaExceededError(
            f"Quota or rate limit reached on model '{model}'. Please try again shortly."
        )

    if status_code in (408, 504) or "deadline_exceeded" in message or "timeout" in message:
        return "timeout", AITimeoutError(
            f"Model '{model}' timed out before completing the response."
        )

    if status_code in (500, 502, 503, 529) or any(
        tok in message for tok in ("unavailable", "overloaded", "high demand")
    ):
        return "transient", AIProviderOverloadedError(
            f"Model '{model}' is experiencing temporary high demand (HTTP {status_code or 503})."
        )

    return "permanent", AIProviderError(
        f"Gemini API rejected the request for model '{model}' (HTTP {status_code or 'unknown'})."
    )


def _extract_finish_reason(response: Any) -> str:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return ""
    reason = getattr(candidates[0], "finish_reason", None)
    return str(reason or "").upper()


class GeminiProvider(AIProvider):
    """Gemini adapter backed by the official Google Gen AI Python SDK (`google-genai`)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        fallback_models: Sequence[str] = (),
        timeout_seconds: int = 60,
        max_retries: int = 2,
        max_output_tokens: int = 8192,
        retry_backoff_seconds: float = 0.6,
        model_cooldown_seconds: float = 120.0,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        seen = {self._model} if self._model else set()
        self._fallback_models: list[str] = []
        for item in fallback_models:
            name = item.strip()
            if name and name not in seen:
                seen.add(name)
                self._fallback_models.append(name)

        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._max_output_tokens = max_output_tokens
        self._retry_backoff_seconds = retry_backoff_seconds
        self._model_cooldown_seconds = model_cooldown_seconds
        self._client_factory = client_factory
        self._client: Any | None = None
        self._model_output_limits: dict[str, int] = {}
        self._model_cooldown_until: dict[str, float] = {}

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def candidate_models(self) -> list[str]:
        return [self._model, *self._fallback_models]

    def get_status(self) -> AIProviderStatus:
        now = time.monotonic()
        cooling = tuple(
            model
            for model in self.candidate_models
            if self._model_cooldown_until.get(model, 0.0) > now
        )
        is_configured = bool(self._api_key or self._client_factory is not None)
        has_model = bool(self._model)
        if not is_configured:
            msg = "Gemini API key is not configured in backend/.env."
        elif not has_model:
            msg = "Primary GEMINI_MODEL is missing in backend/.env."
        elif len(cooling) == len(self.candidate_models):
            msg = "All configured Gemini models are cooling down after recent transient errors."
        else:
            msg = "Gemini provider configured and ready."

        return AIProviderStatus(
            provider=self.provider_name,
            primary_model=self._model,
            fallback_models=tuple(self._fallback_models),
            configured=is_configured and has_model,
            available=is_configured and has_model,
            status_message=msg,
            timeout_seconds=self._timeout_seconds,
            cooling_down_models=cooling,
        )

    def _ordered_available_models(self) -> list[str]:
        """Prioritize healthy models while putting recently overloaded/timed-out models on cooldown."""
        all_models = self.candidate_models
        if self._model_cooldown_seconds <= 0 or len(all_models) <= 1:
            return all_models
        now = time.monotonic()
        healthy = [m for m in all_models if self._model_cooldown_until.get(m, 0.0) <= now]
        cooling = [m for m in all_models if m not in healthy]
        return healthy + cooling if healthy else all_models

    def _mark_model_unhealthy(self, model: str) -> None:
        if self._model_cooldown_seconds > 0:
            self._model_cooldown_until[model] = time.monotonic() + self._model_cooldown_seconds

    def _effective_attempt_timeout_seconds(self) -> int:
        if self._fallback_models:
            return min(self._timeout_seconds, 60)
        return self._timeout_seconds

    def _get_client(self) -> Any:
        if not self._api_key and self._client_factory is None:
            raise AIConfigurationError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in backend/.env."
            )
        if self._client is None:
            if self._client_factory is not None:
                self._client = self._client_factory()
            else:
                http_options = genai_types.HttpOptions(
                    timeout=self._effective_attempt_timeout_seconds() * 1000,
                    retry_options=genai_types.HttpRetryOptions(attempts=1),
                )
                self._client = genai.Client(api_key=self._api_key, http_options=http_options)
        return self._client

    def _resolve_output_token_limit(self, client: Any, model: str, requested_max_tokens: int) -> int:
        if model in self._model_output_limits:
            return min(requested_max_tokens, self._model_output_limits[model])

        models_api = getattr(client, "models", None)
        get_fn = getattr(models_api, "get", None)
        if callable(get_fn):
            try:
                info = get_fn(model=model)
                limit = getattr(info, "output_token_limit", None)
                if isinstance(limit, int) and limit > 0:
                    self._model_output_limits[model] = limit
                    return min(requested_max_tokens, limit)
            except Exception:
                pass
        return requested_max_tokens

    def _call_sdk(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel] | None,
        temperature: float,
        max_output_tokens: int,
    ) -> Any:
        client = self._get_client()
        bounded_tokens = self._resolve_output_token_limit(client, model, max_output_tokens)
        config_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": temperature,
            "max_output_tokens": bounded_tokens,
        }
        if response_model is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_json_schema"] = response_model.model_json_schema()

        config = genai_types.GenerateContentConfig(**config_kwargs)
        return client.models.generate_content(
            model=model,
            contents=user_prompt,
            config=config,
        )

    def _compute_backoff(self, attempt: int, exc: Exception | None = None) -> float:
        if exc is not None:
            retry_after = _extract_retry_after_seconds(exc)
            if retry_after is not None:
                return retry_after
        base = min(15.0, self._retry_backoff_seconds * (2**attempt))
        jitter = random.uniform(0.0, max(0.01, self._retry_backoff_seconds * 0.5))
        return base + jitter

    async def _execute_with_resilience(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel] | None,
        parser: Callable[[str, str, str, int], TParsed],
        temperature: float,
        max_output_tokens: int | None,
    ) -> tuple[TParsed, str, AIUsageMetadata]:
        started = time.perf_counter()
        requested_tokens = max_output_tokens or self._max_output_tokens
        models_to_try = self._ordered_available_models()
        attempted_models: list[str] = []
        last_error: Exception | None = None

        for model_idx, active_model in enumerate(models_to_try):
            attempted_models.append(active_model)
            has_next_model = model_idx + 1 < len(models_to_try)
            per_model_retries = min(self._max_retries, 1) if has_next_model else self._max_retries
            current_max_tokens = requested_tokens
            attempt = 0
            token_escalated = False

            while True:
                try:
                    response = await anyio.to_thread.run_sync(
                        lambda m=active_model, tok=current_max_tokens: self._call_sdk(
                            model=m,
                            system_prompt=system_prompt,
                            user_prompt=user_prompt,
                            response_model=response_model,
                            temperature=temperature,
                            max_output_tokens=tok,
                        )
                    )
                    raw_text = str(getattr(response, "text", None) or "").strip()
                    finish_reason = _extract_finish_reason(response)
                    if not raw_text:
                        raise AIInvalidResponseError(
                            f"Model '{active_model}' returned an empty response body."
                        )

                    parsed = parser(raw_text, active_model, finish_reason, current_max_tokens)
                    usage_meta = getattr(response, "usage_metadata", None)
                    latency_ms = max(0, int((time.perf_counter() - started) * 1000))
                    usage = AIUsageMetadata(
                        provider=self.provider_name,
                        model=active_model,
                        latency_ms=latency_ms,
                        input_tokens=getattr(usage_meta, "prompt_token_count", None),
                        output_tokens=getattr(usage_meta, "candidates_token_count", None),
                        fallback_used=(active_model != self._model),
                        attempted_models=tuple(attempted_models),
                    )
                    return parsed, raw_text, usage
                except (AIConfigurationError, AIAuthenticationError):
                    raise
                except AIInvalidResponseError as exc:
                    last_error = exc
                    if "truncated at max_output_tokens" in exc.detail and not token_escalated:
                        model_cap = self._model_output_limits.get(active_model, 65536)
                        if current_max_tokens < model_cap:
                            current_max_tokens = min(model_cap, max(current_max_tokens * 2, 12288))
                            requested_tokens = max(requested_tokens, current_max_tokens)
                            token_escalated = True
                            continue
                    if has_next_model and attempt == 0 and self._max_retries > 0:
                        break
                    raise
                except genai_errors.APIError as exc:
                    kind, mapped = _classify_api_error(exc, active_model)
                    last_error = mapped
                    if kind == "permanent":
                        raise mapped from exc
                    if kind == "fallback":
                        self._mark_model_unhealthy(active_model)
                        if has_next_model:
                            break
                        raise mapped from exc
                    if kind == "timeout":
                        self._mark_model_unhealthy(active_model)
                        if has_next_model:
                            break
                        if attempt >= per_model_retries:
                            raise mapped from exc
                        attempt += 1
                        await asyncio.sleep(self._compute_backoff(attempt - 1, exc))
                        continue
                    if attempt < per_model_retries:
                        attempt += 1
                        await asyncio.sleep(self._compute_backoff(attempt - 1, exc))
                        continue
                    self._mark_model_unhealthy(active_model)
                    if has_next_model:
                        break
                    raise mapped from exc
                except Exception as exc:
                    if _is_timeout_exception(exc):
                        last_error = AITimeoutError(
                            f"Model '{active_model}' timed out after {self._effective_attempt_timeout_seconds()}s."
                        )
                        self._mark_model_unhealthy(active_model)
                        if has_next_model:
                            break
                        if attempt < per_model_retries:
                            attempt += 1
                            await asyncio.sleep(self._compute_backoff(attempt - 1))
                            continue
                        raise last_error from exc
                    raise AIProviderError(
                        f"Unexpected error communicating with Gemini API ({type(exc).__name__})."
                    ) from exc

        assert last_error is not None
        raise last_error

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> TextGenerationResult:
        def _parse_plain(raw_text: str, active_model: str, finish_reason: str, tok: int) -> str:
            if "MAX_TOKENS" in finish_reason and not raw_text.endswith((".", "!", "?", "`")):
                raise AIInvalidResponseError(
                    f"Output from '{active_model}' was truncated at max_output_tokens ({tok})."
                )
            return raw_text

        text, _raw, usage = await self._execute_with_resilience(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=None,
            parser=_parse_plain,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        return TextGenerationResult(text=text, usage=usage)

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult[TModel]:
        def _parse_model(
            raw_text: str, active_model: str, finish_reason: str, tok: int
        ) -> TModel:
            cleaned_json = _strip_json_fences(raw_text)
            try:
                return response_model.model_validate_json(cleaned_json)
            except ValidationError as exc:
                if "MAX_TOKENS" in finish_reason:
                    raise AIInvalidResponseError(
                        f"Output from '{active_model}' was truncated at max_output_tokens ({tok}) before completing valid JSON."
                    ) from exc
                raise AIInvalidResponseError(
                    f"AI response from '{active_model}' failed structured schema validation: "
                    f"{exc.error_count()} validation error(s)."
                ) from exc

        parsed, raw_text, usage = await self._execute_with_resilience(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=response_model,
            parser=_parse_model,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        return StructuredGenerationResult(parsed=parsed, raw_text=raw_text, usage=usage)
