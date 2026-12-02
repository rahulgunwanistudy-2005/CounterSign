import asyncio

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from packages.application import checkout, consent, fulfillment, payouts, receipts, tokens
from packages.domain.consent import ConsentLevel
from packages.domain.release import Tier
from packages.ledger.chain import verify_chain
from packages.ledger.receipt import verify_receipt
from packages.storage.models import (
    AccessEvent,
    CheckoutSession,
    Delivery,
    LedgerEntry,
    Order,
    PayoutHold,
    Transfer,
)
from tests.support.world import World

pytestmark = pytest.mark.integration
WEB = checkout.Caller("web", None)


async def open_file(world: World, order: Order) -> fulfillment.Download:
    async with world.app.sessions() as db:
        delivery = await db.scalar(select(Delivery).where(Delivery.order_id == order.id))
        assert delivery is not None
    token = tokens.issue(world.app.settings, tokens.TokenKind.DOWNLOAD, delivery.id, world.clock())
    download = await fulfillment.open_download(
        world.app, token, address="203.0.113.77", user_agent="test browser"
    )
    assert download is not None
    return download


async def hold_for(world: World, order: Order) -> PayoutHold:
    async with world.app.sessions() as db:
        return await db.get_one(PayoutHold, order.id)


async def test_a_sale_writes_a_receipt_anyone_can_verify(world: World) -> None:
    order = await world.buy()
    await consent.confirm_email(world.app, order)
    download = await open_file(world, order)
    await world.settle()

    async with world.app.sessions() as db:
        receipt = await receipts.build_receipt(db, world.app, await db.get_one(Order, order.id))
        rows = list(await db.scalars(select(LedgerEntry).order_by(LedgerEntry.seq)))
    checks = verify_receipt(receipt, world.app.settings.key_ring)
    assert all(check.passed for check in checks), checks
    assert receipt["consent"]["level"] == "medium"
    assert receipt["order"]["files"][0]["sha256"] == download.sha256
    assert [row.kind for row in rows][:4] == [
        "order.placed",
        "payment.captured",
        "file.delivered",
        "payout.hold_decided",
    ]
    links = [receipts.to_link(row) for row in rows]
    assert verify_chain(links, world.app.settings.key_ring) is None
    assert "buyer@example.com" not in "".join(row.payload_jcs for row in rows)
    assert "203.0.113.77" not in "".join(row.payload_jcs for row in rows)


async def test_the_buyer_email_carries_the_only_confirmation_link(world: World) -> None:
    order = await world.buy()
    await world.settle()
    [email] = world.inbox.emails
    token = email.text.split("/confirm#")[1].split()[0]
    settings, now = world.app.settings, world.clock()
    assert tokens.read(settings, tokens.TokenKind.BUYER, token, now) == order.id
    assert tokens.read(settings, tokens.TokenKind.ORDER, token, now) is None
    assert tokens.read(settings, tokens.TokenKind.BUYER, token + "x", now) is None


async def test_prices_come_from_the_catalog(world: World) -> None:
    with pytest.raises(checkout.CheckoutError, match="one creator"):
        await checkout.create(world.app, WEB, ["pr_exam_planner", "pr_room_notes"])
    with pytest.raises(checkout.CheckoutError, match="No product"):
        await checkout.create(world.app, WEB, ["pr_missing"])
    with pytest.raises(checkout.CheckoutError, match="At most"):
        await checkout.create(world.app, WEB, ["pr_exam_planner"] * 11)
    with pytest.raises(checkout.CheckoutError, match="sells in usd"):
        await checkout.create(world.app, WEB, ["pr_exam_planner"], currency="eur")
    order = await world.buy("pr_exam_planner", "pr_exam_planner", "pr_reading_log")
    assert order.amount == 2 * 1900 + 900


async def test_another_caller_cannot_see_or_pay_a_session(world: World) -> None:
    session = await checkout.create(world.app, checkout.Caller("acp", "agent-a"), ["pr_mix_sheet"])
    stranger = checkout.Caller("acp", "agent-b")
    for call in (
        checkout.get(world.app, stranger, session.id),
        checkout.cancel(world.app, stranger, session.id),
        checkout.complete(world.app, stranger, session.id, payment_token="pm_card_visa"),
    ):
        with pytest.raises(checkout.CheckoutError) as caught:
            await call
        assert caught.value.status == 404


@pytest.mark.parametrize("token", ["tok_visa", "4242424242424242", "pm_1Real", ""])
async def test_only_stripe_test_payment_tokens_are_accepted(world: World, token: str) -> None:
    with pytest.raises(checkout.CheckoutError, match="test payment"):
        await world.buy(card=token)


