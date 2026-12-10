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
    AIInvalidModelError,
    AIInvalidResponseError,
    AIQuotaExceededError,
    AITimeoutError,
)
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult
from app.providers.gemini import GeminiProvider, _extract_retry_after_seconds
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
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult:
        raise NotImplementedError


def test_registry_resolves_gemini_and_allows_custom_provider():
    assert "gemini" in list_registered_providers()
    provider = create_ai_provider(Settings(gemini_api_key="test-key", gemini_model="gemini-3.7-flash"))
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.7-flash"

    register_ai_provider("dummy", lambda _settings: _DummyProvider())
    custom = create_ai_provider(Settings(ai_provider="dummy"))
    assert custom.provider_name == "dummy"

    with pytest.raises(AIConfigurationError):
        create_ai_provider(Settings(ai_provider="unknown-provider"))


@pytest.mark.anyio
async def test_gemini_provider_missing_api_key_raises_config_error():
    provider = GeminiProvider(api_key="", model="gemini-3.7-flash")
    with pytest.raises(AIConfigurationError):
        await provider.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )


@pytest.mark.anyio
async def test_gemini_provider_parses_structured_json_and_clamps_output_tokens():
    observed_configs = []

    def fake_client():
        def generate_content(**kwargs):
            observed_configs.append(kwargs["config"])
            return SimpleNamespace(
                text='{"topic": "Linear Independence", "score": 9}',
                usage_metadata=SimpleNamespace(prompt_token_count=120, candidates_token_count=45),
                candidates=[SimpleNamespace(finish_reason="STOP")],
            )

        def get_model(*, model):
            return SimpleNamespace(output_token_limit=4096)

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content, get=get_model))

    provider = GeminiProvider(
        api_key="unused-because-factory",
        model="gemini-3.7-flash",
        max_output_tokens=8192,
        client_factory=fake_client,
    )
    result = await provider.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        response_model=_SampleSchema,
    )

    assert result.parsed == _SampleSchema(topic="Linear Independence", score=9)
    assert result.usage.provider == "gemini"
    assert result.usage.model == "gemini-3.7-flash"
    assert result.usage.fallback_used is False
    assert result.usage.input_tokens == 120
    assert result.usage.output_tokens == 45
    assert observed_configs[0].max_output_tokens == 4096


@pytest.mark.anyio
async def test_gemini_provider_rejects_malformed_json_missing_fields_and_truncation():
    def bad_json_client():
        return SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kw: SimpleNamespace(text="{not valid json", usage_metadata=None)
            )
        )

    provider_bad_json = GeminiProvider(
        api_key="key",
        model="gemini-3.7-flash",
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
        model="gemini-3.7-flash",
        max_retries=0,
        client_factory=missing_field_client,
    )
    with pytest.raises(AIInvalidResponseError):
        await provider_missing.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )

    def truncated_client():
        return SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kw: SimpleNamespace(
                    text='{"topic": "Cut off',
                    usage_metadata=None,
                    candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")],
                )
            )
        )

    provider_trunc = GeminiProvider(
        api_key="key",
        model="gemini-3.7-flash",
        max_retries=0,
        client_factory=truncated_client,
    )
    with pytest.raises(AIInvalidResponseError, match="truncated"):
        await provider_trunc.generate_structured(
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
        model="gemini-3.7-flash",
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
    assert calls["auth"] == 1

    def quota_client():
        def generate_content(**_kw):
            calls["quota"] += 1
            if calls["quota"] < 2:
                raise genai_errors.ClientError(429, {"error": {"message": "RESOURCE_EXHAUSTED"}})
            return SimpleNamespace(text='{"topic": "Recovered", "score": 8}', usage_metadata=None)

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    quota_provider = GeminiProvider(
        api_key="key",
        model="gemini-3.7-flash",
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
        model="gemini-3.7-flash",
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
        model="gemini-3.7-flash",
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
async def test_gemini_provider_falls_back_on_overload_timeout_and_invalid_model():
    attempted: list[str] = []

    def fallback_client():
        def generate_content(*, model, **_kw):
            attempted.append(model)
            if model == "gemini-3.7-flash":
                raise genai_errors.ServerError(503, {"error": {"message": "high demand"}})
            if model == "gemini-3.8-flash":
                raise genai_errors.ServerError(504, {"error": {"message": "DEADLINE_EXCEEDED"}})
            if model == "gemini-missing":
                raise genai_errors.ClientError(404, {"error": {"message": "model not found"}})
            return SimpleNamespace(
                text='{"topic": "BJT Biasing", "score": 10}',
                usage_metadata=SimpleNamespace(prompt_token_count=50, candidates_token_count=20),
            )

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    provider = GeminiProvider(
        api_key="key",
        model="gemini-3.7-flash",
        fallback_models=["gemini-3.8-flash", "gemini-missing", "gemini-3.1-flash-lite"],
        max_retries=1,
        retry_backoff_seconds=0.005,
        client_factory=fallback_client,
    )
    result = await provider.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        response_model=_SampleSchema,
    )

    assert result.usage.model == "gemini-3.1-flash-lite"
    assert result.usage.fallback_used is True
    assert "gemini-3.7-flash" in result.usage.attempted_models
    assert "gemini-3.1-flash-lite" in result.usage.attempted_models
    # 504 timeout & 404 invalid model advance immediately without wasting retries on dead models
    assert attempted.count("gemini-3.8-flash") == 1
    assert attempted.count("gemini-missing") == 1

    # Cooldown prioritizes healthy fallback model on immediate subsequent calls
    second = await provider.generate_structured(
        system_prompt="sys",
        user_prompt="usr2",
        response_model=_SampleSchema,
    )
    assert second.usage.model == "gemini-3.1-flash-lite"
    assert second.usage.attempted_models == ("gemini-3.1-flash-lite",)

    # If every configured model is 404 invalid, raise AIInvalidModelError
    def all_404_client():
        return SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kw: (_ for _ in ()).throw(
                    genai_errors.ClientError(404, {"error": {"message": "not found"}})
                )
            )
        )

    bad_model_provider = GeminiProvider(
        api_key="key",
        model="nonexistent-model",
        client_factory=all_404_client,
    )
    with pytest.raises(AIInvalidModelError):
        await bad_model_provider.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SampleSchema,
        )


