"""Everything a use case needs, wired once at startup and replaced freely in tests."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from packages.application.mail import Mailer, build_mailer
from packages.llm import providers
from packages.llm.budget import RequestBudget
from packages.llm.openai_compatible import OpenAICompatibleModel
from packages.llm.port import NoModel, StructuredModel
from packages.settings import Settings
from packages.storage.database import Sessions
from packages.stripe_adapter.gateway import PaymentGateway, StripeGateway


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class App:
    settings: Settings
    sessions: Sessions
    payments: PaymentGateway
    model: StructuredModel
    mailer: Mailer
    now: Callable[[], datetime] = utc_now


def build_app(settings: Settings, sessions: Sessions) -> App:
    return App(
        settings=settings,
        sessions=sessions,
        payments=StripeGateway(settings.stripe_secret_key, settings.stripe_api_base),
        model=build_model(settings),
        mailer=build_mailer(settings),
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
