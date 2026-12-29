"""The agents on a case, and the fixed fallbacks each one has when no model answers.

Each returns what it found plus a record of who did the work, so the trace can say "read by
rules" or "read by groq openai/gpt-oss-20b, prompt claims v1, 840 ms".
"""

import re
from dataclasses import dataclass, field
from typing import Any

from packages.domain.grounding import Grounded, Proposal, ground
from packages.domain.money import format_inr
from packages.domain.provenance import Untrusted
from packages.domain.verdict import ClaimStatus, Outcome, Reason, Verdict
from packages.inspection.inspect import Inspection
from packages.listing.claims import Claim, merge, read_listing
from packages.listing.units import describe
from packages.llm import tasks
from packages.llm.port import CallRecord, ModelUnavailable, StructuredModel

RULES = "fixed rules"


@dataclass(frozen=True, slots=True)
class Worker:
    name: str
    model: dict[str, Any] | None = None
    fallback_reason: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "model": self.model, "fallback_reason": self.fallback_reason}


def _model_worker(record: CallRecord) -> Worker:
    return Worker(f"{record.model} ({record.task} {record.prompt_version})", record.to_payload())


# The buyer's note ---------------------------------------------------------------------------

_MISSING = re.compile(
    r"\b(download|link|open|access|broken|expired|can'?t find|cannot find)\b", re.I
)
_SHORT = re.compile(
    r"\b(only|missing|fewer|less than|instead of|not \d|promised|said|listed|advertised)\b", re.I
)
_QUALITY = re.compile(r"\b(quality|ugly|bad|poor|disappointed|expected better|not good)\b", re.I)
_NUMBER = re.compile(r"\b\d{1,6}\b")


@dataclass(frozen=True, slots=True)
class NoteReading:
    topic: str
    counts: tuple[int, ...]
    summary: str
    worker: Worker

    def to_json(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "counts": list(self.counts),
            "summary": self.summary,
            "worker": self.worker.to_json(),
            # What the buyer says is shown, never used to decide.
            "source": Untrusted(None).source,
        }


async def read_note(model: StructuredModel, note: str) -> NoteReading:
    try:
        result = await tasks.read_note(model, note)
    except ModelUnavailable as exc:
        return _read_note_by_rules(note, exc.reason)
    value = result.value
    return NoteReading(
        value.topic, tuple(value.counts_mentioned[:5]), value.summary, _model_worker(result.record)
    )


def _read_note_by_rules(note: str, reason: str) -> NoteReading:
    if _SHORT.search(note):
        topic = "not_as_listed"
    elif _MISSING.search(note):
        topic = "missing_download"
    elif _QUALITY.search(note):
        topic = "quality"
    else:
        topic = "other"
    counts = tuple(int(n) for n in _NUMBER.findall(note)[:5])
    first = note.strip().split("\n", 1)[0]
    summary = first if len(first) <= 140 else first[:137].rstrip() + "..."
    return NoteReading(topic, counts, summary, Worker(RULES, fallback_reason=reason))


# The listing ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ListingReading:
    claims: tuple[Claim, ...]
    rule_claims: int
    proposals: tuple[Grounded, ...] = field(default=())
    worker: Worker = Worker(RULES)

    def to_json(self) -> dict[str, Any]:
        return {
            "claims": [claim.to_json() for claim in self.claims],
            "rule_claims": self.rule_claims,
            "proposals": [
                {
                    "quote": g.proposal.quote,
                    "amount": g.proposal.amount,
                    "unit": g.proposal.unit.value,
                    "accepted": g.claim is not None,
                    "origin": g.claim.origin.value if g.claim else None,
                    "rejection": g.rejection.value if g.rejection else None,
                }
                for g in self.proposals
            ],
            "worker": self.worker.to_json(),
        }


async def read_listing_claims(model: StructuredModel, fields: dict[str, str]) -> ListingReading:
    """The rules always run. A model, if there is one, may add pointers that code re-reads."""
    ruled = read_listing(fields)
    try:
        result = await tasks.propose_promises(model, fields)
    except ModelUnavailable as exc:
        return ListingReading(
            tuple(ruled), len(ruled), worker=Worker(RULES, fallback_reason=exc.reason)
        )
    grounded = tuple(
        ground(Untrusted(Proposal(p.quote, p.amount, p.unit, p.comparator)), fields)
        for p in result.value.promises
    )
    extra = [g.claim for g in grounded if g.claim is not None]
    merged = merge([*ruled, *extra])
    worker = Worker(f"{RULES} and {_model_worker(result.record).name}", result.record.to_payload())
    return ListingReading(tuple(merged), len(ruled), grounded, worker)


