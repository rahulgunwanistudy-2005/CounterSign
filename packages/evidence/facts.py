"""Facts are ledger entries in the shape the evidence code reads."""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from packages.domain.entries import SALE_FACTS, EntryKind


@dataclass(frozen=True, slots=True)
class Fact:
    seq: int
    kind: EntryKind
    at: str
    data: dict[str, Any]
    entry_hash: str

    @property
    def citation(self) -> str:
        return f"[E:{self.seq}]"

    @classmethod
    def from_entry(cls, payload_jcs: str, entry_hash: str) -> "Fact":
        payload = json.loads(payload_jcs)
        return cls(
            seq=payload["seq"],
            kind=EntryKind(payload["kind"]),
            at=payload["at"],
            data=payload["data"],
            entry_hash=entry_hash,
        )


def sale_facts(facts: Iterable[Fact]) -> list[Fact]:
    return [fact for fact in facts if fact.kind in SALE_FACTS]


def of_kind(facts: Iterable[Fact], kind: EntryKind) -> list[Fact]:
    return [fact for fact in facts if fact.kind == kind]
