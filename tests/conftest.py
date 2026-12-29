import os
from collections.abc import AsyncIterator

import pytest_asyncio
from hypothesis import settings
from sqlalchemy.ext.asyncio import AsyncEngine

from packages.storage.database import build_engine
from tests.support.world import TEST_DATABASE, World, fresh_world

# `make check` runs a quick profile; `make evals` reruns every property with many more cases.
settings.register_profile("check", max_examples=60, deadline=None)
settings.register_profile("eval", max_examples=1000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "check"))


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = build_engine(TEST_DATABASE)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def world(engine: AsyncEngine) -> AsyncIterator[World]:
    async for value in fresh_world(engine):
        yield value
