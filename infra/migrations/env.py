import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from packages.storage.database import build_engine, require_database_url
from packages.storage.outbox import metadata


def migrate(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=metadata,
        include_schemas=True,
        version_table="countersign_alembic_version",
    )
    with context.begin_transaction():
        context.run_migrations()


async def run() -> None:
    engine = build_engine(require_database_url())
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


asyncio.run(run())
