"""Traces that stay with the product: every span is also saved next to the order."""

import asyncio
import contextlib
from collections import deque
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor, TracerProvider
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from packages.storage.database import Sessions
from packages.storage.models import TraceSpan

FLUSH_SECONDS = 0.5
MAX_BUFFERED = 5_000


class SpanBuffer(SpanProcessor):
    """Finished spans wait here until the flusher writes them. Old spans drop first."""

    def __init__(self) -> None:
        self._spans: deque[ReadableSpan] = deque(maxlen=MAX_BUFFERED)

    def on_end(self, span: ReadableSpan) -> None:
        self._spans.append(span)

    async def flush(self, sessions: Sessions) -> None:
        rows = []
        while self._spans:
            rows.append(_to_row(self._spans.popleft()))
        if rows:
            async with sessions.begin() as db:
                await db.execute(insert(TraceSpan).values(rows).on_conflict_do_nothing())

    @contextlib.asynccontextmanager
    async def flushing(self, sessions: Sessions) -> AsyncIterator[None]:
        async def loop() -> None:
            while True:
                await asyncio.sleep(FLUSH_SECONDS)
                # Losing a trace must never break a sale.
                with contextlib.suppress(SQLAlchemyError, OSError):
                    await self.flush(sessions)

        task = asyncio.create_task(loop())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            with contextlib.suppress(SQLAlchemyError, OSError):
                await self.flush(sessions)


def _to_row(span: ReadableSpan) -> dict[str, Any]:
    context = span.get_span_context()
    start, end = span.start_time or 0, span.end_time or 0
    return {
        "span_id": f"{context.span_id:016x}" if context else "",
        "trace_id": f"{context.trace_id:032x}" if context else "",
        "parent_id": f"{span.parent.span_id:016x}" if span.parent else None,
        "name": span.name,
        "started_at": datetime.fromtimestamp(start / 1e9, UTC),
        "duration_ms": (end - start) / 1e6,
        "status": span.status.status_code.name.lower(),
        "attributes": dict(span.attributes or {}),
    }


_buffer: SpanBuffer | None = None


def configure(service: str) -> SpanBuffer:
    """Install the tracer once per process."""
    global _buffer
    if _buffer is None:
        _buffer = SpanBuffer()
        provider = TracerProvider(resource=Resource.create({"service.name": service}))
        provider.add_span_processor(_buffer)
        trace.set_tracer_provider(provider)
    return _buffer
