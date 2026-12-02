"""The three model tasks: their prompts, inputs and validated outputs."""

import json
from collections.abc import Sequence
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from packages.domain.disputes import DisputeReason
from packages.domain.refunds import Intent
from packages.evidence.facts import Fact
from packages.evidence.playbooks import PLAYBOOKS, Item
from packages.llm.port import Generated, Prompt, StructuredModel

_PROMPTS = Path(__file__).parent / "prompts"


class _Output(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlanItem(_Output):
    item: Item
    why: str = Field(max_length=300)


class Plan(_Output):
    ranked: list[PlanItem] = Field(max_length=20)
    gaps: list[PlanItem] = Field(max_length=20)


class Narrative(_Output):
    text: str = Field(max_length=6000)


class Extraction(_Output):
    intent: Intent
    order_ref: str | None = Field(default=None, max_length=100)
    claimed_issue: str | None = Field(default=None, max_length=300)
    requested_amount: int | None = None


@cache
def load_prompt(name: str) -> str:
    return (_PROMPTS / f"{name}.md").read_text()


def _prompt(name: str, data: Any, *, strong: bool = False) -> Prompt:
    task, version = name.split(".")
    return Prompt(task, version, load_prompt(name), json.dumps(data), strong)


async def plan(
    model: StructuredModel,
    reason: DisputeReason,
    supported: Sequence[Item],
    missing: Sequence[Item],
) -> Generated[Plan]:
    data = {
        "reason": reason,
        "claim": PLAYBOOKS[reason].claim_to_answer,
        "supported": supported,
        "unsupported": missing,
    }
    return await model.generate(_prompt("plan.v1", data), Plan)


async def draft_narrative(
    model: StructuredModel, reason: DisputeReason, facts: Sequence[Fact]
) -> Generated[Narrative]:
    data = {
        "reason": reason,
        "claim": PLAYBOOKS[reason].claim_to_answer,
        "facts": [
            {"seq": fact.seq, "kind": fact.kind, "at": fact.at, "data": fact.data} for fact in facts
        ],
    }
    return await model.generate(_prompt("narrative.v1", data, strong=True), Narrative)


async def extract(model: StructuredModel, message: str) -> Generated[Extraction]:
    return await model.generate(_prompt("extract.v1", {"message": message}), Extraction)
