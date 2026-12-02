"""Dispute autopilot: one durable job that walks a dispute through its stages.

Each stage does its work outside a transaction, then saves the result and moves the stage
forward in one transaction. A crash resumes at the last saved stage. Evidence is frozen at
the ledger position recorded when it is compiled, so every later stage sees the same facts.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import payouts
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.domain.disputes import DisputeReason, Stage, is_open, merge_status
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.evidence.compiler import CompiledEvidence, applicable_items, compile_evidence
from packages.evidence.facts import Fact, sale_facts
from packages.evidence.packet import PacketInput, render_documents
from packages.evidence.playbooks import Item
from packages.evidence.verifier import VerifierReport, verify_narrative
from packages.ledger.canonical import sha256_hex
from packages.llm import tasks
from packages.llm.port import ModelUnavailable
from packages.storage.models import Dispute, LedgerEntry, Order
from packages.storage.outbox import enqueue
from packages.stripe_adapter.gateway import StripeRejected

tracer = trace.get_tracer(__name__)
PIPELINE_JOB = "dispute.pipeline"


async def on_dispute_event(db: AsyncSession, app: App, order: Order, data: dict[str, Any]) -> None:
    """Apply a Stripe dispute object. The caller holds the order lock."""
    dispute = await db.scalar(
        select(Dispute).where(Dispute.stripe_id == data["id"]).with_for_update()
    )
    due_by = (data.get("evidence_details") or {}).get("due_by")
    if dispute is None:
        dispute = Dispute(
            id=new_id("dsp"),
            stripe_id=data["id"],
            order_id=order.id,
            reason=DisputeReason.from_stripe(data["reason"]).value,
            amount=data["amount"],
            status=data["status"],
            stage=Stage.RECEIVED,
            llm_trace=[],
            missing=[],
            files={},
            due_by=datetime.fromtimestamp(due_by, app.now().tzinfo) if due_by else None,
            opened_at=app.now(),
        )
        db.add(dispute)
        await db.flush()
        await _log(
            db,
            app,
            order,
            dispute,
            EntryKind.DISPUTE_OPENED,
            {
                "stripe_dispute": dispute.stripe_id,
                "reason": dispute.reason,
                "amount": dispute.amount,
                "due_by": dispute.due_by.isoformat() if dispute.due_by else None,
            },
        )
        await enqueue(
            db,
            PIPELINE_JOB,
            {"dispute_id": dispute.id},
            run_at=app.now(),
            dedupe_key=f"{PIPELINE_JOB}:{dispute.id}",
        )
        was_open = True
    else:
        was_open = is_open(dispute.status)
        dispute.status = merge_status(dispute.status, data["status"])
    if was_open and not is_open(dispute.status):
        await _log(
            db,
            app,
            order,
            dispute,
            EntryKind.DISPUTE_CLOSED,
            {"status": dispute.status, "outcome_source": "Stripe test-mode simulated outcome"},
        )
        if dispute.status == "lost":
            await payouts.claw_back(
                db,
                app,
                order,
                lost_or_refunded=order.refunded + dispute.amount,
                reason="dispute_lost",
            )
    await payouts.reassess(db, app, order)


async def run_pipeline(app: App, payload: dict[str, Any]) -> None:
    dispute_id = payload["dispute_id"]
    while True:
        dispute, order = await _load(app, dispute_id)
        step = _STEPS.get(Stage(dispute.stage))
        closed = not is_open(dispute.status)
        # A dispute can close right after our submission, before we saved that we sent it.
        # Repeating the call with its idempotency key returns the saved answer.
        if step is None or (closed and step is not _submit):
            return
        wait_until = _submit_at(app, dispute)
        if step is _submit and not closed and wait_until > app.now():
            await _continue_later(app, dispute, wait_until)
            return
        with tracer.start_as_current_span(
            f"dispute.{step.__name__.strip('_')}",
            attributes={"dispute.id": dispute.id, "order.id": order.id},
        ):
            try:
                await step(app, dispute, order)
            except StripeRejected:
                if closed:
                    return
                raise


def _submit_at(app: App, dispute: Dispute) -> datetime:
    """Stripe accepts one submission, so wait until late evidence had time to arrive."""
    if app.settings.demo_mode or dispute.due_by is None:
        return dispute.opened_at
    return dispute.due_by - timedelta(hours=app.settings.dispute_buffer_hours)


async def _continue_later(app: App, dispute: Dispute, when: datetime) -> None:
    async with app.sessions.begin() as db:
        await enqueue(
            db,
            PIPELINE_JOB,
            {"dispute_id": dispute.id},
            run_at=when,
            dedupe_key=f"{PIPELINE_JOB}:{dispute.id}:submit",
        )


async def _load(app: App, dispute_id: str) -> tuple[Dispute, Order]:
    async with app.sessions() as db:
        dispute = await db.get_one(Dispute, dispute_id)
        return dispute, await db.get_one(Order, dispute.order_id)


async def _facts(app: App, order: Order, until: int | None) -> list[Fact]:
    async with app.sessions() as db:
        query = (
            select(LedgerEntry).where(LedgerEntry.order_id == order.id).order_by(LedgerEntry.seq)
        )
        if until is not None:
            query = query.where(LedgerEntry.seq <= until)
        return [Fact.from_entry(row.payload_jcs, row.entry_hash) for row in await db.scalars(query)]


async def _compiled(app: App, dispute: Dispute, order: Order) -> CompiledEvidence:
    return compile_evidence(
        DisputeReason(dispute.reason),
        await _facts(app, order, dispute.evidence_seq),
        buyer_email=order.buyer_email,
    )


async def _plan(app: App, dispute: Dispute, order: Order) -> None:
    """The model explains and ranks. It cannot add, remove or change evidence."""
    reason = DisputeReason(dispute.reason)
    supported, missing = applicable_items(reason, sale_facts(await _facts(app, order, None)))
    try:
        result = await tasks.plan(app.model, reason, supported, missing)
        plan: dict[str, Any] = {"source": "model", **result.value.model_dump(mode="json")}
        trace_row = result.record.to_payload()
    except ModelUnavailable as exc:
        plan = {
            "source": "playbook",
            "ranked": [
                {"item": item.value, "why": "Required by the playbook."} for item in supported
            ],
            "gaps": [
                {"item": item.value, "why": "The ledger has no such fact."} for item in missing
            ],
        }
        trace_row = {"task": "plan", "outcome": "unavailable", "reason": exc.reason}
    await _advance(
        app,
        dispute,
        Stage.PLANNED,
        EntryKind.DISPUTE_PLANNED,
        {"source": plan["source"], "supported": supported, "missing": missing},
        plan=plan,
        llm_trace=[*dispute.llm_trace, trace_row],
    )


async def _compile(app: App, dispute: Dispute, order: Order) -> None:
    facts = await _facts(app, order, None)
    evidence = compile_evidence(DisputeReason(dispute.reason), facts, buyer_email=order.buyer_email)
    await _advance(
        app,
        dispute,
        Stage.COMPILED,
        EntryKind.EVIDENCE_COMPILED,
        {
            "facts": [fact.seq for fact in evidence.facts],
            "fields": sorted([*evidence.text, *evidence.files]),
            "missing": list(evidence.missing),
        },
        evidence_seq=max(fact.seq for fact in facts),
        missing=[item.value for item in evidence.missing],
    )


async def _draft(app: App, dispute: Dispute, order: Order) -> None:
    evidence = await _compiled(app, dispute, order)
    try:
        result = await tasks.draft_narrative(app.model, evidence.reason, evidence.facts)
        draft = result.value.text
        trace_row = result.record.to_payload()
    except ModelUnavailable as exc:
        draft = ""
        trace_row = {"task": "narrative", "outcome": "unavailable", "reason": exc.reason}
    await _advance(
        app,
        dispute,
        Stage.DRAFTED,
        EntryKind.NARRATIVE_DRAFTED,
        {
            "written_by": "model" if draft else "none",
            "draft_hash": sha256_hex(draft.encode()),
        },
        draft=draft,
        llm_trace=[*dispute.llm_trace, trace_row],
    )


async def _verify(app: App, dispute: Dispute, order: Order) -> None:
    report = await _report(app, dispute, order)
    await _advance(
        app,
        dispute,
        Stage.VERIFIED,
        EntryKind.CLAIMS_VERIFIED,
        {
            "kept": report.kept,
            "dropped": report.dropped,
            "narrative_hash": sha256_hex(report.narrative.encode()),
        },
        verifier_report=report.to_payload(),
    )


async def _report(app: App, dispute: Dispute, order: Order) -> VerifierReport:
    evidence = await _compiled(app, dispute, order)
    return verify_narrative(dispute.draft or "", evidence.facts)


async def _documents(app: App, dispute: Dispute, order: Order) -> dict[Item, bytes]:
    """The renderer is deterministic, so a retry after a crash uploads identical bytes."""
    return render_documents(
        PacketInput(
            dispute_id=dispute.stripe_id,
            order_id=order.id,
            evidence=await _compiled(app, dispute, order),
            report=await _report(app, dispute, order) if dispute.draft else None,
            chain=order.creator_id,
            key_id=app.settings.signing_key.public.key_id,
        )
    )


async def _render(app: App, dispute: Dispute, order: Order) -> None:
    documents = await _documents(app, dispute, order)
    await _advance(
        app,
        dispute,
        Stage.RENDERED,
        EntryKind.PACKET_RENDERED,
        {"documents": {item.value: sha256_hex(content) for item, content in documents.items()}},
        packet=documents[Item.PACKET],
    )


async def _upload(app: App, dispute: Dispute, order: Order) -> None:
    files = {
        item.value: await app.payments.upload_evidence(
            f"{item.name.lower()}-{order.id}.pdf", content, key=f"file:{dispute.id}:{item.value}"
        )
        for item, content in (await _documents(app, dispute, order)).items()
    }
    await _advance(
        app, dispute, Stage.UPLOADED, EntryKind.PACKET_UPLOADED, {"files": files}, files=files
    )


async def _submit(app: App, dispute: Dispute, order: Order) -> None:
    evidence = await _compiled(app, dispute, order)
    fields = {item.value: text for item, text in evidence.text.items()} | dispute.files
    # The verified narrative is inside the packet PDF. Stripe test mode reads this field as a
    # magic value and decides the simulated outcome from it.
    fields[Item.NARRATIVE.value] = app.settings.simulated_dispute_text
    status = await app.payments.submit_evidence(
        dispute.stripe_id, fields, key=f"submit:{dispute.id}"
    )
    await _advance(
        app,
        dispute,
        Stage.SUBMITTED,
        EntryKind.EVIDENCE_SUBMITTED,
        {"fields": sorted(fields), "stripe_status": status},
        submitted_at=app.now(),
    )


_Step = Callable[[App, Dispute, Order], Awaitable[None]]
_STEPS: dict[Stage, _Step] = {
    Stage.RECEIVED: _plan,
    Stage.PLANNED: _compile,
    Stage.COMPILED: _draft,
    Stage.DRAFTED: _verify,
    Stage.VERIFIED: _render,
    Stage.RENDERED: _upload,
    Stage.UPLOADED: _submit,
}


async def _advance(
    app: App,
    dispute: Dispute,
    stage: Stage,
    kind: EntryKind,
    data: dict[str, Any],
    **changes: Any,
) -> None:
    async with app.sessions.begin() as db:
        order = await payouts.lock_order(db, dispute.order_id)
        row = await db.get_one(Dispute, dispute.id, with_for_update=True)
        if order is None or row.stage != dispute.stage:
            # Another worker already saved this stage.
            return
        row.stage = stage
        for name, value in changes.items():
            setattr(row, name, value)
        await _log(db, app, order, row, kind, data)


async def _log(
    db: AsyncSession,
    app: App,
    order: Order,
    dispute: Dispute,
    kind: EntryKind,
    data: dict[str, Any],
) -> None:
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=kind,
        data={"dispute": dispute.id, **data},
    )
