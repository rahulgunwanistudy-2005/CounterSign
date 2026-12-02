from typing import Literal

from sqlalchemy import Column, DateTime, MetaData, String, Table, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

SCHEMA = "countersign"
PROBE_ID = "gate-0-worker-probe"
metadata = MetaData(schema=SCHEMA)
outbox = Table(
    "outbox",
    metadata,
    Column("id", String(128), primary_key=True),
    Column("kind", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("processed_at", DateTime(timezone=True)),
)


async def enqueue_probe(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            insert(outbox).values(id=PROBE_ID, kind="gate_0_probe").on_conflict_do_nothing()
        )


async def process_probe(engine: AsyncEngine) -> bool:
    async with engine.begin() as connection:
        job = await connection.scalar(
            select(outbox.c.id)
            .where(outbox.c.id == PROBE_ID, outbox.c.processed_at.is_(None))
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return False
        await connection.execute(
            update(outbox).where(outbox.c.id == job).values(processed_at=func.now())
        )
    return True


async def probe_status(engine: AsyncEngine) -> Literal["missing", "pending", "processed"]:
    async with engine.connect() as connection:
        result = await connection.execute(
            select(outbox.c.processed_at).where(outbox.c.id == PROBE_ID)
        )
        row = result.one_or_none()
    if row is None:
        return "missing"
    return "pending" if row.processed_at is None else "processed"
