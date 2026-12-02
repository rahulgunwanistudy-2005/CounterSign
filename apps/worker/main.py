import asyncio
import logging
import signal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from packages.storage.database import build_engine, require_database_url
from packages.storage.outbox import process_probe

logger = logging.getLogger(__name__)


async def run_worker(engine: AsyncEngine, stop: asyncio.Event, *, poll_seconds: float = 2) -> None:
    while not stop.is_set():
        try:
            if await process_probe(engine):
                logger.info("Worker probe processed")
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.warning("Worker could not poll the database (%s)", type(exc).__name__)

        try:
            await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
        except TimeoutError:
            continue


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    engine = build_engine(require_database_url())
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop.set)
    try:
        await run_worker(engine, stop)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
