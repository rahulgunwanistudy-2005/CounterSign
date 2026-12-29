from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine

from packages.storage.database import build_engine
from tests.support.world import TEST_DATABASE, World, fresh_world


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = build_engine(TEST_DATABASE)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def world(engine: AsyncEngine) -> AsyncIterator[World]:
    async for value in fresh_world(engine):
        yield value
