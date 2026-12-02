"""Runs queued jobs. Any number of workers can run at once."""

import asyncio
import contextlib
import logging
import secrets
import signal
from collections.abc import Callable
from datetime import datetime

from opentelemetry import trace
from opentelemetry.propagate import extract
from sqlalchemy.exc import SQLAlchemyError

from packages.application import telemetry
from packages.application.app import build_app
from packages.application.jobs import build_handlers
from packages.settings import Settings
from packages.storage import outbox
from packages.storage.database import Sessions, build_engine, build_sessions

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)
JOB_TIMEOUT_SECONDS = outbox.LEASE.total_seconds() - 10


async def run_one(
    sessions: Sessions,
    handlers: dict[str, outbox.Handler],
    worker_id: str,
    now: Callable[[], datetime],
) -> bool:
    """Run one ready job. Returns False when the queue has nothing to do."""
    job = await outbox.claim(sessions, worker_id, now())
    if job is None:
        return False
    parent = extract({"traceparent": job.traceparent} if job.traceparent else {})
    with tracer.start_as_current_span(f"job {job.kind}", context=parent) as span:
        span.set_attribute("job.attempt", job.attempts)
        try:
            # Stop before the lease ends, so a slow job never overlaps its own retry.
            async with asyncio.timeout(JOB_TIMEOUT_SECONDS):
                await handlers[job.kind](job.payload)
        except Exception as exc:
            logger.warning(
                "job failed kind=%s attempt=%s error=%s", job.kind, job.attempts, type(exc).__name__
            )
            span.set_status(trace.StatusCode.ERROR, type(exc).__name__)
            await outbox.retry(sessions, job, worker_id, now(), f"{type(exc).__name__}: {exc}")
        else:
            await outbox.complete(sessions, job, worker_id, now())
    return True


async def run_worker(
    sessions: Sessions,
    handlers: dict[str, outbox.Handler],
    now: Callable[[], datetime],
    stop: asyncio.Event,
    *,
    poll_seconds: float = 0.5,
) -> None:
    worker_id = f"worker-{secrets.token_hex(4)}"
    while not stop.is_set():
        try:
            if await run_one(sessions, handlers, worker_id, now):
                continue
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.warning("worker could not reach the database (%s)", type(exc).__name__)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=poll_seconds)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    engine = build_engine(settings.database_url)
    sessions = build_sessions(engine)
    app = build_app(settings, sessions)
    spans = telemetry.configure("countersign-worker")
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop.set)
    try:
        async with spans.flushing(sessions):
            await run_worker(sessions, build_handlers(app), app.now, stop)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
