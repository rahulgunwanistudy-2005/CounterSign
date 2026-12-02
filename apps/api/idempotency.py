"""Run a POST once per key. The saved answer is replayed for repeats."""

import hashlib
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from packages.application.app import App
from packages.storage.models import IdempotencyRecord

MAX_KEY = 255
IN_FLIGHT_SECONDS = 60

type Reply = tuple[int, dict[str, Any]]


class IdempotencyError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


async def run_once(
    app: App, request: Request, scope: str, work: Callable[[], Awaitable[Reply]]
) -> JSONResponse:
    key = request.headers.get("idempotency-key", "")
    if not 1 <= len(key) <= MAX_KEY:
        raise IdempotencyError(400, "idempotency_key_required", "Send an Idempotency-Key header")
    request_hash = hashlib.sha256(
        f"{request.method} {request.url.path}\n".encode() + await request.body()
    ).hexdigest()
    if (saved := await _reserve(app, scope, key, request_hash)) is not None:
        status, body = saved
        return JSONResponse(body, status, {"Idempotency-Key": key, "Idempotent-Replayed": "true"})
    try:
        status, body = await work()
    except BaseException:
        await _forget(app, scope, key)
        raise
    async with app.sessions.begin() as db:
        await db.execute(
            update(IdempotencyRecord)
            .where(IdempotencyRecord.scope == scope, IdempotencyRecord.key == key)
            .values(status_code=status, response=body)
        )
    return JSONResponse(body, status, {"Idempotency-Key": key})


async def _reserve(app: App, scope: str, key: str, request_hash: str) -> Reply | None:
    """Claim the key, or return the saved reply. Raises when the key cannot be used."""
    now = app.now()
    async with app.sessions.begin() as db:
        claimed = await db.scalar(
            insert(IdempotencyRecord)
            .values(scope=scope, key=key, request_hash=request_hash, created_at=now)
            .on_conflict_do_nothing()
            .returning(IdempotencyRecord.key)
        )
        if claimed is not None:
            return None
        row = await db.scalar(
            select(IdempotencyRecord)
            .where(IdempotencyRecord.scope == scope, IdempotencyRecord.key == key)
            .with_for_update()
        )
        if row is None:
            raise IdempotencyError(409, "idempotency_in_flight", "Try again")
        if row.request_hash != request_hash:
            raise IdempotencyError(
                422, "idempotency_conflict", "This key was used for a different request"
            )
        if row.status_code is not None:
            return row.status_code, row.response or {}
        if now - row.created_at < timedelta(seconds=IN_FLIGHT_SECONDS):
            raise IdempotencyError(
                409, "idempotency_in_flight", "The first request is still running"
            )
        # The process that held this key died. Checkout itself is safe to run again.
        row.created_at = now
        return None


async def _forget(app: App, scope: str, key: str) -> None:
    async with app.sessions.begin() as db:
        await db.execute(
            delete(IdempotencyRecord).where(
                IdempotencyRecord.scope == scope, IdempotencyRecord.key == key
            )
        )
