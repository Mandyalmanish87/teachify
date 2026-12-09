"""Unit and mocked-SDK tests for replaceable AIProvider registry and GeminiProvider."""

import os
from types import SimpleNamespace

from google.genai import errors as genai_errors
import pytest
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.exceptions import (
    AIAuthenticationError,
    AIConfigurationError,
    AIInvalidResponseError,
    AIQuotaExceededError,
    AITimeoutError,
)
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult
from app.providers.gemini import GeminiProvider
from app.providers.registry import create_ai_provider, list_registered_providers, register_ai_provider


class _SampleSchema(BaseModel):
    topic: str = Field(min_length=1)
    score: int = Field(ge=1, le=10)


class _DummyProvider(AIProvider):
    @property
    def provider_name(self) -> str:
        return "dummy"

    @property
    def model_name(self) -> str:
        return "dummy-1"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model,
        temperature: float = 0.2,
    ) -> StructuredGenerationResult:
        raise NotImplementedError


def test_registry_resolves_gemini_and_allows_custom_provider():
    assert "gemini" in list_registered_providers()
    provider = create_ai_provider(Settings(gemini_api_key="test-key", gemini_model="gemini-2.5-flash"))
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-2.5-flash"

    register_ai_provider("dummy", lambda _settings: _DummyProvider())
    custom = create_ai_provider(Settings(ai_provider="dummy"))
    assert custom.provider_name == "dummy"

    with pytest.raises(AIConfigurationError):
        create_ai_provider(Settings(ai_provider="unknown-provider"))


@pytest.mark.anyio
async def test_gemini_provider_missing_api_key_raises_config_error():
    provider = GeminiProvider(api_key="", model="gemini-2.5-flash")
    with pytest.raises(AIConfigurationError):
        await provider.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )


@pytest.mark.anyio
async def test_gemini_provider_parses_structured_json_and_usage():
    def fake_client():
        def generate_content(**_kwargs):
            return SimpleNamespace(
                text='{"topic": "Linear Independence", "score": 9}',
                usage_metadata=SimpleNamespace(prompt_token_count=120, candidates_token_count=45),
            )

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    provider = GeminiProvider(
        api_key="unused-because-factory",
        model="gemini-2.5-flash",
        client_factory=fake_client,
    )
    result = await provider.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        response_model=_SampleSchema,
    )

    assert result.parsed == _SampleSchema(topic="Linear Independence", score=9)
    assert result.usage.provider == "gemini"
    assert result.usage.model == "gemini-2.5-flash"
    assert result.usage.input_tokens == 120
    assert result.usage.output_tokens == 45


@pytest.mark.anyio
async def test_gemini_provider_rejects_malformed_json_and_missing_fields():
    def bad_json_client():
        return SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kw: SimpleNamespace(text="{not valid json", usage_metadata=None)
            )
        )

    provider_bad_json = GeminiProvider(
        api_key="key",
        model="gemini-2.5-flash",
        max_retries=0,
        client_factory=bad_json_client,
    )
    with pytest.raises(AIInvalidResponseError):
        await provider_bad_json.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )

    def missing_field_client():
        return SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kw: SimpleNamespace(text='{"topic": "Only Topic"}', usage_metadata=None)
            )
        )

    provider_missing = GeminiProvider(
        api_key="key",
        model="gemini-2.5-flash",
        max_retries=0,
        client_factory=missing_field_client,
    )
    with pytest.raises(AIInvalidResponseError):
        await provider_missing.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )


@pytest.mark.anyio
async def test_gemini_provider_handles_auth_error_quota_retry_and_timeout():
    calls = {"auth": 0, "quota": 0, "timeout": 0}

    def auth_error_client():
        def generate_content(**_kw):
            calls["auth"] += 1
            raise genai_errors.ClientError(401, {"error": {"message": "API_KEY_INVALID"}})

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    auth_provider = GeminiProvider(
        api_key="bad-key",
        model="gemini-2.5-flash",
        max_retries=2,
        retry_backoff_seconds=0.01,
        client_factory=auth_error_client,
    )
    with pytest.raises(AIAuthenticationError):
        await auth_provider.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )
    assert calls["auth"] == 1  # Auth failures are never retried.

    def quota_client():
        def generate_content(**_kw):
            calls["quota"] += 1
            if calls["quota"] < 2:
                raise genai_errors.ClientError(429, {"error": {"message": "RESOURCE_EXHAUSTED"}})
            return SimpleNamespace(text='{"topic": "Recovered", "score": 8}', usage_metadata=None)

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    quota_provider = GeminiProvider(
        api_key="key",
        model="gemini-2.5-flash",
        max_retries=2,
        retry_backoff_seconds=0.01,
        client_factory=quota_client,
    )
    res = await quota_provider.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        response_model=_SampleSchema,
    )
    assert calls["quota"] == 2
    assert res.parsed.topic == "Recovered"

    def always_quota_client():
        def generate_content(**_kw):
            raise genai_errors.ClientError(429, {"error": {"message": "RESOURCE_EXHAUSTED"}})

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    exhausted_provider = GeminiProvider(
        api_key="key",
        model="gemini-2.5-flash",
        max_retries=1,
        retry_backoff_seconds=0.01,
        client_factory=always_quota_client,
    )
    with pytest.raises(AIQuotaExceededError):
        await exhausted_provider.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )

    def timeout_client():
        def generate_content(**_kw):
            calls["timeout"] += 1
            raise TimeoutError("Read timed out")

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    timeout_provider = GeminiProvider(
        api_key="key",
        model="gemini-2.5-flash",
        max_retries=1,
        retry_backoff_seconds=0.01,
        client_factory=timeout_client,
    )
    with pytest.raises(AITimeoutError):
        await timeout_provider.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )
    assert calls["timeout"] == 2


@pytest.mark.anyio
@pytest.mark.skipif(
    os.getenv("RUN_LIVE_GEMINI_TESTS") != "1" or not os.getenv("GEMINI_API_KEY"),
    reason="Optional manual test: set GEMINI_API_KEY and RUN_LIVE_GEMINI_TESTS=1 to run live.",
)
async def test_optional_live_gemini_structured_call():
    settings = Settings()
    provider = create_ai_provider(settings)
    result = await provider.generate_structured(
        system_prompt="Return a concise JSON object matching the schema.",
        user_prompt="Topic: Pythagoras theorem, difficulty score 5 out of 10.",
        response_model=_SampleSchema,
    )
    assert isinstance(result.usage, AIUsageMetadata)
    assert result.parsed.topic
