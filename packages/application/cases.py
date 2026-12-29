"""A buyer's report, run as a small graph of agents on the durable queue.

    note    ─────────────────────────┐   reads the buyer's words (never used to decide)
    hold    ─────────────────────────┤   pauses the creator's payout
    listing ──┐                      │   reads the promises in the frozen listing
    inspect ──┴─▶ decide ─┬─▶ explain    counts the delivered bytes, applies the rule, writes
                          └─▶ settle     moves money or restores the payout

Each step is its own job. Reading the listing and inspecting the file run at the same time,
and the rule starts when both are done. A step saves its result, a signed ledger entry and its
timing in one transaction, then queues whatever it unblocks. A crashed step is retried by the
queue and picks up where it stopped; a finished step is never run twice.
"""

import asyncio
import hashlib
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, cast

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import agents, delivery, payouts, refunds, trusted_facts
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.domain import cases as states
from packages.domain.cases import Event, Remedy, Status
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.domain.money import fund_refund
from packages.domain.verdict import Outcome, Reason, Verdict, decide
from packages.inspection.inspect import Inspection, inspect
from packages.ledger.canonical import JsonValue, canonicalize, sha256_hex
from packages.listing.snapshot import Listing
from packages.storage.models import (
    Case,
    CaseStep,
    Creator,
    Delivery,
    Order,
    Payout,
    ProductVersion,
)
from packages.storage.outbox import enqueue

tracer = trace.get_tracer(__name__)

STEP_JOB = "case.step"
REFUND_JOB = "case.refund"
FIX_EXPIRY_JOB = "case.fix_expiry"
FIRST = ("note", "hold", "listing", "inspect")
NEEDS: dict[str, tuple[str, ...]] = {
    "decide": ("listing", "inspect"),
    "explain": ("decide",),
    "settle": ("decide",),
}
STEPS = (*FIRST, "decide", "explain", "settle")
TOPICS = {
    "not_as_listed": "a file that does not match the listing",
    "missing_download": "a missing or broken download",
    "quality": "a complaint about quality",
    "other": "something else",
}
MAX_NOTE = 2000
INSPECT_SECONDS = 60


class CaseError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(slots=True)
class StepResult:
    summary: str
    detail: dict[str, Any] = field(default_factory=dict)
    entry: tuple[EntryKind, dict[str, Any]] | None = None
    apply: Callable[[AsyncSession, Case], Awaitable[None]] | None = None


# Opening --------------------------------------------------------------------------------------


async def open_case(app: App, order_id: str, note: str, remedy: Remedy) -> Case:
    note = note.strip()[:MAX_NOTE]
    now = app.now()
    span = trace.get_current_span().get_span_context()
    try:
        async with app.sessions.begin() as db:
            order = await payouts.lock_order(db, order_id)
            if order is None or order.paid_at is None:
                raise CaseError(404, "No paid order for this link")
            if order.refunded >= order.amount:
                raise CaseError(409, "This order has already been refunded in full")
            if await payouts.has_open_case(db, order_id):
                raise CaseError(409, "A report on this order is already being checked")
            current = await _current_delivery(db, order_id)
            case = Case(
                id=new_id("cas"),
                order_id=order_id,
                creator_id=order.creator_id,
                status=Status.CHECKING.value,
                remedy=remedy.value,
                note=note,
                note_reading=None,
                claims=None,
                inspection=None,
                verdict=None,
                explanation=None,
                outcome=None,
                refund=0,
                fix_due=None,
                creator_note=None,
                trace_id=f"{span.trace_id:032x}" if span.is_valid else order.trace_id,
                opened_at=now,
                decided_at=None,
                closed_at=None,
            )
            db.add(case)
            for step in STEPS:
                status = "queued" if step in FIRST else "waiting"
                db.add(CaseStep(case_id=case.id, step=step, status=status, attempts=0))
            await db.flush()
            await record(
                db,
                app,
                creator_id=order.creator_id,
                order_id=order_id,
                case_id=case.id,
                kind=EntryKind.CASE_OPENED,
                data={
                    "note_hash": sha256_hex(note.encode()),
                    "remedy": remedy.value,
                    "delivery": current.id,
                    "file_sha256": current.sha256,
                    "listing_hash": order.listing_hash,
                },
            )
            for step in FIRST:
                await _enqueue_step(db, case.id, step, now)
    except IntegrityError as exc:
        raise CaseError(409, "A report on this order is already being checked") from exc
    return case


