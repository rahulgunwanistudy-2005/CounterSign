"""The rules every model call follows, whoever the provider is.

A call spends from the request budget, has a deadline, is retried once on a passing failure,
must match its schema and is traced. Any other outcome is ModelUnavailable.
"""

import asyncio
import logging
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx
from opentelemetry import trace
from pydantic import BaseModel, ValidationError

from packages.llm.budget import RequestBudget
from packages.llm.port import CallRecord, Generated, ModelUnavailable, Prompt
from packages.llm.providers import Endpoint
from packages.settings import Settings

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

MAX_ATTEMPTS = 2
_RETRYABLE = {429, 500, 502, 503, 504}


@dataclass(frozen=True, slots=True)
class Reply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class ProviderError(Exception):
    """The provider answered with an HTTP error status."""

    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


class BoundedModel(ABC):
    def __init__(self, settings: Settings, endpoint: Endpoint, budget: RequestBudget) -> None:
        self._settings = settings
        self._endpoint = endpoint
        self._budget = budget

    @property
    def name(self) -> str:
        return self._endpoint.describe()

    @abstractmethod
    async def _send(self, model: str, prompt: Prompt, schema: type[BaseModel]) -> Reply:
        """One request to the provider. Raises ProviderError or httpx.HTTPError."""

    async def generate[T: BaseModel](self, prompt: Prompt, schema: type[T]) -> Generated[T]:
        model = self._endpoint.strong if prompt.strong else self._endpoint.fast
        started = time.monotonic()
        usage = {"input": 0, "output": 0}

        def record(outcome: str, attempts: int) -> CallRecord:
            return CallRecord(
                task=prompt.task,
                prompt_version=prompt.version,
                model=model,
                outcome=outcome,
                latency_ms=int((time.monotonic() - started) * 1000),
                input_tokens=usage["input"],
                output_tokens=usage["output"],
                attempts=attempts,
            )

        with tracer.start_as_current_span(f"llm.{prompt.task}") as span:
            span.set_attributes({"llm.model": model, "llm.prompt_version": prompt.version})
            reason = "failed"
            for attempt in range(1, MAX_ATTEMPTS + 1):
                if not self._budget.try_spend():
                    reason = "request budget spent"
                    break
                try:
                    async with asyncio.timeout(self._settings.llm_timeout_seconds):
                        reply = await self._send(model, prompt, schema)
                    usage["input"] += reply.input_tokens
                    usage["output"] += reply.output_tokens
                    value = schema.model_validate_json(reply.text)
                    span.set_attributes(
                        {"llm.input_tokens": usage["input"], "llm.output_tokens": usage["output"]}
                    )
                    return Generated(value, record("ok", attempt))
                except TimeoutError:
                    reason = "timed out"
                    break
                except ValidationError:
                    reason = "output did not match the schema"
                except ProviderError as exc:
                    reason = (
                        "quota exhausted" if exc.status == 429 else f"provider error {exc.status}"
                    )
                    if exc.status not in _RETRYABLE:
                        break
                    await asyncio.sleep(random.uniform(0.5, 2**attempt))  # noqa: S311
                except httpx.HTTPError as exc:
                    reason = f"network error {type(exc).__name__}"
            span.set_attribute("llm.failure", reason)
            logger.warning("model call failed task=%s reason=%s", prompt.task, reason)
            raise ModelUnavailable(reason)
