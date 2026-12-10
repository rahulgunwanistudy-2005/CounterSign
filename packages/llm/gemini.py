"""Gemini through Google's own API, with native structured output."""

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from packages.llm.bounded import BoundedModel, ProviderError, Reply
from packages.llm.budget import RequestBudget
from packages.llm.port import Prompt
from packages.llm.providers import Endpoint
from packages.settings import Settings


class GeminiModel(BoundedModel):
    def __init__(self, settings: Settings, endpoint: Endpoint, budget: RequestBudget) -> None:
        super().__init__(settings, endpoint, budget)
        self._client = genai.Client(api_key=settings.llm_api_key)

    async def _send(self, model: str, prompt: Prompt, schema: type[BaseModel]) -> Reply:
        try:
            response = await self._client.aio.models.generate_content(
                model=model,
                contents=prompt.data,
                config=types.GenerateContentConfig(
                    system_instruction=prompt.system,
                    response_mime_type="application/json",
                    response_json_schema=schema.model_json_schema(),
                    max_output_tokens=self._settings.llm_max_output_tokens,
                    temperature=0,
                ),
            )
        except errors.APIError as exc:
            raise ProviderError(exc.code) from exc
        usage = response.usage_metadata
        return Reply(
            response.text or "",
            (usage and usage.prompt_token_count) or 0,
            (usage and usage.candidates_token_count) or 0,
        )
