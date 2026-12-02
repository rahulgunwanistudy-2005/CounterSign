"""Durable job queue in Postgres.

Jobs are written in the same transaction as the state change that needs them. A worker
leases a job, runs it, and marks it done only while it still holds the lease, so a crashed
worker's job is picked up again and two workers never complete the same job.
"""

import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from opentelemetry.propagate import inject
from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from packages.storage.database import Sessions
from packages.storage.models import OutboxJob

LEASE = timedelta(seconds=90)
MAX_ATTEMPTS = 12
MAX_BACKOFF_SECONDS = 300


@dataclass(frozen=True, slots=True)
class Job:
    id: int
    kind: str
    payload: dict[str, Any]
    attempts: int
    traceparent: str | None


type Handler = Callable[[dict[str, Any]], Awaitable[None]]


async def enqueue(
    session: AsyncSession,
    kind: str,
    payload: dict[str, Any],
    *,
    run_at: datetime,
    dedupe_key: str | None = None,
) -> None:
    """Add a job to the caller's transaction. A repeated dedupe key is ignored."""
    carrier: dict[str, str] = {}
    inject(carrier)
    await session.execute(
        insert(OutboxJob)
        .values(
            kind=kind,
            payload=payload,
            run_at=run_at,
            dedupe_key=dedupe_key,
            traceparent=carrier.get("traceparent"),
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
    )


async def claim(sessions: Sessions, worker_id: str, now: datetime) -> Job | None:
    async with sessions.begin() as session:
        row = await session.scalar(
            select(OutboxJob)
            .where(
                OutboxJob.done_at.is_(None),
                OutboxJob.failed_at.is_(None),
                OutboxJob.run_at <= now,
                or_(OutboxJob.locked_until.is_(None), OutboxJob.locked_until < now),
            )
            .order_by(OutboxJob.run_at, OutboxJob.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            return None
        row.locked_by = worker_id
        row.locked_until = now + LEASE
        row.attempts += 1
        return Job(row.id, row.kind, row.payload, row.attempts, row.traceparent)


async def complete(sessions: Sessions, job: Job, worker_id: str, now: datetime) -> bool:
    """False means the lease was lost to another worker."""
    return await _finish(sessions, job, worker_id, {"done_at": now, "last_error": None})


async def retry(sessions: Sessions, job: Job, worker_id: str, now: datetime, error: str) -> bool:
    values: dict[str, Any] = {"last_error": error[:1000]}
    if job.attempts >= MAX_ATTEMPTS:
        values["failed_at"] = now
    else:
        values["run_at"] = now + backoff(job.attempts)
    return await _finish(sessions, job, worker_id, values)


async def _finish(sessions: Sessions, job: Job, worker_id: str, values: dict[str, Any]) -> bool:
    async with sessions.begin() as session:
        result = await session.scalar(
            update(OutboxJob)
            .where(OutboxJob.id == job.id, OutboxJob.locked_by == worker_id)
            .values(locked_by=None, locked_until=None, **values)
            .returning(OutboxJob.id)
        )
    return result is not None


def backoff(attempts: int) -> timedelta:
    """Exponential with full jitter."""
    ceiling = min(MAX_BACKOFF_SECONDS, 2**attempts)
    return timedelta(seconds=random.uniform(0.5, ceiling))  # noqa: S311


@dataclass(frozen=True, slots=True)
class QueueStatus:
    ready: int
    failed: int
    oldest_ready: datetime | None


async def queue_status(session: AsyncSession, now: datetime) -> QueueStatus:
    waiting = (
        OutboxJob.done_at.is_(None) & OutboxJob.failed_at.is_(None) & (OutboxJob.run_at <= now)
    )
    row = (
        await session.execute(
            select(
                func.count().filter(waiting),
                func.count().filter(OutboxJob.failed_at.is_not(None)),
                func.min(OutboxJob.run_at).filter(waiting),
            )
        )
    ).one()
    return QueueStatus(row[0], row[1], row[2])
