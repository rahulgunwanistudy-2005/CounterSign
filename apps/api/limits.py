"""Abuse limits. Counters live in memory because the API runs as one process."""

import hashlib
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass, field

from fastapi import HTTPException, Request
from sqlalchemy.dialects.postgresql import insert

from packages.application import tokens
from packages.application.app import App
from packages.storage.models import DailyCounter

MAX_TRACKED = 20_000
WORK_BITS = 14


def client_address(request: Request) -> str | None:
    """The proxy header is only trusted when the host that sets it is configured."""
    app: App = request.app.state.countersign
    header = app.settings.client_ip_header
    if header and (value := request.headers.get(header)):
        return value.split(",")[0].strip()
    return request.client.host if request.client else None


@dataclass
class RateLimiter:
    """Token bucket per (bucket name, client)."""

    _state: OrderedDict[tuple[str, str], tuple[float, float]] = field(default_factory=OrderedDict)

    def allow(self, name: str, client: str, *, per_minute: int) -> float:
        """Return 0 when allowed, otherwise the seconds to wait."""
        now = time.monotonic()
        key = (name, client)
        level, seen = self._state.pop(key, (float(per_minute), now))
        level = min(per_minute, level + (now - seen) * per_minute / 60)
        wait = 0.0 if level >= 1 else (1 - level) * 60 / per_minute
        self._state[key] = (level if wait else level - 1, now)
        while len(self._state) > MAX_TRACKED:
            self._state.popitem(last=False)
        return wait


def wait_for(request: Request, name: str, *, per_minute: int) -> int:
    """Whole seconds this client must wait, or 0."""
    limiter: RateLimiter = request.app.state.limiter
    wait = limiter.allow(name, client_address(request) or "unknown", per_minute=per_minute)
    return int(wait) + 1 if wait else 0


def limit(request: Request, name: str, *, per_minute: int) -> None:
    if wait := wait_for(request, name, per_minute=per_minute):
        raise HTTPException(429, "Too many requests. Try again soon.", {"Retry-After": str(wait)})


async def spend_daily(app: App, name: str, maximum: int) -> bool:
    """Count one use against today's cap. Works across processes."""
    day = app.now().date().isoformat()
    async with app.sessions.begin() as db:
        used = await db.scalar(
            insert(DailyCounter)
            .values(day=day, name=name, count=1)
            .on_conflict_do_update(
                index_elements=["day", "name"],
                set_={"count": DailyCounter.count + 1},
                where=DailyCounter.count < maximum,
            )
            .returning(DailyCounter.count)
        )
    return used is not None


@dataclass
class ProofOfWork:
    """A small puzzle the demo page solves, so scripts cannot drain the demo for free."""

    _used: OrderedDict[str, None] = field(default_factory=OrderedDict)

    def issue(self, app: App) -> str:
        return tokens.issue(app.settings, tokens.TokenKind.PUZZLE, secrets.token_hex(8), app.now())

    def accept(self, app: App, challenge: str, answer: str) -> bool:
        if challenge in self._used:
            return False
        if tokens.read(app.settings, tokens.TokenKind.PUZZLE, challenge, app.now()) is None:
            return False
        digest = hashlib.sha256(f"{challenge}.{answer}".encode()).digest()
        if int.from_bytes(digest[:4]) >> (32 - WORK_BITS):
            return False
        self._used[challenge] = None
        while len(self._used) > MAX_TRACKED:
            self._used.popitem(last=False)
        return True
