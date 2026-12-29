"""Razorpay webhooks: signed, stored once, and safe to receive more than once."""

import json

import pytest
from sqlalchemy import func, select

from packages.razorpay.gateway import sign
from packages.storage.models import OutboxJob, WebhookEvent
from tests.support.world import World

pytestmark = pytest.mark.integration


def event(kind: str = "payment.captured") -> bytes:
    payload = {"event": kind, "created_at": 1767000000, "payload": {"payment": {"entity": {}}}}
    return json.dumps(payload).encode()


async def post(world: World, body: bytes, signature: str, event_id: str = "evt_test_1") -> int:
    response = await world.http.post(
        "/webhooks/razorpay",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature,
            "X-Razorpay-Event-Id": event_id,
        },
    )
    return response.status_code


async def count(world: World, model: type[WebhookEvent] | type[OutboxJob]) -> int:
    async with world.app.sessions() as db:
        found = await db.scalar(select(func.count()).select_from(model))
    return int(found or 0)


async def test_a_webhook_with_a_wrong_signature_is_refused(world: World) -> None:
    body = event()
    assert await post(world, body, "0" * 64) == 400
    assert await post(world, body, sign("another-secret", body)) == 400
    assert await count(world, WebhookEvent) == 0


async def test_the_same_event_twice_is_stored_and_queued_once(world: World) -> None:
    body = event()
    signature = sign(world.app.webhook_secret, body)
    jobs_before = await count(world, OutboxJob)
    assert await post(world, body, signature) == 204
    assert await post(world, body, signature) == 204
    assert await count(world, WebhookEvent) == 1
    assert await count(world, OutboxJob) == jobs_before + 1


async def test_without_an_event_id_the_body_decides_what_is_a_repeat(world: World) -> None:
    body = event("refund.processed")
    signature = sign(world.app.webhook_secret, body)
    assert await post(world, body, signature, event_id="") == 204
    assert await post(world, body, signature, event_id="") == 204
    assert await count(world, WebhookEvent) == 1
