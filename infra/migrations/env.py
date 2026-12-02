import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from packages.settings import Settings
from packages.storage.database import build_engine
from packages.storage.models import SCHEMA, Base


def migrate(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_schemas=True,
        include_name=lambda name, kind, _: kind != "schema" or name == SCHEMA,
        version_table="countersign_alembic_version",
    )
    with context.begin_transaction():
        context.run_migrations()


async def run() -> None:
    engine = build_engine(Settings().database_url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


asyncio.run(run())
