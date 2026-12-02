from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine

from packages.settings import Settings
from packages.storage.database import build_engine
from tests.support.world import (
    TEST_DATABASE,
    Simulator,
    World,
    fresh_world,
    local_settings,
    run_simulator,
)


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = build_engine(TEST_DATABASE)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="session")
async def simulator() -> AsyncIterator[Simulator]:
    async with run_simulator() as running:
        yield running


@pytest.fixture
def settings(simulator: Simulator) -> Settings:
    return local_settings(simulator)


@pytest_asyncio.fixture
async def world(engine: AsyncEngine, simulator: Simulator, settings: Settings) -> World:
    return await fresh_world(engine, simulator, settings)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--write-fixture", action="store_true", help="refresh the TypeScript fixture")
