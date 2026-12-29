"""Razorpay webhooks: verify, store once, then act from the queue.

The signature is checked against the raw body before anything is parsed. Each event id is
stored once, so a repeated delivery does nothing. The work itself runs as a job, so a slow
database never makes Razorpay retry.
"""

import hashlib
import json
from typing import Any

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from packages.application import checkout
from packages.application.app import App
from packages.razorpay.gateway import webhook_signature_ok
from packages.storage.models import Refund, WebhookEvent
from packages.storage.outbox import enqueue

EVENT_JOB = "webhook.razorpay"
HANDLED = frozenset({"payment.captured", "order.paid", "refund.processed", "refund.failed"})


async def receive(app: App, body: bytes, signature: str, event_id: str) -> bool:
    if not webhook_signature_ok(body, signature, app.webhook_secret):
        return False
    event = json.loads(body)
    kind = str(event.get("event", ""))
    # Razorpay always sends X-Razorpay-Event-Id. The fallback must be stable across processes.
    event_id = event_id or f"{kind}:{hashlib.sha256(body).hexdigest()}"
    async with app.sessions.begin() as db:
        stored = await db.scalar(
            insert(WebhookEvent)
            .values(id=event_id, type=kind)
            .on_conflict_do_nothing()
            .returning(WebhookEvent.id)
        )
        if stored is not None and kind in HANDLED:
            await enqueue(
                db, EVENT_JOB, {"event": event}, run_at=app.now(), dedupe_key=f"webhook:{event_id}"
            )
    return True


async def process(app: App, payload: dict[str, Any]) -> None:
    event = payload["event"]
    kind = event["event"]
    if kind in ("payment.captured", "order.paid"):
        payment = event["payload"]["payment"]["entity"]
        if payment.get("order_id"):
            await checkout.complete(app, payment["order_id"], payment["id"])
    elif kind in ("refund.processed", "refund.failed"):
        refund = event["payload"]["refund"]["entity"]
        async with app.sessions.begin() as db:
            await db.execute(
                update(Refund)
                .where(Refund.razorpay_refund == refund["id"])
                .values(status=str(refund.get("status") or kind.split(".")[1]))
            )
