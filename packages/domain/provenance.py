"""Provenance labels. Money functions accept Trusted values only, and mypy enforces it.

Untrusted values have no path to Trusted: the only constructors for Trusted facts read the
ledger, Stripe or creator settings (see packages/application/trusted_facts.py).
"""

from dataclasses import dataclass
from enum import StrEnum


class TrustedSource(StrEnum):
    LEDGER = "ledger"
    STRIPE = "stripe"
    CREATOR_SETTINGS = "creator_settings"
    ORDER_TOKEN = "order_token"  # noqa: S105 (a label, not a secret)


@dataclass(frozen=True, slots=True)
class Trusted[T]:
    value: T
    source: TrustedSource


@dataclass(frozen=True, slots=True)
class Untrusted[T]:
    """Came from a buyer, a buyer's agent or a model reading their text."""

    value: T
    source: str = "untrusted_agent_text"
