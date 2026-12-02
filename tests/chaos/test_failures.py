"""Break one part at a time. Money must move exactly once or not at all."""

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import func, select

from packages.application import checkout, consent, disputes, webhooks
from packages.domain.disputes import Stage
from packages.storage import outbox
from packages.storage.models import Dispute, LedgerEntry, Order, WebhookEvent
from packages.stripe_adapter.gateway import StripeTransient
from tests.integration.test_disputes import STAGES, dispute_entries, dispute_of
from tests.integration.test_sale import open_file
from tests.support.world import World, with_settings

pytestmark = pytest.mark.chaos
CARD = "pm_card_createDispute"


async def test_every_webhook_delivered_five_times_changes_nothing_extra(world: World) -> None:
    world = with_settings(world, demo_mode=True)
    order = await world.buy(card=CARD)
    await asyncio.sleep(0.05)
    for _ in range(6):
        events = [event for event in world.stripe.events for _ in range(5)]
        world.stripe.events.clear()
        for payload, signature in events:
            assert await webhooks.receive(world.app, payload, signature)
        await world.run_jobs()
        await asyncio.sleep(0.02)
    assert await dispute_entries(world) == STAGES
    async with world.app.sessions() as db:
        stored = await db.scalar(select(func.count()).select_from(WebhookEvent))
    assert stored == 4
    assert (await dispute_of(world, order)).status == "won"


async def test_events_out_of_order_never_move_a_dispute_backwards(world: World) -> None:
    order = await world.buy(card=CARD)
    await world.settle()
    dispute = await dispute_of(world, order)
    base = world.stripe.state.disputes[dispute.stripe_id]
    for status in ("won", "under_review", "needs_response"):
        await webhooks.process(
            world.app, {"type": "charge.dispute.updated", "object": {**base, "status": status}}
        )
    assert (await dispute_of(world, order)).status == "won"


async def test_a_dispute_that_arrives_before_its_order_waits(world: World) -> None:
    event = {
        "type": "charge.dispute.created",
        "object": {
            "id": "du_early",
            "charge": "ch_not_here_yet",
            "amount": 1900,
            "reason": "fraudulent",
            "status": "needs_response",
        },
    }
    with pytest.raises(webhooks.OrderNotReady):
        await webhooks.process(world.app, event)


async def test_forged_and_stale_webhooks_are_refused(world: World) -> None:
    from tools.stripe_simulator.server import sign

    body = b'{"id":"evt_x","type":"charge.dispute.created","data":{"object":{}}}'
    assert not await webhooks.receive(world.app, body, sign(body, "whsec_wrong"))
    assert not await webhooks.receive(world.app, body, sign(body, "whsec_local", now=1_000_000))
    assert not await webhooks.receive(world.app, body, "")


async def test_stripe_rate_limits_and_outages_charge_once(world: World) -> None:
    before = len(world.stripe.state.charges)
    world.stripe.state.faults.extend([429, 500])
    order = await world.buy()
    assert order.status == "paid"
    assert len(world.stripe.state.charges) - before == 1


