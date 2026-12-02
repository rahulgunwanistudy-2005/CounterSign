"""Gemini adapter using structured output."""

import asyncio
import logging
import random
import time

import httpx
from google import genai
from google.genai import errors, types
from opentelemetry import trace
from pydantic import BaseModel, ValidationError

from packages.llm.budget import RequestBudget
from packages.llm.port import CallRecord, Generated, ModelUnavailable, Prompt
from packages.settings import Settings

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

MAX_ATTEMPTS = 2
_RETRYABLE = {429, 500, 502, 503, 504}


class GeminiModel:
    def __init__(self, settings: Settings, budget: RequestBudget) -> None:
        self._client = genai.Client(api_key=settings.gemini_api_key)
        self._settings = settings
        self._budget = budget

    async def generate[T: BaseModel](self, prompt: Prompt, schema: type[T]) -> Generated[T]:
        settings = self._settings
        model = settings.gemini_strong_model if prompt.strong else settings.gemini_fast_model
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
                    async with asyncio.timeout(settings.llm_timeout_seconds):
                        response = await self._client.aio.models.generate_content(
                            model=model,
                            contents=prompt.data,
                            config=types.GenerateContentConfig(
                                system_instruction=prompt.system,
                                response_mime_type="application/json",
                                response_json_schema=schema.model_json_schema(),
                                max_output_tokens=settings.llm_max_output_tokens,
                                temperature=0,
                            ),
                        )
                    if response.usage_metadata:
                        usage["input"] += response.usage_metadata.prompt_token_count or 0
                        usage["output"] += response.usage_metadata.candidates_token_count or 0
                    value = schema.model_validate_json(response.text or "")
                    result = Generated(value, record("ok", attempt))
                    span.set_attributes(
                        {"llm.input_tokens": usage["input"], "llm.output_tokens": usage["output"]}
                    )
                    return result
                except TimeoutError:
                    reason = "timed out"
                    break
                except ValidationError:
                    reason = "output did not match the schema"
                except errors.APIError as exc:
                    reason = "quota exhausted" if exc.code == 429 else f"provider error {exc.code}"
                    if exc.code not in _RETRYABLE:
                        break
                    await asyncio.sleep(random.uniform(0.5, 2**attempt))  # noqa: S311
                except httpx.HTTPError as exc:
                    reason = f"network error {type(exc).__name__}"
            span.set_attribute("llm.failure", reason)
            logger.warning("model call failed task=%s reason=%s", prompt.task, reason)
            raise ModelUnavailable(reason)
