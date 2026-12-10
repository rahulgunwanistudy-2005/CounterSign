"""A fresh copy of the system for each measurement: real Postgres and the Stripe simulator."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace

from sqlalchemy import select

from packages.application import fulfillment, tokens
from packages.application.app import build_model
from packages.llm.bounded import BoundedModel
from packages.llm.port import StructuredModel
from packages.settings import Settings
from packages.storage.database import build_engine
from packages.storage.models import Delivery, Order
from tests.support.world import (
    TEST_DATABASE,
    World,
    fresh_world,
    local_settings,
    run_simulator,
    with_settings,
)

SETUP = "Local Postgres and the local Stripe simulator, one process."


@asynccontextmanager
async def open_world() -> AsyncIterator[World]:
    engine = build_engine(TEST_DATABASE)
    try:
        async with run_simulator() as simulator:
            world = await fresh_world(engine, simulator, local_settings(simulator))
            yield with_settings(world, demo_mode=True)
    finally:
        await engine.dispose()


def with_model(world: World, model: StructuredModel) -> World:
    return replace(world, app=replace(world.app, model=model))


def configured_model() -> BoundedModel | None:
    """The configured model, if any. Measurements that need a model are skipped without one."""
    model = build_model(Settings())
    return model if isinstance(model, BoundedModel) else None


async def open_file(world: World, order: Order) -> None:
    async with world.app.sessions() as db:
        delivery = await db.scalar(select(Delivery).where(Delivery.order_id == order.id))
    assert delivery is not None
    link = tokens.issue(world.app.settings, tokens.TokenKind.DOWNLOAD, delivery.id, world.clock())
    assert await fulfillment.open_download(
        world.app, link, address="203.0.113.77", user_agent="eval browser"
    )
