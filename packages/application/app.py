"""Everything a use case needs, wired once at startup and replaced freely in tests."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from packages.llm import providers
from packages.llm.budget import RequestBudget
from packages.llm.openai_compatible import OpenAICompatibleModel
from packages.llm.port import NoModel, StructuredModel
from packages.razorpay.gateway import PaymentRails, RazorpayClient
from packages.razorpay.simulator import KEY_ID, KEY_SECRET, WEBHOOK_SECRET, Simulator
from packages.settings import Settings
from packages.storage.database import Sessions
from packages.storage.models import SimulatorState


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class App:
    settings: Settings
    sessions: Sessions
    rails: PaymentRails
    model: StructuredModel
    # Present only when no Razorpay keys are set.
    simulator: Simulator | None = None
    now: Callable[[], datetime] = utc_now

    @property
    def webhook_secret(self) -> str:
        return WEBHOOK_SECRET if self.simulator else self.settings.razorpay_webhook_secret


class SimulatorStore:
    """One row in Postgres holds the simulator's state between restarts and processes."""

    def __init__(self, sessions: Sessions) -> None:
        self.sessions = sessions

    async def load(self) -> dict[str, Any] | None:
        async with self.sessions() as db:
            found: dict[str, Any] | None = await db.scalar(
                select(SimulatorState.state).where(SimulatorState.id == 1)
            )
        return found

    async def save(self, state: dict[str, Any]) -> None:
        async with self.sessions.begin() as db:
            await db.execute(
                insert(SimulatorState)
                .values(id=1, state=state)
                .on_conflict_do_update(index_elements=["id"], set_={"state": state})
            )


def build_app(settings: Settings, sessions: Sessions, now: Callable[[], datetime] = utc_now) -> App:
    simulator: Simulator | None = None
    if settings.payments_are_simulated:
        simulator = Simulator(now, SimulatorStore(sessions))
        rails: PaymentRails = RazorpayClient(
            KEY_ID,
            KEY_SECRET,
            "http://razorpay.simulator",
            transport=httpx.ASGITransport(app=simulator.api),
            simulated=True,
        )
    else:
        rails = RazorpayClient(
            settings.razorpay_key_id, settings.razorpay_key_secret, settings.razorpay_api_base
        )
    return App(
        settings=settings,
        sessions=sessions,
        rails=rails,
        model=build_model(settings),
        simulator=simulator,
        now=now,
    )


def build_model(settings: Settings) -> StructuredModel:
    endpoint = providers.choose(settings)
    if endpoint is None:
        return NoModel()
    budget = RequestBudget(settings.llm_requests_per_minute)
    if not endpoint.base_url:
        from packages.llm.gemini import GeminiModel

        return GeminiModel(settings, endpoint, budget)
    return OpenAICompatibleModel(settings, endpoint, budget)