async def test_a_crash_after_the_charge_is_finished_by_the_recovery_job(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = len(world.stripe.state.charges)

    async def crash(*_: Any) -> None:
        raise RuntimeError("process died")

    with monkeypatch.context() as patch:
        patch.setattr(checkout, "finalize", crash)
        with pytest.raises(RuntimeError):
            await world.buy()
    world.stripe.events.clear()
    world.clock.advance(seconds=61)
    await world.run_jobs()
    async with world.app.sessions() as db:
        order = await db.scalar(select(Order))
    assert order is not None and order.status == "paid"
    assert len(world.stripe.state.charges) - before == 1


async def test_the_payment_webhook_also_finishes_a_crashed_order(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def crash(*_: Any) -> None:
        raise RuntimeError("process died")

    with monkeypatch.context() as patch:
        patch.setattr(checkout, "finalize", crash)
        with pytest.raises(RuntimeError):
            await world.buy()
    await world.settle()
    async with world.app.sessions() as db:
        order = await db.scalar(select(Order))
        placed = await db.scalar(
            select(func.count()).select_from(LedgerEntry).where(LedgerEntry.kind == "order.placed")
        )
    assert order is not None and order.status == "paid"
    assert placed == 1


@pytest.mark.parametrize("stage", list(disputes._STEPS))
async def test_the_dispute_pipeline_resumes_after_a_crash_at_any_stage(
    world: World, monkeypatch: pytest.MonkeyPatch, stage: Stage
) -> None:
    world = with_settings(world, demo_mode=True)
    order = await world.buy(card=CARD)
    await consent.confirm_email(world.app, order)
    await open_file(world, order)
    original, crashed = disputes._STEPS[stage], []

    async def die_once(app: Any, dispute: Dispute, found: Order) -> None:
        if not crashed:
            crashed.append(True)
            # The worst moment: the work is done but the result was not saved.
            monkeypatch.setattr(disputes, "_advance", _lost_save)
            try:
                await original(app, dispute, found)
            finally:
                monkeypatch.undo()
            raise RuntimeError("process died")
        await original(app, dispute, found)

    monkeypatch.setitem(disputes._STEPS, stage, die_once)
    await world.settle()
    world.clock.advance(minutes=10)
    await world.settle()
    assert crashed
    # The bank's answer may land before we finish saving, but nothing is lost or doubled.
    assert sorted(await dispute_entries(world)) == sorted(STAGES)
    assert (await dispute_of(world, order)).status == "won"


async def _lost_save(*_: Any, **__: Any) -> None:
    return None


async def test_a_dead_workers_job_is_taken_over_and_runs_once(world: World) -> None:
    await world.buy()
    job = await outbox.claim(world.app.sessions, "dead-worker", world.clock())
    assert job is not None
    assert all(
        other is None or other.id != job.id
        for other in [await outbox.claim(world.app.sessions, "second", world.clock())]
    )
    world.clock.advance(seconds=91)
    await world.run_jobs()
    assert not await outbox.complete(world.app.sessions, job, "dead-worker", world.clock())


async def test_many_workers_share_the_queue_without_double_work(world: World) -> None:
    for number in range(6):
        await world.buy(email=f"buyer{number}@example.com")
    await asyncio.gather(*(world.run_jobs(f"worker-{number}") for number in range(8)))
    assert len(world.inbox.emails) == 6


async def test_a_job_that_keeps_failing_stops_and_is_reported(world: World) -> None:
    async def broken(_: dict[str, Any]) -> None:
        raise ValueError("always")

    from apps.worker.main import run_one

    async with world.app.sessions.begin() as db:
        await outbox.enqueue(db, "broken", {}, run_at=world.clock())
    for _ in range(outbox.MAX_ATTEMPTS + 2):
        await run_one(world.app.sessions, {"broken": broken}, "w", world.clock)
        world.clock.advance(minutes=10)
    async with world.app.sessions() as db:
        status = await outbox.queue_status(db, world.clock())
    assert (status.failed, status.ready) == (1, 0)


async def test_stripe_down_during_submission_retries_until_it_works(world: World) -> None:
    world = with_settings(world, demo_mode=True)
    order = await world.buy(card=CARD)
    await world.deliver_webhooks()
    real, failures = world.app.payments.submit_evidence, []

    async def flaky(*args: Any, **kwargs: Any) -> str:
        if len(failures) < 2:
            failures.append(True)
            raise StripeTransient("RateLimitError")
        return await real(*args, **kwargs)

    payments = world.app.payments
    object.__setattr__(payments, "submit_evidence", flaky)
    for _ in range(6):
        await world.settle()
        world.clock.advance(minutes=1)
    assert len(failures) == 2
    assert (await dispute_of(world, order)).status == "won"


async def test_concurrent_refund_and_dispute_never_pay_out_twice(world: World) -> None:
    from packages.application import refunds
    from tests.support.models import ScriptedModel

    model = ScriptedModel({"extract": {"intent": "refund_request"}})
    world = replace(world, app=replace(world.app, model=model))
    order = await world.buy(card=CARD)
    await world.deliver_webhooks()
    await asyncio.gather(
        *(refunds.handle_agent_request(world.app, order.id, "refund", None) for _ in range(5)),
        world.run_jobs(),
    )
    async with world.app.sessions() as db:
        saved = await db.get_one(Order, order.id)
    assert saved.refunded <= saved.amount
