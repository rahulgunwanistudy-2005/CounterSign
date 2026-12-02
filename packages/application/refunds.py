"""Agent requests and refunds. Model output is stored with its label and never spent."""

from typing import Any

from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import payouts
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.application.trusted_facts import refund_facts
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.domain.provenance import Untrusted
from packages.domain.refunds import (
    AgentClaim,
    Outcome,
    RefundDecision,
    RefundReason,
    decide_fraud_warning_refund,
    decide_refund,
)
from packages.ledger.canonical import sha256_hex
from packages.llm import tasks
from packages.llm.port import ModelUnavailable
from packages.storage.models import AgentRequest, Order, Refund

tracer = trace.get_tracer(__name__)
MAX_MESSAGE = 4000


async def handle_agent_request(
    app: App, order_id: str, message: str, agent_name: str | None
) -> AgentRequest:
    """Quarantine the text, let policy decide, record both sides of the decision."""
    message = message[:MAX_MESSAGE]
    with tracer.start_as_current_span("agent_request") as span:
        claim, extracted, extractor = await _quarantined_read(app, message)
        async with app.sessions.begin() as db:
            order = await payouts.lock_order(db, order_id)
            if order is None or order.paid_at is None:
                raise LookupError("no paid order for this token")
            if claim is None:
                # The reader failed, so nobody understood the request. Fail closed.
                decision = RefundDecision(
                    Outcome.CREATOR_REVIEW, 0, (RefundReason.READER_UNAVAILABLE,)
                )
            else:
                decision = decide_refund(claim.intent, await refund_facts(db, order), app.now())
            if decision.outcome is Outcome.GRANTED:
                await issue(db, app, order, decision.amount, "agent_request")
            row = AgentRequest(
                id=new_id("req"),
                order_id=order.id,
                agent_name=agent_name,
                raw_text=message,
                extracted=extracted,
                extractor=extractor,
                outcome=decision.outcome.value,
                reasons=[reason.value for reason in decision.reasons],
                amount=decision.amount,
                created_at=app.now(),
            )
            db.add(row)
            await record(
                db,
                app,
                creator_id=order.creator_id,
                order_id=order.id,
                kind=EntryKind.AGENT_REQUEST_DECIDED,
                data={
                    "request": row.id,
                    "text_hash": sha256_hex(message.encode()),
                    "outcome": row.outcome,
                    "amount": row.amount,
                    "reasons": row.reasons,
                },
            )
        span.set_attributes({"agent_request.outcome": row.outcome, "order.id": order_id})
        return row


async def _quarantined_read(
    app: App, message: str
) -> tuple[AgentClaim | None, dict[str, Any] | None, str]:
    try:
        result = await tasks.extract(app.model, message)
    except ModelUnavailable as exc:
        return None, None, f"unavailable: {exc.reason}"
    claim = AgentClaim(
        intent=Untrusted(result.value.intent),
        order_ref=Untrusted(result.value.order_ref),
        claimed_issue=Untrusted(result.value.claimed_issue),
        requested_amount=Untrusted(result.value.requested_amount),
    )
    labelled = {
        name: {"value": value, "source": Untrusted(value).source}
        for name, value in result.value.model_dump(mode="json").items()
    }
    return claim, labelled, f"{result.record.model} {result.record.prompt_version}"


async def issue(db: AsyncSession, app: App, order: Order, amount: int, reason: str) -> None:
    """Refund through Stripe and pull back the creator's share. Caller holds the order lock."""
    if not 0 < amount <= order.amount - order.refunded:
        raise ValueError("refund must fit inside what was paid")
    assert order.charge_id is not None
    stripe_id = await app.payments.refund(
        order.charge_id, amount, key=f"refund:{order.id}:{order.refunded}"
    )
    order.refunded += amount
    order.status = "refunded" if order.refunded == order.amount else "partially_refunded"
    db.add(
        Refund(
            id=new_id("rfd"),
            order_id=order.id,
            stripe_id=stripe_id,
            amount=amount,
            reason=reason,
            created_at=app.now(),
        )
    )
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.REFUND_ISSUED,
        data={
            "refund": stripe_id,
            "amount": amount,
            "currency": order.currency,
            "reason": reason,
        },
    )
    await payouts.claw_back(db, app, order, lost_or_refunded=order.refunded, reason=reason)
    await payouts.reassess(db, app, order)


async def handle_fraud_warning(db: AsyncSession, app: App, order: Order, warning: str) -> None:
    """Freeze first, then refund if the creator's settings say so."""
    if order.early_fraud_warning:
        return
    order.early_fraud_warning = True
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.FRAUD_WARNING,
        data={"warning": warning},
    )
    await payouts.reassess(db, app, order)
    decision = decide_fraud_warning_refund(await refund_facts(db, order))
    if decision.outcome is Outcome.GRANTED:
        await issue(db, app, order, decision.amount, "early_fraud_warning")
