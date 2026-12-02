from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import undefer

from packages.application import consent
from packages.domain.disputes import Stage
from packages.domain.release import Tier
from packages.storage.models import Dispute, LedgerEntry, Order, PayoutHold, Transfer
from tests.integration.test_sale import open_file
from tests.support.models import ScriptedModel
from tests.support.world import World, with_settings

pytestmark = pytest.mark.integration
CARD = "pm_card_createDispute"
STAGES = [
    "dispute.opened",
    "dispute.planned",
    "dispute.evidence_compiled",
    "dispute.narrative_drafted",
    "dispute.claims_verified",
    "dispute.packet_rendered",
    "dispute.packet_uploaded",
    "dispute.evidence_submitted",
    "dispute.closed",
]


def demo(world: World, **changes: Any) -> World:
    return with_settings(world, demo_mode=True, **changes)


async def dispute_of(world: World, order: Order) -> Dispute:
    async with world.app.sessions() as db:
        row = await db.scalar(
            select(Dispute).where(Dispute.order_id == order.id).options(undefer(Dispute.packet))
        )
    assert row is not None
    return row


async def dispute_entries(world: World) -> list[str]:
    async with world.app.sessions() as db:
        rows = await db.scalars(select(LedgerEntry.kind).order_by(LedgerEntry.seq))
        return [kind for kind in rows if kind.startswith("dispute.")]


async def test_a_dispute_is_answered_with_no_model_at_all(world: World) -> None:
    world = demo(world)
    order = await world.buy(card=CARD)
    await consent.confirm_email(world.app, order)
    await open_file(world, order)
    await world.settle()

    dispute = await dispute_of(world, order)
    assert (dispute.stage, dispute.status) == (Stage.SUBMITTED, "won")
    assert dispute.packet is not None and dispute.packet.startswith(b"%PDF")
    assert await dispute_entries(world) == STAGES
    evidence = world.stripe.state.disputes[dispute.stripe_id]["evidence"]
    assert evidence["uncategorized_text"] == "winning_evidence"
    assert "203.0.113.0/24" in evidence["access_activity_log"]
    assert evidence["receipt"] in world.stripe.state.files


async def test_invented_sentences_never_reach_the_packet(world: World) -> None:
    world = demo(world)
    order = await world.buy(card=CARD)
    async with world.app.sessions() as db:
        placed = await db.scalar(select(LedgerEntry).where(LedgerEntry.kind == "order.placed"))
    assert placed is not None
    model = ScriptedModel(
        {
            "plan": {"ranked": [], "gaps": []},
            "narrative": {
                "text": f"The order total was $19.00. [E:{placed.seq}] "
                "The buyer phoned us to say thanks. "
                "The buyer opened the file nine times. [E:999]"
            },
        }
    )
    world = replace(world, app=replace(world.app, model=model))
    await world.settle()
    dispute = await dispute_of(world, order)
    assert dispute.verifier_report is not None
    assert (dispute.verifier_report["kept"], dispute.verifier_report["dropped"]) == (1, 2)
    assert dispute.status == "won"


async def test_outside_demo_mode_evidence_waits_until_the_deadline_is_near(world: World) -> None:
    order = await world.buy(card=CARD)
    await world.settle()
    assert (await dispute_of(world, order)).stage == Stage.UPLOADED
    world.clock.advance(days=5)
    await world.settle()
    assert (await dispute_of(world, order)).stage == Stage.UPLOADED
    world.clock.advance(days=1, minutes=5)
    await world.settle()
    assert (await dispute_of(world, order)).stage == Stage.SUBMITTED


async def test_an_open_dispute_freezes_the_payout(world: World) -> None:
    order = await world.buy(card=CARD)
    await world.settle()
    async with world.app.sessions() as db:
        hold = await db.get_one(PayoutHold, order.id)
    assert hold.tier == Tier.HOLD
    assert hold.due_at is None
    assert "open_dispute" in hold.reasons


async def test_a_lost_dispute_takes_the_creator_share_back(world: World) -> None:
    world = demo(world, simulated_dispute_text="losing_evidence")
    order = await world.buy(card=CARD)
    async with world.app.sessions.begin() as db:
        # The payout had already gone out before the bank complained.
        transfer = await world.app.payments.transfer(
            charge_id=order.charge_id or "",
            account="acct_sim_cr_meera",
            amount=1710,
            currency="usd",
            order_id=order.id,
            key=f"transfer:{order.id}",
        )
        db.add(
            Transfer(
                order_id=order.id,
                stripe_id=transfer,
                amount=1710,
                reversed=0,
                created_at=world.clock(),
            )
        )
    await world.settle()
    assert (await dispute_of(world, order)).status == "lost"
    async with world.app.sessions() as db:
        row = await db.get_one(Transfer, order.id)
    assert row.reversed == 1710


async def test_a_dispute_for_the_wrong_reason_uses_its_own_playbook(world: World) -> None:
    world = demo(world)
    order = await world.buy(card="pm_card_createDisputeProductNotReceived")
    await open_file(world, order)
    await world.settle()
    dispute = await dispute_of(world, order)
    assert dispute.reason == "product_not_received"
    assert "service_documentation" in dispute.files