def test_retry_after_header_parsing():
    err = SimpleNamespace(response=SimpleNamespace(headers={"Retry-After": "1.5"}))
    assert _extract_retry_after_seconds(err) == 1.5

    capped = SimpleNamespace(response=SimpleNamespace(headers={"retry-after": "120"}))
    assert _extract_retry_after_seconds(capped) == 30.0


@pytest.mark.anyio
async def test_gemini_provider_text_generation_and_non_secret_status():
    secret = "super-secret-api-key-should-never-leak"

    def fake_client():
        def generate_content(**kwargs):
            return SimpleNamespace(
                text="Voltage-divider biasing uses a base resistor divider to stabilize the Q-point.",
                usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=20),
                candidates=[SimpleNamespace(finish_reason="STOP")],
            )

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    provider = GeminiProvider(
        api_key=secret,
        model="gemini-3.7-flash",
        fallback_models=["gemini-3.1-flash-lite"],
        client_factory=fake_client,
    )
    status = provider.get_status()
    assert status.configured is True
    assert status.available is True
    assert status.primary_model == "gemini-3.7-flash"
    assert status.fallback_models == ("gemini-3.1-flash-lite",)
    assert secret not in str(status)

    result = await provider.generate_text(system_prompt="Be concise.", user_prompt="Explain biasing.")
    assert "Q-point" in result.text
    assert result.usage.provider == "gemini"
    assert result.usage.input_tokens == 90


@pytest.mark.anyio
async def test_gemini_provider_contextual_response_composes_history_and_context():
    captured_prompts = []

    def fake_client():
        def generate_content(**kwargs):
            captured_prompts.append(kwargs["contents"])
            return SimpleNamespace(
                text='{"topic": "Base Loop", "score": 8}',
                usage_metadata=SimpleNamespace(prompt_token_count=110, candidates_token_count=30),
                candidates=[SimpleNamespace(finish_reason="STOP")],
            )

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    provider = GeminiProvider(
        api_key="test-key",
        model="gemini-3.7-flash",
        client_factory=fake_client,
    )
    res = await provider.generate_contextual_response(
        system_prompt="Use PDF evidence.",
        context_block="--- [PAGE 17] --- Voltage divider bias.",
        user_question="What sets Vth?",
        response_model=_SampleSchema,
        conversation_history=[("user", "Reviewing Chapter 4"), ("assistant", "Focusing on Q-point.")],
    )
    assert res.parsed.topic == "Base Loop"
    assert "PAGE 17" in captured_prompts[0]
    assert "Reviewing Chapter 4" in captured_prompts[0]
    assert "What sets Vth?" in captured_prompts[0]


@pytest.mark.anyio
async def test_gemini_provider_escalates_max_output_tokens_even_after_transient_retry():
    calls: list[int] = []

    def fake_client():
        def generate_content(*, config, **_kw):
            tok = config.max_output_tokens
            calls.append(tok)
            if len(calls) == 1:
                raise genai_errors.ServerError(503, {"error": {"message": "temporarily overloaded"}})
            if len(calls) == 2:
                return SimpleNamespace(
                    text='{"topic": "Incomplete',
                    candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")],
                )
            return SimpleNamespace(
                text='{"topic": "Recovered After Token Escalation", "score": 9}',
                usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=40),
                candidates=[SimpleNamespace(finish_reason="STOP")],
            )

        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    provider = GeminiProvider(
        api_key="test-key",
        model="gemini-3.5-flash",
        fallback_models=[],
        max_retries=1,
        retry_backoff_seconds=0.005,
        client_factory=fake_client,
    )
    res = await provider.generate_structured(
        system_prompt="Return schema",
        user_prompt="Topic summary",
        response_model=_SampleSchema,
        max_output_tokens=6144,
    )
    assert res.parsed.topic == "Recovered After Token Escalation"
    assert calls[0] == 6144
    assert calls[1] == 6144
    assert calls[2] >= 12288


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
