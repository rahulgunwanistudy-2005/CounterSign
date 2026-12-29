"""A fresh database, the app with its Razorpay simulator, the HTTP API and a job runner."""

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from apps.api.main import create_api
from apps.worker.main import run_one
from infra.seed.__main__ import linked_account
from infra.seed.catalog import creators
from packages.application import catalog
from packages.application.app import App, build_app
from packages.application.jobs import build_handlers
from packages.settings import Settings
from packages.storage.database import build_sessions

TEST_DATABASE = os.environ.get("TEST_DATABASE_URL", "postgresql://localhost/countersign_test")
TABLES = (
    "access_event",
    "case_step",
    "refund",
    '"case"',
    "delivery",
    "payout",
    '"order"',
    "product_version",
    "product",
    "ledger_chain",
    "outbox",
    "webhook_event",
    "idempotency_record",
    "daily_counter",
    "trace_span",
    "creator",
)


class Clock:
    def __init__(self) -> None:
        self.value = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.value

    def advance(self, **delta: float) -> None:
        self.value += timedelta(**delta)


def local_settings(**overrides: Any) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        DATABASE_URL=TEST_DATABASE,
        demo_mode=True,
        **overrides,
    )


@dataclass
class World:
    app: App
    api: FastAPI
    http: httpx.AsyncClient
    clock: Clock

    async def run_jobs(self, limit: int = 200) -> int:
        """Run ready jobs until none are left. Returns how many ran."""
        handlers = build_handlers(self.app)
        ran = 0
        while ran < limit:
            if self.app.simulator is not None:
                await self.app.simulator.drain()
            if not await run_one(self.app.sessions, handlers, "test-worker", self.app.now):
                if self.app.simulator is not None and self.app.simulator._deliveries:
                    continue
                return ran
            ran += 1
        raise AssertionError("jobs did not settle")

    async def buy(
        self, store: str, product: str, email: str = "asha@example.com"
    ) -> dict[str, Any]:
        started = (
            await self.http.post(
                f"/v1/stores/{store}/products/{product}/checkout", json={"email": email}
            )
        ).json()
        paid = (
            await self.http.post(
                "/sim/razorpay/pay",
                json={"order_id": started["razorpay_order_id"], "vpa": "success@razorpay"},
            )
        ).json()
        confirmed = await self.http.post(f"/v1/orders/{started['order_id']}/confirm", json=paid)
        assert confirmed.status_code == 200, confirmed.text
        return {**started, **confirmed.json(), "payment": paid}

    async def report(self, token: str, note: str, remedy: str = "refund") -> str:
        response = await self.http.post(
            "/v1/buyer/reports",
            json={"note": note, "remedy": remedy},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201, response.text
        case_id: str = response.json()["case_id"]
        return case_id

    async def case(self, case_id: str) -> dict[str, Any]:
        response = await self.http.get(f"/v1/cases/{case_id}")
        assert response.status_code == 200, response.text
        data: dict[str, Any] = response.json()
        return data


async def reset(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("SET LOCAL search_path TO countersign"))
        # The ledger refuses TRUNCATE by design; tests lift that for their own database only.
        await connection.execute(text("ALTER TABLE ledger_entry DISABLE TRIGGER USER"))
        await connection.execute(text("ALTER TABLE ledger_checkpoint DISABLE TRIGGER USER"))
        await connection.execute(
            text(
                f"TRUNCATE {', '.join(TABLES)}, ledger_entry, ledger_checkpoint "
                "RESTART IDENTITY CASCADE"
            )
        )
        await connection.execute(text("ALTER TABLE ledger_entry ENABLE TRIGGER USER"))
        await connection.execute(text("ALTER TABLE ledger_checkpoint ENABLE TRIGGER USER"))


async def fresh_world(engine: AsyncEngine, **overrides: Any) -> AsyncIterator[World]:
    await reset(engine)
    clock = Clock()
    settings = local_settings(**overrides)
    app = build_app(settings, build_sessions(engine), now=clock)
    async with app.sessions.begin() as db:
        for demo in creators():
            creator = await catalog.ensure_creator(
                db,
                handle=demo.handle,
                name=demo.name,
                bio=demo.bio,
                city=demo.city,
                razorpay_account=linked_account(settings, demo.handle, demo.route),
            )
            for item in demo.products:
                await catalog.publish(db, app, creator, item)
    api = create_api(app)
    transport = httpx.ASGITransport(app=api)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield World(app, api, http, clock)
