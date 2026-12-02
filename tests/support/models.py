"""Fake language models with fixed behaviour."""

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from packages.llm.port import CallRecord, Generated, ModelUnavailable, Prompt


@dataclass
class ScriptedModel:
    """Answers by task name. A missing task behaves like an outage."""

    answers: dict[str, dict[str, Any]]
    prompts: list[Prompt] = field(default_factory=list)

    async def generate[T: BaseModel](self, prompt: Prompt, schema: type[T]) -> Generated[T]:
        self.prompts.append(prompt)
        if prompt.task not in self.answers:
            raise ModelUnavailable("timeout")
        return Generated(
            schema.model_validate(self.answers[prompt.task]),
            CallRecord(prompt.task, prompt.version, "scripted", "ok", 1, 1, 1, 1),
        )
