"""The three model tasks: their prompts, inputs and validated outputs.

None of them can move money. The note reader only labels a case, the claim reader only points
at quotes that code re-reads, and the writer's text is checked number by number before use.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from packages.listing.claims import Comparator
from packages.listing.units import Unit
from packages.llm.port import Generated, Prompt, StructuredModel

_PROMPTS = Path(__file__).parent / "prompts"
MAX_NOTE = 2000
MAX_LISTING = 8000


class _Output(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoteReading(_Output):
    topic: Literal["missing_download", "not_as_listed", "quality", "other"]
    counts_mentioned: list[int] = Field(default_factory=list, max_length=5)
    summary: str = Field(max_length=140)


class ProposedPromise(_Output):
    quote: str = Field(max_length=200)
    amount: int = Field(ge=1, le=10_000_000)
    unit: Unit
    comparator: Comparator = Comparator.AT_LEAST


class ProposedPromises(_Output):
    promises: list[ProposedPromise] = Field(max_length=12)


class Explanation(_Output):
    buyer: str = Field(max_length=600)
    creator: str = Field(max_length=600)


@cache
def load_prompt(name: str) -> str:
    return (_PROMPTS / f"{name}.md").read_text()


def _prompt(name: str, data: Any, *, strong: bool = False) -> Prompt:
    task, version = name.split(".")
    return Prompt(task, version, load_prompt(name), json.dumps(data, ensure_ascii=False), strong)


async def read_note(model: StructuredModel, note: str) -> Generated[NoteReading]:
    return await model.generate(_prompt("note.v1", {"note": note[:MAX_NOTE]}), NoteReading)


async def propose_promises(
    model: StructuredModel, fields: dict[str, str]
) -> Generated[ProposedPromises]:
    data = {name: text[:MAX_LISTING] for name, text in fields.items()}
    return await model.generate(_prompt("claims.v1", {"listing": data}), ProposedPromises)


async def explain(model: StructuredModel, facts: dict[str, Any]) -> Generated[Explanation]:
    return await model.generate(_prompt("explain.v1", {"facts": facts}, strong=True), Explanation)
