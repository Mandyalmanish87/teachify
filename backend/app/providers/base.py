"""Provider-independent interface for structured AI generation."""

from abc import ABC, abstractmethod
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