async def test_a_declined_card_can_be_replaced(world: World) -> None:
    session = await checkout.create(
        world.app, WEB, ["pr_mix_sheet"], buyer={"email": "buyer@example.com"}
    )
    with pytest.raises(checkout.CheckoutError) as caught:
        await checkout.complete(
            world.app, WEB, session.id, payment_token="pm_card_visa_chargeDeclined"
        )
    assert caught.value.status == 402
    order = await checkout.complete(world.app, WEB, session.id, payment_token="pm_card_visa")
    assert order.status == "paid"


async def test_twenty_simultaneous_completions_charge_once(world: World) -> None:
    session = await checkout.create(
        world.app, WEB, ["pr_mix_sheet"], buyer={"email": "buyer@example.com"}
    )
    before = len(world.stripe.state.charges)
    results = await asyncio.gather(
        *(
            checkout.complete(world.app, WEB, session.id, payment_token="pm_card_visa")
            for _ in range(20)
        ),
        return_exceptions=True,
    )
    assert sum(isinstance(result, Order) for result in results) == 1
    assert len(world.stripe.state.charges) - before == 1


async def test_sessions_expire_and_cancel(world: World) -> None:
    session = await checkout.create(
        world.app, WEB, ["pr_mix_sheet"], buyer={"email": "buyer@example.com"}
    )
    world.clock.advance(hours=7)
    with pytest.raises(checkout.CheckoutError, match="expired"):
        await checkout.complete(world.app, WEB, session.id, payment_token="pm_card_visa")
    with pytest.raises(checkout.CheckoutError):
        await checkout.cancel(world.app, WEB, session.id)
    second = await checkout.create(world.app, WEB, ["pr_mix_sheet"])
    assert (await checkout.cancel(world.app, WEB, second.id)).status == "canceled"


async def test_better_proof_pays_the_creator_sooner(world: World) -> None:
    order = await world.buy()
    start = await hold_for(world, order)
    assert start.tier == Tier.T2
    await consent.confirm_email(world.app, order)
    await open_file(world, order)
    better = await hold_for(world, order)
    assert better.tier < start.tier
    assert better.due_at is not None and start.due_at is not None
    assert better.due_at < start.due_at


async def test_payout_is_sent_once_with_the_platform_fee_kept(world: World) -> None:
    order = await world.buy()
    await consent.confirm_email(world.app, order)
    await open_file(world, order)
    before = len(world.stripe.state.transfers)
    world.clock.advance(days=40)
    await world.settle()
    for _ in range(3):
        await payouts.release(world.app, {"order_id": order.id})
    assert len(world.stripe.state.transfers) - before == 1
    async with world.app.sessions() as db:
        transfer = await db.get_one(Transfer, order.id)
    assert transfer.amount == 1710


async def test_payout_waits_for_its_time(world: World) -> None:
    order = await world.buy()
    await payouts.release(world.app, {"order_id": order.id})
    async with world.app.sessions() as db:
        assert await db.get(Transfer, order.id) is None


async def test_download_links_expire_and_count_every_open(world: World) -> None:
    order = await world.buy()
    await open_file(world, order)
    await open_file(world, order)
    async with world.app.sessions() as db:
        count = await db.scalar(select(func.count()).select_from(AccessEvent))
        delivery = await db.scalar(select(Delivery))
        assert delivery is not None
    assert count == 2
    token = tokens.issue(world.app.settings, tokens.TokenKind.DOWNLOAD, delivery.id, world.clock())
    world.clock.advance(minutes=11)
    assert (await fulfillment.open_download(world.app, token, address=None, user_agent="x")) is None


async def test_two_copies_of_the_same_file_have_different_fingerprints(world: World) -> None:
    first = await open_file(world, await world.buy())
    second = await open_file(world, await world.buy(email="other@example.com"))
    assert first.sha256 != second.sha256


async def test_consent_is_recorded_once(world: World) -> None:
    order = await world.buy()
    await asyncio.gather(*(consent.confirm_email(world.app, order) for _ in range(5)))
    async with world.app.sessions() as db:
        best = await receipts.best_consent(db, order.id)
        count = await db.scalar(
            select(func.count())
            .select_from(LedgerEntry)
            .where(LedgerEntry.kind == "consent.recorded")
        )
    assert best is not None and best.level == ConsentLevel.MEDIUM
    assert count == 1


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE countersign.ledger_entry SET kind = 'x'",
        "DELETE FROM countersign.ledger_entry",
        "TRUNCATE countersign.ledger_entry",
        "DELETE FROM countersign.ledger_checkpoint",
    ],
)
async def test_the_database_refuses_to_change_the_ledger(world: World, statement: str) -> None:
    await world.buy()
    await world.settle()
    with pytest.raises(DBAPIError, match="append-only"):
        async with world.app.sessions.begin() as db:
            await db.execute(text(statement))


async def test_session_state_matches_the_order(world: World) -> None:
    order = await world.buy()
    async with world.app.sessions() as db:
        session = await db.get_one(CheckoutSession, order.session_id)
    assert session.status == "completed"
