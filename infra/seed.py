import asyncio

from packages.storage.database import build_engine, require_database_url
from packages.storage.outbox import enqueue_probe


async def main() -> None:
    engine = build_engine(require_database_url())
    try:
        await enqueue_probe(engine)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
