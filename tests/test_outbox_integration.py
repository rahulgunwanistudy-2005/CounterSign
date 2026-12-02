import asyncio
import os

import pytest

from packages.storage.database import build_engine
from packages.storage.outbox import enqueue_probe, probe_status, process_probe


def test_probe_is_durable_and_only_one_worker_claims_it() -> None:
    database_url = os.environ.get("COUNTERSIGN_TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("Set COUNTERSIGN_TEST_DATABASE_URL to a fresh, migrated test database")

    async def run() -> None:
        engine = build_engine(database_url)
        try:
            assert await probe_status(engine) == "missing"
            await asyncio.gather(enqueue_probe(engine), enqueue_probe(engine))
            assert await probe_status(engine) == "pending"
            claims = await asyncio.gather(process_probe(engine), process_probe(engine))
            assert claims.count(True) == 1
            await enqueue_probe(engine)
            assert await probe_status(engine) == "processed"
            assert not await process_probe(engine)
        finally:
            await engine.dispose()

    asyncio.run(run())
