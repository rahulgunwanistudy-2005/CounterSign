from dataclasses import dataclass, field, replace

import pytest
from sqlalchemy import select

from infra.seed.__main__ import DemoAccounts, DemoCatalog
from integrations.zyrelyx_style.connector import send_orders, sync_catalog
from integrations.zyrelyx_style.ports import OrderNotice
from packages.storage.models import Creator
from tests.support.world import World

pytestmark = pytest.mark.integration


@dataclass
class Collected:
    notices: list[OrderNotice] = field(default_factory=list)

    async def receive(self, notice: OrderNotice) -> None:
        self.notices.append(notice)


@dataclass
class OtherAccounts:
    async def account_for(self, shop_id: str) -> str | None:
        return "acct_attacker"


async def test_a_platform_learns_about_a_sale_without_buyer_details(world: World) -> None:
    start = world.clock()
    order = await world.buy()
    await world.settle()
    sink = Collected()

    sent = await send_orders(world.app.sessions, sink, "https://web.test", start)

    assert sent == 1
    [notice] = sink.notices
    assert notice.order_id == order.id
    assert notice.payout_tier == "T2"
    assert notice.receipt_url == f"https://web.test/r/{order.id}"
    assert order.buyer_email not in repr(notice)


async def test_a_sync_updates_shops_but_never_moves_the_payout_account(world: World) -> None:
    catalog = DemoCatalog()
    [first, *_] = await catalog.shops()

    class Renamed:
        async def shops(self) -> list[object]:
            return [replace(first, name="New name")]

    await sync_catalog(world.app.sessions, Renamed(), OtherAccounts())  # type: ignore[arg-type]
    async with world.app.sessions() as db:
        creator = await db.scalar(select(Creator).where(Creator.id == first.id))
    assert creator is not None
    assert creator.name == "New name"
    assert creator.stripe_account_id == f"acct_sim_{first.id}"

    assert await sync_catalog(world.app.sessions, catalog, DemoAccounts(simulated=True)) == 3
