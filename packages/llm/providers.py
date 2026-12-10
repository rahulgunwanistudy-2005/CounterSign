"""Which model provider to call, from the settings.

One key is enough: the provider is read from the key's prefix when it has one. The presets name
providers with a free tier. Any other service that speaks the OpenAI chat API works through a
base URL and two model names.
"""

from dataclasses import dataclass, replace

from packages.settings import Settings


@dataclass(frozen=True, slots=True)
class Endpoint:
    provider: str
    # Empty means Google's own API. Anything else is an OpenAI-compatible base URL.
    base_url: str
    fast: str
    strong: str

    def describe(self) -> str:
        models = self.fast if self.fast == self.strong else f"{self.fast} and {self.strong}"
        return f"{self.provider} ({models})"


PRESETS = {
    "gemini": Endpoint("gemini", "", "gemini-3.8-flash", "gemini-4-argon"),
    "groq": Endpoint(
        "groq", "https://api.groq.com/openai/v1", "openai/gpt-oss-20b", "openai/gpt-oss-120b"
    ),
    "openrouter": Endpoint(
        "openrouter", "https://openrouter.ai/api/v1", "openrouter/free", "openrouter/free"
    ),
    "mistral": Endpoint(
        "mistral", "https://api.mistral.ai/v1", "mistral-small-latest", "mistral-medium-latest"
    ),
}
_KEY_PREFIXES = {"AIza": "gemini", "gsk_": "groq", "sk-or-": "openrouter"}


def choose(settings: Settings) -> Endpoint | None:
    """None when no model is configured. Raises ValueError when the choice is incomplete."""
    key, base_url = settings.llm_api_key, settings.llm_base_url
    name = settings.llm_provider or next(
        (provider for prefix, provider in _KEY_PREFIXES.items() if key.startswith(prefix)), ""
    )
    if not name:
        if base_url:
            name = "custom"
        elif key:
            raise ValueError(
                "set COUNTERSIGN_LLM_PROVIDER to one of "
                f"{', '.join(PRESETS)}, or set COUNTERSIGN_LLM_BASE_URL"
            )
        else:
            return None
    preset = PRESETS.get(name, Endpoint(name, "", "", ""))
    fast = settings.llm_fast_model or preset.fast
    endpoint = replace(
        preset,
        base_url=base_url or preset.base_url,
        fast=fast,
        strong=settings.llm_strong_model or preset.strong or fast,
    )
    if name not in PRESETS and not endpoint.base_url:
        raise ValueError(f"set COUNTERSIGN_LLM_BASE_URL for the {name} provider")
    if not endpoint.fast:
        raise ValueError(f"set COUNTERSIGN_LLM_FAST_MODEL for the {name} provider")
    if not key and name in PRESETS:
        raise ValueError(f"set LLM_API_KEY for the {name} provider")
    return endpoint
