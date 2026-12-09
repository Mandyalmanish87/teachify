"""Provider-independent interface for text, contextual, and structured AI generation."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel

TModel = TypeVar("TModel", bound=BaseModel)


@dataclass(frozen=True)
class AIUsageMetadata:
    """Execution telemetry returned by an AI provider call."""

    provider: str
    model: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    fallback_used: bool = False
    attempted_models: tuple[str, ...] = ()


@dataclass(frozen=True)
class AIProviderStatus:
    """Non-secret configuration and runtime availability report for an AI provider."""

    provider: str
    primary_model: str
    fallback_models: tuple[str, ...] = ()
    configured: bool = False
    available: bool = False
    status_message: str = ""
    timeout_seconds: int = 60
    cooling_down_models: tuple[str, ...] = ()


@dataclass(frozen=True)
class TextGenerationResult:
    """Plain-text response returned by an AIProvider."""

    text: str
    usage: AIUsageMetadata


@dataclass(frozen=True)
class StructuredGenerationResult(Generic[TModel]):
    """Validated structured response returned by an AIProvider."""

    parsed: TModel
    raw_text: str
    usage: AIUsageMetadata


class AIProvider(ABC):
    """Abstract interface decoupling business logic from concrete LLM SDKs."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Short identifier for this AI provider (e.g., 'gemini')."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Primary configured model identifier used by this provider."""

    @property
    def candidate_models(self) -> list[str]:
        """Ordered model list tried by this provider."""
        return [self.model_name]

    def get_status(self) -> AIProviderStatus:
        """Report provider configuration & availability without exposing secrets."""
        return AIProviderStatus(
            provider=self.provider_name,
            primary_model=self.model_name,
            fallback_models=tuple(self.candidate_models[1:]),
            configured=True,
            available=True,
            status_message="AI provider configured.",
        )

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> TextGenerationResult:
        """Optional plain-text generation implemented via concrete provider."""
        raise NotImplementedError(
            f"Provider '{self.provider_name}' does not implement plain-text generation."
        )

    async def generate_contextual_response(
        self,
        *,
        system_prompt: str,
        context_block: str,
        user_question: str,
        response_model: type[TModel],
        conversation_history: Sequence[tuple[str, str]] = (),
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult[TModel]:
        """Generate a structured response grounded in explicit retrieved document context."""
        history_section = ""
        if conversation_history:
            formatted = "\n".join(
                f"- {role.upper()}: {text}" for role, text in conversation_history
            )
            history_section = f"\n\nRECENT_CONVERSATION_CONTEXT:\n{formatted}"

        composed_prompt = (
            f"{context_block}{history_section}\n\n"
            f"STUDENT_QUESTION_OR_GOAL:\n{user_question}"
        )
        return await self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=composed_prompt,
            response_model=response_model,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

    @abstractmethod
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult[TModel]:
        """Generate and validate a Pydantic-structured response from prompts."""
