"""Stripe events: verify, store once, process from the queue."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import checkout, disputes, payouts, refunds
from packages.application.app import App
from packages.storage.models import Order, WebhookEvent
from packages.storage.outbox import enqueue
from packages.stripe_adapter.gateway import parse_event

EVENT_JOB = "stripe.event"
DISPUTE_EVENTS = frozenset(
    {"charge.dispute.created", "charge.dispute.updated", "charge.dispute.closed"}
)
HANDLED = DISPUTE_EVENTS | {"payment_intent.succeeded", "radar.early_fraud_warning.created"}


class OrderNotReady(Exception):
    """The event arrived before the order it is about. The queue tries again."""


async def receive(app: App, payload: bytes, signature: str) -> bool:
    """False means the signature is not valid. Anything else is safe to acknowledge."""
    event = parse_event(payload, signature, app.settings.stripe_webhook_secret)
    if event is None or event.get("livemode"):
        return False
    if event["type"] not in HANDLED:
        return True
    async with app.sessions.begin() as db:
        is_new = await db.scalar(
            insert(WebhookEvent)
            .values(id=event["id"], type=event["type"])
            .on_conflict_do_nothing()
            .returning(WebhookEvent.id)
        )
        if is_new is not None:
            await enqueue(
                db,
                EVENT_JOB,
                {"type": event["type"], "object": event["data"]["object"]},
                run_at=app.now(),
                dedupe_key=f"{EVENT_JOB}:{event['id']}",
            )
    return True


async def process(app: App, payload: dict[str, Any]) -> None:
    kind, data = payload["type"], payload["object"]
    if kind == "payment_intent.succeeded":
        await _payment_succeeded(app, data)
        return
    async with app.sessions.begin() as db:
        order = await _lock_by_charge(db, data["charge"])
        if kind in DISPUTE_EVENTS:
            await disputes.on_dispute_event(db, app, order, data)
        else:
            await refunds.handle_fraud_warning(db, app, order, data["id"])


async def _payment_succeeded(app: App, data: dict[str, Any]) -> None:
    """Replay our own idempotent charge call instead of trusting amounts in the event."""
    if order_id := (data.get("metadata") or {}).get("order_id"):
        await checkout.recover(app, {"order_id": order_id})


async def _lock_by_charge(db: AsyncSession, charge_id: str) -> Order:
    order_id = await db.scalar(select(Order.id).where(Order.charge_id == charge_id))
    order = await payouts.lock_order(db, order_id) if order_id else None
    if order is None:
        raise OrderNotReady(charge_id)
    return order
