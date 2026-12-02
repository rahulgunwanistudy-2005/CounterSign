"""Real Postgres, the real Stripe adapter, a local Stripe simulator and a clock we control."""

import asyncio
import os
import socket
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
import uvicorn
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from apps.worker.main import run_one
from infra.seed.__main__ import seed
from packages.application import checkout, webhooks
from packages.application.app import App
from packages.application.jobs import build_handlers
from packages.application.mail import Email
from packages.llm.port import NoModel
from packages.settings import Settings
from packages.storage.database import build_engine, build_sessions
from packages.storage.models import SCHEMA, Base, Order
from packages.stripe_adapter.gateway import StripeGateway
from tools.stripe_simulator.server import State, create_simulator

TEST_DATABASE = os.environ.get("TEST_DATABASE_URL", "postgresql://localhost/countersign_test")


class Clock:
    def __init__(self) -> None:
        self.offset = timedelta()

    def __call__(self) -> datetime:
        return datetime.now(UTC) + self.offset

    def advance(self, **by: float) -> None:
        self.offset += timedelta(**by)


@dataclass
class Inbox:
    emails: list[Email] = field(default_factory=list)

    async def send(self, email: Email) -> bool:
        self.emails.append(email)
        return True


@dataclass
class Simulator:
    base: str
    state: State
    events: list[tuple[bytes, str]] = field(default_factory=list)


@dataclass
class World:
    """Everything a test drives. `settle` runs webhooks and jobs until nothing is left."""

    app: App
    clock: Clock
    stripe: Simulator
    inbox: Inbox

    async def deliver_webhooks(self) -> None:
        await asyncio.sleep(0.02)
        while self.stripe.events:
            payload, signature = self.stripe.events.pop(0)
            assert await webhooks.receive(self.app, payload, signature)

    async def run_jobs(self, worker: str = "test-worker") -> int:
        handlers, ran = build_handlers(self.app), 0
        while await run_one(self.app.sessions, handlers, worker, self.clock):
            ran += 1
        return ran

    async def settle(self) -> None:
        for _ in range(20):
            await self.deliver_webhooks()
            if not await self.run_jobs() and not self.stripe.events:
                return
        raise AssertionError("the system did not settle")

    async def buy(
        self,
        *product_ids: str,
        card: str = "pm_card_visa",
        email: str = "buyer@example.com",
        caller: checkout.Caller = checkout.Caller("web", None),  # noqa: B008
        **extra: Any,
    ) -> Order:
        session = await checkout.create(
            self.app, caller, product_ids or ("pr_exam_planner",), buyer={"email": email}
        )
        return await checkout.complete(self.app, caller, session.id, payment_token=card, **extra)


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = build_engine(TEST_DATABASE)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="session")
async def simulator() -> AsyncIterator[Simulator]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    simulator = Simulator(f"http://127.0.0.1:{port}", State())

    async def deliver(payload: bytes, signature: str) -> None:
        simulator.events.append((payload, signature))

    app = create_simulator("whsec_local", deliver)
    simulator.state = app.state.stripe
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    yield simulator
    server.should_exit = True
    await task


@pytest.fixture
def settings(simulator: Simulator) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        stripe_api_base=simulator.base,
        web_url="https://shop.test",
        api_url="https://api.test",
    )


@pytest_asyncio.fixture
async def world(
    engine: AsyncEngine, simulator: Simulator, settings: Settings
) -> AsyncIterator[World]:
    tables = ", ".join(f'{SCHEMA}."{table.name}"' for table in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        await connection.execute(text("SET LOCAL session_replication_role = replica"))
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
    simulator.events.clear()
    simulator.state.faults.clear()
    sessions = build_sessions(engine)
    await seed(sessions, simulated=True)
    clock, inbox = Clock(), Inbox()
    app = App(
        settings=settings,
        sessions=sessions,
        payments=StripeGateway(settings.stripe_secret_key, settings.stripe_api_base),
        model=NoModel(),
        mailer=inbox,
        now=clock,
    )
    yield World(app, clock, simulator, inbox)


def with_settings(world: World, **changes: Any) -> World:
    settings = world.app.settings.model_copy(update=changes)
    return replace(world, app=replace(world.app, settings=settings))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--write-fixture", action="store_true", help="refresh the TypeScript fixture")
