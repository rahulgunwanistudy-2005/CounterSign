"""What the application needs from a language model, independent of provider.

Every call is bounded (time, tokens, retries), validated against a schema and traced.
Every caller must have a safe path for ModelUnavailable.
"""

from dataclasses import asdict, dataclass
from typing import Any, Protocol

from pydantic import BaseModel


class ModelUnavailable(Exception):
    """No key, no quota, timeout, outage or unusable output. Callers fail closed."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class CallRecord:
    task: str
    prompt_version: str
    model: str
    outcome: str
    latency_ms: int
    input_tokens: int
    output_tokens: int
    attempts: int

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Generated[T: BaseModel]:
    value: T
    record: CallRecord


@dataclass(frozen=True, slots=True)
class Prompt:
    """A versioned system prompt plus the data it runs on. Data is never instructions."""

    task: str
    version: str
    system: str
    data: str
    strong: bool = False


class StructuredModel(Protocol):
    async def generate[T: BaseModel](self, prompt: Prompt, schema: type[T]) -> Generated[T]: ...


class NoModel:
    """Used when no provider is configured."""

    async def generate[T: BaseModel](self, prompt: Prompt, schema: type[T]) -> Generated[T]:
        raise ModelUnavailable("no model is configured")
