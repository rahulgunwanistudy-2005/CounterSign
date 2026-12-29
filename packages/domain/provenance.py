"""Provenance labels. Money functions accept Trusted values only, and mypy enforces it.

Untrusted values come from a buyer, a creator's free text read by a model, or any model output.
There is one narrow road from Untrusted to a claim the refund rule may read: grounding, where
fixed code re-reads the exact words a model pointed at (see packages/domain/grounding.py).
Everything else that is Trusted is built in packages/application/trusted_facts.py.
"""

from dataclasses import dataclass
from enum import StrEnum


class TrustedSource(StrEnum):
    LEDGER = "ledger"
    RAZORPAY = "razorpay"
    CREATOR_SETTINGS = "creator_settings"
    PLATFORM_POLICY = "platform_policy"
    # The listing as it was frozen and hashed at the sale.
    LISTING = "listing_snapshot"
    # Our own code counting the exact bytes that were delivered.
    INSPECTION = "inspection"
    ORDER_TOKEN = "order_token"  # noqa: S105 (a label, not a secret)


@dataclass(frozen=True, slots=True)
class Trusted[T]:
    value: T
    source: TrustedSource


@dataclass(frozen=True, slots=True)
class Untrusted[T]:
    """Came from a buyer, a creator's text read by a model, or a model."""

    value: T
    source: str = "untrusted_text"
