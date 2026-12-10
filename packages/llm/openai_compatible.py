"""Any provider that speaks the OpenAI chat completions API: Groq, OpenRouter, Mistral, Ollama.

JSON mode is the one structured output feature they all share, so the schema goes in the system
message and the reply is validated here like any other.
"""

import json
from typing import Any

import httpx
from pydantic import BaseModel

from packages.llm.bounded import BoundedModel, ProviderError, Reply
from packages.llm.budget import RequestBudget
from packages.llm.port import Prompt
from packages.llm.providers import Endpoint
from packages.settings import Settings


class OpenAICompatibleModel(BoundedModel):
    def __init__(self, settings: Settings, endpoint: Endpoint, budget: RequestBudget) -> None:
        super().__init__(settings, endpoint, budget)
        key = settings.llm_api_key
        self._client = httpx.AsyncClient(
            base_url=endpoint.base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=settings.llm_timeout_seconds,
        )

    async def _send(self, model: str, prompt: Prompt, schema: type[BaseModel]) -> Reply:
        schema_text = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        response = await self._client.post(
            "/chat/completions",
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": f"{prompt.system}\n\nReply with one JSON object and nothing "
                        f"else. It must match this JSON Schema: {schema_text}",
                    },
                    {"role": "user", "content": prompt.data},
                ],
                "response_format": {"type": "json_object"},
                "max_tokens": self._settings.llm_max_output_tokens,
                "temperature": 0,
            },
        )
        if response.is_error:
            raise ProviderError(response.status_code)
        body = _json(response)
        usage = body.get("usage") or {}
        return Reply(
            _unfence(_content(body)),
            usage.get("prompt_tokens") or 0,
            usage.get("completion_tokens") or 0,
        )


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _content(body: dict[str, Any]) -> str:
    try:
        return body["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return ""


def _unfence(text: str) -> str:
    """Some models wrap JSON in a Markdown code fence even in JSON mode."""
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].removeprefix("json").strip()
    return text
