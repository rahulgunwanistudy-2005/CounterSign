"""The Razorpay simulator keeps its state in Postgres, so a restart does not lose payments."""

import pytest

from packages.application.app import build_app
from tests.support.world import World

pytestmark = pytest.mark.integration


async def test_a_restart_still_knows_the_held_transfer(world: World) -> None:
    order = await world.buy("pixelpatch", "coach-canva-templates")
    payment_id = order["payment"]["razorpay_payment_id"]

    restarted = build_app(world.app.settings, world.app.sessions, now=world.clock)
    transfers = await restarted.rails.transfers(payment_id)

    assert len(transfers) == 1
    assert transfers[0].on_hold
    await restarted.rails.release(transfers[0].id)
    again = build_app(world.app.settings, world.app.sessions, now=world.clock)
    assert not (await again.rails.transfers(payment_id))[0].on_hold


async def test_without_a_store_nothing_is_written(world: World) -> None:
    from packages.razorpay.simulator import Simulator

    simulator = Simulator()
    await simulator.load()
    await simulator.save()
    assert simulator.state.orders == {}