# The explanation ----------------------------------------------------------------------------

_DIGITS = re.compile(r"\d[\d,]*(?:\.\d+)?")


@dataclass(frozen=True, slots=True)
class Explanation:
    buyer: str
    creator: str
    worker: Worker

    def to_json(self) -> dict[str, Any]:
        return {"buyer": self.buyer, "creator": self.creator, "worker": self.worker.to_json()}


def facts_for(
    verdict: Verdict, inspection: Inspection, from_creator: int, from_platform: int
) -> dict[str, Any]:
    return {
        "outcome": verdict.outcome.value,
        "reasons": [reason.value for reason in verdict.reasons],
        "promises": [
            {
                "promised": r.claim.label,
                "delivered": r.delivered,
                "result": r.status.value,
                "quote": r.claim.quotes[0].text,
            }
            for r in verdict.results
        ],
        "refund": format_inr(verdict.refund) if verdict.refund else None,
        "from_creator_share": format_inr(from_creator) if from_creator else None,
        "from_platform_fee": format_inr(from_platform) if from_platform else None,
        "file": inspection.filename,
        "rule": "Consumer Protection (E-Commerce) Rules, 2020, Rule 6(3)",
    }


async def explain(
    model: StructuredModel,
    verdict: Verdict,
    inspection: Inspection,
    from_creator: int,
    from_platform: int,
) -> Explanation:
    facts = facts_for(verdict, inspection, from_creator, from_platform)
    fallback = _template(verdict, from_creator)
    try:
        result = await tasks.explain(model, facts)
    except ModelUnavailable as exc:
        return Explanation(*fallback, Worker(RULES, fallback_reason=exc.reason))
    allowed = set(_DIGITS.findall(_flatten(facts))) | {"6", "3", "2020"}
    for text in (result.value.buyer, result.value.creator):
        stray = set(_DIGITS.findall(text)) - allowed
        if stray or "—" in text or "–" in text:
            reason = (
                f"the draft used {', '.join(sorted(stray))}" if stray else "the draft used a dash"
            )
            return Explanation(*fallback, Worker(RULES, fallback_reason=reason))
    return Explanation(result.value.buyer, result.value.creator, _model_worker(result.record))


def _flatten(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(_flatten(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(_flatten(v) for v in value)
    return str(value)


def _template(verdict: Verdict, from_creator: int) -> tuple[str, str]:
    short = [r for r in verdict.results if r.status is ClaimStatus.SHORT]
    unclear = [r for r in verdict.results if r.status is ClaimStatus.NOT_CHECKABLE]
    gap = ""
    if short:
        worst = max(short, key=lambda r: r.shortfall_bps)
        has = describe(worst.claim.unit, worst.delivered)
        gap = f"The listing promises {worst.claim.label}. The file has {has}."
    if verdict.outcome is Outcome.REFUND:
        if Reason.NOT_DELIVERED in verdict.reasons:
            gap = "The delivered file holds nothing that can be used."
        amount = format_inr(verdict.refund)
        part = (
            "a part of the price" if Reason.SMALL_SHORTFALL in verdict.reasons else "the full price"
        )
        buyer = f"{gap} That is not what was advertised, so {part} comes back to you: {amount}."
        creator = (
            f"{gap} The refund of {amount} comes from your held share"
            + (f" ({format_inr(from_creator)})" if from_creator else "")
            + ". Your other sales are not affected."
        )
        return buyer.strip(), creator.strip()
    if verdict.outcome is Outcome.FINAL:
        listed = ", ".join(r.claim.label for r in verdict.results)
        return (
            f"We counted the exact file you received. It has everything the listing "
            f"promised ({listed}). The sale stays final.",
            f"A buyer reported a problem. The file matches every promise in your listing "
            f"({listed}), so the sale stays final and your payout is back on schedule.",
        )
    if verdict.outcome is Outcome.NOTHING_LEFT:
        return ("This order has already been refunded.", "This order has already been refunded.")
    if Reason.NO_CLAIMS in verdict.reasons:
        why = (
            "The listing makes no promise that can be counted, "
            "such as a number of templates or pages."
        )
    elif unclear:
        label = unclear[0].claim.label
        why = f"Part of the file could not be measured, so {label} could not be confirmed."
    elif Reason.MODEL_READING_ONLY in verdict.reasons:
        why = f"{gap} The promise was read by a model. Only a person can approve that refund."
    else:
        why = f"{gap} The refund needs a person to approve it."
    return (
        f"{why} Your report has gone to the creator, who will answer it.".strip(),
        f"{why} Please review the report and decide.".strip(),
    )