async def _enqueue_step(db: AsyncSession, case_id: str, step: str, at: datetime) -> None:
    await enqueue(
        db, STEP_JOB, {"case_id": case_id, "step": step}, run_at=at, dedupe_key=f"{case_id}:{step}"
    )


async def _current_delivery(db: AsyncSession, order_id: str) -> Delivery:
    found = await db.scalar(
        select(Delivery)
        .where(Delivery.order_id == order_id, Delivery.current)
        .order_by(Delivery.delivered_at.desc())
        .limit(1)
    )
    if found is None:
        raise CaseError(409, "This order has no delivery to check")
    return found


# Running a step ------------------------------------------------------------------------------


async def run_step(app: App, payload: dict[str, str]) -> None:
    case_id, step = payload["case_id"], payload["step"]
    async with app.sessions.begin() as db:
        row = await _lock_step(db, case_id, step)
        if row is None or row.status == "done":
            return
        row.status = "running"
        row.attempts += 1
        row.started_at = row.started_at or app.now()
        row.error = None
    started = time.perf_counter()
    with tracer.start_as_current_span(f"agent {step}") as span:
        span.set_attributes({"case.id": case_id, "case.step": step})
        try:
            result = await HANDLERS[step](app, case_id)
        except Exception as exc:
            async with app.sessions.begin() as db:
                row = await _lock_step(db, case_id, step)
                if row is not None and row.status != "done":
                    row.status = "retrying"
                    row.error = f"{type(exc).__name__}: {exc}"[:500]
            raise
    elapsed = round((time.perf_counter() - started) * 1000)
    async with app.sessions.begin() as db:
        case = await _lock_case(db, case_id)
        row = await _lock_step(db, case_id, step)
        if case is None or row is None or row.status == "done":
            return
        if result.apply is not None:
            await result.apply(db, case)
        if result.entry is not None:
            kind, data = result.entry
            entry = await record(
                db,
                app,
                creator_id=case.creator_id,
                order_id=case.order_id,
                case_id=case_id,
                kind=kind,
                data=data,
            )
            row.ledger_seq = entry.seq
        row.status = "done"
        row.finished_at = app.now()
        row.duration_ms = elapsed
        row.summary = result.summary
        row.detail = result.detail
        await _unblock(db, case_id, app.now())


async def _unblock(db: AsyncSession, case_id: str, now: datetime) -> None:
    rows = {
        r.step: r
        for r in await db.scalars(
            select(CaseStep).where(CaseStep.case_id == case_id).with_for_update()
        )
    }
    for step, needs in NEEDS.items():
        row = rows.get(step)
        if (
            row is not None
            and row.status == "waiting"
            and all(rows[n].status == "done" for n in needs)
        ):
            row.status = "queued"
            await _enqueue_step(db, case_id, step, now)


