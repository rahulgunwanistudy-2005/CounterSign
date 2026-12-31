import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from packages.settings import Settings
from packages.storage.database import build_engine
from packages.storage.models import SCHEMA, Base

# The version table lives in our own schema, so the database role needs no rights on public
# (Supabase gives a new role none). Databases made before this kept it in public: move it.
MOVE_OLD_VERSION_TABLE = f"""
DO $$ BEGIN
    IF to_regclass('public.countersign_alembic_version') IS NOT NULL
       AND to_regclass('{SCHEMA}.countersign_alembic_version') IS NULL THEN
        ALTER TABLE public.countersign_alembic_version SET SCHEMA {SCHEMA};
    END IF;
END $$
"""


def migrate(connection: Connection) -> None:
    connection.exec_driver_sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    connection.exec_driver_sql(MOVE_OLD_VERSION_TABLE)
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_schemas=True,
        include_name=lambda name, kind, _: kind != "schema" or name == SCHEMA,
        version_table="countersign_alembic_version",
        version_table_schema=SCHEMA,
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