async def _lock_case(db: AsyncSession, case_id: str) -> Case | None:
    found: Case | None = await db.scalar(
        select(Case)
        .where(Case.id == case_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return found


async def _lock_step(db: AsyncSession, case_id: str, step: str) -> CaseStep | None:
    found: CaseStep | None = await db.scalar(
        select(CaseStep)
        .where(CaseStep.case_id == case_id, CaseStep.step == step)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return found


async def _load(app: App, case_id: str) -> tuple[Case, Order]:
    async with app.sessions() as db:
        case = await db.get_one(Case, case_id)
        order = await db.get_one(Order, case.order_id)
    return case, order


# The agents ------------------------------------------------------------------------------------


async def _note(app: App, case_id: str) -> StepResult:
    case, _ = await _load(app, case_id)
    reading = await agents.read_note(app.model, case.note)

    async def apply(_: AsyncSession, row: Case) -> None:
        row.note_reading = reading.to_json()

    topic = TOPICS.get(reading.topic, "something else")
    said = f" They mention {', '.join(map(str, reading.counts))}." if reading.counts else ""
    return StepResult(
        summary=f"Reads the note as {topic}.{said}",
        detail={"worker": reading.worker.to_json()},
        entry=(
            EntryKind.CASE_NOTE_READ,
            {
                "note_hash": sha256_hex(case.note.encode()),
                "topic": reading.topic,
                "read_by": reading.worker.name,
            },
        ),
        apply=apply,
    )


async def _hold(app: App, case_id: str) -> StepResult:
    case, _ = await _load(app, case_id)
    summary = await payouts.extend_for_report(app, case.order_id, case_id)
    return StepResult(summary=summary)


async def _listing(app: App, case_id: str) -> StepResult:
    _, order = await _load(app, case_id)
    async with app.sessions() as db:
        version = await db.get_one(ProductVersion, order.version_id)
    listing = Listing.from_json(version.listing)
    if listing.digest != order.listing_hash:
        raise RuntimeError("the stored listing does not match the hash recorded at the sale")
    reading = await agents.read_listing_claims(app.model, listing.fields())

    async def apply(_: AsyncSession, row: Case) -> None:
        row.claims = {**reading.to_json(), "listing_hash": order.listing_hash}

    labels = [claim.label for claim in reading.claims]
    summary = (
        f"Finds {len(labels)} countable promise{'s' * (len(labels) != 1)}: {', '.join(labels)}."
        if labels
        else "Finds no promise that can be counted."
    )
    return StepResult(
        summary=summary,
        detail={"worker": reading.worker.to_json(), "rule_claims": reading.rule_claims},
        entry=(
            EntryKind.CASE_CLAIMS_READ,
            {
                "listing_hash": order.listing_hash,
                "claims": [
                    {
                        "unit": c.unit.value,
                        "minimum": c.minimum,
                        "origin": c.origin.value,
                        "quote": c.quotes[0].text,
                    }
                    for c in reading.claims
                ],
                "read_by": reading.worker.name,
            },
        ),
        apply=apply,
    )


async def _inspect(app: App, case_id: str) -> StepResult:
    _, order = await _load(app, case_id)
    async with app.sessions() as db:
        current = await _current_delivery(db, order.id)
    content = await delivery.file_bytes(app, current)
    found = await asyncio.wait_for(
        asyncio.to_thread(inspect, current.filename, content), INSPECT_SECONDS
    )
    if found.sha256 != current.sha256:
        raise RuntimeError("the stored file does not match the hash recorded at delivery")
    data = found.to_json()

    async def apply(_: AsyncSession, row: Case) -> None:
        row.inspection = data

    counted = sum(item.counted for item in found.items)
    ignored = len(found.items) - counted
    totals = {unit.value: t.amount for unit, t in found.totals.items() if t.amount}
    parts = ", ".join(f"{amount:,} {unit}" for unit, amount in list(totals.items())[:4])
    return StepResult(
        summary=f"Opens the exact file delivered ({found.filename}). Counts {counted} items, "
        f"sets aside {ignored}. {parts}.".strip(),
        detail={"complete": found.complete, "problems": list(found.problems)},
        entry=(
            EntryKind.CASE_FILE_INSPECTED,
            {
                "file_sha256": found.sha256,
                "delivery": current.id,
                "totals": totals,
                "counted": counted,
                "set_aside": ignored,
                "complete": found.complete,
                "inspection_hash": sha256_hex(canonicalize(cast(JsonValue, data))),
            },
        ),
        apply=apply,
    )


async def _decide(app: App, case_id: str) -> StepResult:
    case, order = await _load(app, case_id)
    async with app.sessions() as db:
        payout = await db.get(Payout, order.id)
        creator = await db.get_one(Creator, order.creator_id)
    assert case.inspection is not None
    verdict = decide(
        trusted_facts.claims(case),
        trusted_facts.inspection(case.inspection),
        trusted_facts.sale(app, order, payout, case),
        trusted_facts.verdict_policy(app),
    )
    event = {
        Outcome.REFUND: Event.VERDICT_REFUND,
        Outcome.FINAL: Event.VERDICT_FINAL,
        Outcome.REVIEW: Event.VERDICT_REVIEW,
        Outcome.NOTHING_LEFT: Event.VERDICT_FINAL,
    }[verdict.outcome]
    wants_fix = case.remedy == Remedy.FIX.value and creator.offers_fixes
    if event is Event.VERDICT_REFUND and wants_fix:
        event = Event.VERDICT_FIX
    fix_window = app.settings.scale(timedelta(hours=app.settings.fix_window_hours))

    async def apply(db: AsyncSession, row: Case) -> None:
        row.verdict = verdict.to_json()
        row.outcome = verdict.outcome.value
        row.refund = verdict.refund
        row.decided_at = app.now()
        row.status = states.advance(Status(row.status), event).value
        if row.status == Status.FIXING.value:
            row.fix_due = app.now() + fix_window
            await enqueue(
                db,
                FIX_EXPIRY_JOB,
                {"case_id": row.id},
                run_at=row.fix_due,
                dedupe_key=f"{row.id}:fix_expiry",
            )
        if Status(row.status) in states.CLOSED:
            row.closed_at = app.now()

    return StepResult(
        summary=_verdict_sentence(verdict),
        detail={"rule": verdict.rule, "reasons": [r.value for r in verdict.reasons]},
        entry=(
            EntryKind.CASE_DECIDED,
            {
                "outcome": verdict.outcome.value,
                "reasons": [r.value for r in verdict.reasons],
                "refund": verdict.refund,
                "rule": verdict.rule,
                "results": [
                    {
                        "unit": r.claim.unit.value,
                        "minimum": r.claim.minimum,
                        "delivered": r.delivered,
                        "status": r.status.value,
                    }
                    for r in verdict.results
                ],
            },
        ),
        apply=apply,
    )


def _verdict_sentence(verdict: Verdict) -> str:
    from packages.domain.money import format_inr

    if verdict.outcome is Outcome.REFUND:
        what = (
            "Nothing usable was delivered"
            if Reason.NOT_DELIVERED in verdict.reasons
            else ("A promise is not met")
        )
        return f"{what}. Refund owed: {format_inr(verdict.refund)}."
    if verdict.outcome is Outcome.FINAL:
        return "Every promise is met. The sale stays final."
    if verdict.outcome is Outcome.NOTHING_LEFT:
        return "Already refunded. Nothing left to decide."
    reasons = ", ".join(r.value.replace("_", " ") for r in verdict.reasons)
    return f"Needs the creator: {reasons}."


async def _explain(app: App, case_id: str) -> StepResult:
    case, order = await _load(app, case_id)
    async with app.sessions() as db:
        payout = await db.get(Payout, order.id)
    assert case.verdict is not None and case.inspection is not None
    verdict_data = case.verdict
    verdict = _verdict_from(case)
    from_creator = from_platform = 0
    if verdict.refund and payout is not None:
        funding = fund_refund(
            amount=verdict.refund,
            paid=order.amount,
            refunded=order.refunded,
            share=payout.amount,
            reversed_=payout.reversed,
        )
        from_creator, from_platform = funding.from_creator, funding.from_platform
    inspection = Inspection.from_json(case.inspection)
    text = await agents.explain(app.model, verdict, inspection, from_creator, from_platform)

    async def apply(_: AsyncSession, row: Case) -> None:
        row.explanation = text.to_json()

    return StepResult(
        summary=f"Writes the explanation ({text.worker.name}).",
        detail={"worker": text.worker.to_json(), "outcome": verdict_data["outcome"]},
        entry=(
            EntryKind.CASE_EXPLAINED,
            {
                "buyer_text_hash": sha256_hex(text.buyer.encode()),
                "creator_text_hash": sha256_hex(text.creator.encode()),
                "written_by": text.worker.name,
            },
        ),
        apply=apply,
    )


def _verdict_from(case: Case) -> Verdict:
    """Rebuild the verdict from its stored inputs. The rule is deterministic."""
    assert case.verdict is not None and case.inspection is not None
    from packages.domain.verdict import ClaimResult, ClaimStatus
    from packages.listing.claims import Claim

    data = case.verdict
    results = tuple(
        ClaimResult(
            Claim.from_json(r["claim"]),
            ClaimStatus(r["status"]),
            int(r["delivered"]),
            str(r["reading"]),
            int(r["unmeasured"]),
            int(r["shortfall_bps"]),
        )
        for r in data["results"]
    )
    return Verdict(
        Outcome(data["outcome"]),
        tuple(Reason(r) for r in data["reasons"]),
        results,
        int(data["refund"]),
        int(data.get("proposed_refund", 0)),
        str(data["rule"]),
    )


async def _settle(app: App, case_id: str) -> StepResult:
    case, _ = await _load(app, case_id)
    status = Status(case.status)
    if status is Status.REFUNDING:
        return StepResult(summary=await refund_case(app, case_id))
    if status is Status.FINAL:
        return StepResult(summary=await payouts.restore(app, case.order_id, case_id))
    if status is Status.FIXING:
        due = case.fix_due.isoformat(timespec="seconds") if case.fix_due else "the deadline"
        return StepResult(
            summary=f"Waits for the creator's corrected file until {due}. "
            "If none passes, the refund runs by itself."
        )
    if status is Status.REVIEW:
        return StepResult(summary="Waits for the creator. The payout stays held until they decide.")
    return StepResult(summary="Nothing to move.")


HANDLERS: dict[str, Callable[[App, str], Awaitable[StepResult]]] = {
    "note": _note,
    "hold": _hold,
    "listing": _listing,
    "inspect": _inspect,
    "decide": _decide,
    "explain": _explain,
    "settle": _settle,
}


# Money and later events ------------------------------------------------------------------------


async def refund_case(app: App, case_id: str) -> str:
    from packages.domain.money import format_inr

    case, order = await _load(app, case_id)
    if case.status != Status.REFUNDING.value:
        return "Nothing to refund."
    amount = case.refund or (order.amount - order.refunded)
    try:
        row = await refunds.issue(app, order.id, amount, case_id=case_id, reason="not_as_listed")
    except refunds.NothingToRefund:
        row = None
    async with app.sessions.begin() as db:
        locked = await _lock_case(db, case_id)
        assert locked is not None
        if locked.status != Status.REFUNDING.value:
            return "Already refunded."
        locked.status = states.advance(Status.REFUNDING, Event.REFUND_PAID).value
        locked.closed_at = app.now()
        await record(
            db,
            app,
            creator_id=locked.creator_id,
            order_id=locked.order_id,
            case_id=case_id,
            kind=EntryKind.CASE_CLOSED,
            data={"status": locked.status, "refund": row.amount if row else 0},
        )
    await payouts.restore(app, order.id, case_id)
    if row is None:
        return "The order had nothing left to refund."
    source = "the creator's held share" if row.reversal_id or row.from_creator else "the platform"
    return (
        f"Refunds {format_inr(row.amount)} on Razorpay ({row.razorpay_refund}): "
        f"{format_inr(row.from_creator)} from {source}, "
        f"{format_inr(row.from_platform)} of platform fee."
    )


async def run_refund(app: App, payload: dict[str, str]) -> None:
    await refund_case(app, payload["case_id"])


async def run_fix_expiry(app: App, payload: dict[str, str]) -> None:
    case_id = payload["case_id"]
    async with app.sessions.begin() as db:
        case = await _lock_case(db, case_id)
        if case is None or case.status != Status.FIXING.value:
            return
        case.status = states.advance(Status.FIXING, Event.FIX_EXPIRED).value
        case.refund = case.refund or 0
    await refund_case(app, case_id)


@dataclass(frozen=True, slots=True)
class FixResult:
    passed: bool
    verdict: Verdict


async def submit_fix(app: App, case_id: str, filename: str, content: bytes) -> FixResult:
    case, order = await _load(app, case_id)
    if case.status != Status.FIXING.value:
        raise CaseError(409, "This case is not waiting for a corrected file")
    if case.fix_due is not None and app.now() > case.fix_due:
        raise CaseError(409, "The time to send a corrected file has passed")
    found = await asyncio.wait_for(asyncio.to_thread(inspect, filename, content), INSPECT_SECONDS)
    async with app.sessions() as db:
        payout = await db.get(Payout, order.id)
    verdict = decide(
        trusted_facts.claims(case),
        trusted_facts.inspection(found.to_json()),
        trusted_facts.sale(app, order, payout, case),
        trusted_facts.verdict_policy(app),
    )
    passed = verdict.outcome is Outcome.FINAL
    now = app.now()
    async with app.sessions.begin() as db:
        locked = await _lock_case(db, case_id)
        assert locked is not None
        if locked.status != Status.FIXING.value:
            raise CaseError(409, "This case is not waiting for a corrected file")
        entry: dict[str, Any] = {
            "file_sha256": found.sha256,
            "passed": passed,
            "totals": {u.value: t.amount for u, t in found.totals.items() if t.amount},
        }
        if passed:
            old = await db.get_one(ProductVersion, order.version_id)
            version = ProductVersion(
                id=new_id("ver"),
                product_id=order.product_id,
                version=await _next_fix_number(db, order.product_id),
                listing=old.listing,
                listing_hash=old.listing_hash,
                filename=filename,
                file_sha256=found.sha256,
                file_size=len(content),
                file=content,
                fix_for_order=order.id,
                created_at=now,
            )
            db.add(version)
            for previous in await db.scalars(select(Delivery).where(Delivery.order_id == order.id)):
                previous.current = False
            fixed = Delivery(
                id=new_id("dlv"),
                order_id=order.id,
                version_id=version.id,
                filename=filename,
                sha256=found.sha256,
                size=len(content),
                current=True,
                delivered_at=now,
            )
            db.add(fixed)
            entry["delivery"] = fixed.id
            locked.status = states.advance(Status.FIXING, Event.FIX_PASSED).value
            locked.closed_at = now
            locked.inspection = found.to_json()
        else:
            locked.status = states.advance(Status.FIXING, Event.FIX_FAILED).value
            await enqueue(
                db, REFUND_JOB, {"case_id": case_id}, run_at=now, dedupe_key=f"{case_id}:refund"
            )
        await record(
            db,
            app,
            creator_id=locked.creator_id,
            order_id=order.id,
            case_id=case_id,
            kind=EntryKind.CASE_FIX_DELIVERED,
            data=entry,
        )
        if passed:
            await record(
                db,
                app,
                creator_id=locked.creator_id,
                order_id=order.id,
                case_id=case_id,
                kind=EntryKind.CASE_CLOSED,
                data={"status": locked.status, "refund": 0},
            )
    if passed:
        await payouts.restore(app, order.id, case_id)
    return FixResult(passed, verdict)


async def _next_fix_number(db: AsyncSession, product_id: str) -> int:
    from sqlalchemy import func

    highest = await db.scalar(
        select(func.max(ProductVersion.version)).where(ProductVersion.product_id == product_id)
    )
    return (highest or 0) + 1


async def creator_decides(app: App, case_id: str, *, refund: bool, note: str) -> Case:
    note = note.strip()[:1000]
    async with app.sessions.begin() as db:
        case = await _lock_case(db, case_id)
        if case is None:
            raise CaseError(404, "No such case")
        if case.status != Status.REVIEW.value:
            raise CaseError(409, "This case is not waiting for the creator")
        order = await db.get_one(Order, case.order_id)
        event = Event.CREATOR_REFUNDS if refund else Event.CREATOR_KEEPS
        case.status = states.advance(Status.REVIEW, event).value
        case.creator_note = note
        if refund:
            proposed = int((case.verdict or {}).get("proposed_refund") or 0)
            case.refund = proposed or (order.amount - order.refunded)
            await enqueue(
                db,
                REFUND_JOB,
                {"case_id": case_id},
                run_at=app.now(),
                dedupe_key=f"{case_id}:refund",
            )
        else:
            case.closed_at = app.now()
        await record(
            db,
            app,
            creator_id=case.creator_id,
            order_id=case.order_id,
            case_id=case_id,
            kind=EntryKind.CASE_CREATOR_DECIDED,
            data={
                "refund": refund,
                "amount": case.refund if refund else 0,
                "note_hash": hashlib.sha256(note.encode()).hexdigest(),
            },
        )
    if not refund:
        await payouts.restore(app, case.order_id, case_id)
    return case
