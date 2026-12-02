"""What a creator platform has to provide for Countersign to sit behind its storefronts.

The shape follows the public description of creator commerce platforms like Zyrelyx: shops with
digital products, protected payouts and a percentage fee. It says nothing about how any real
platform works inside.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Product:
    id: str
    title: str
    description: str
    unit_amount: int
    currency: str
    filename: str
    content: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class RefundTerms:
    text: str
    window_days: int
    auto_limit: int
    refund_on_early_fraud_warning: bool


@dataclass(frozen=True, slots=True)
class Shop:
    id: str
    handle: str
    name: str
    bio: str
    refunds: RefundTerms
    products: tuple[Product, ...]


@dataclass(frozen=True, slots=True)
class OrderNotice:
    """What the platform learns about a sale. Buyer details stay in Countersign."""

    order_id: str
    shop_id: str
    channel: str
    amount: int
    refunded: int
    currency: str
    paid_at: datetime
    consent: str
    payout_tier: str
    payout_at: datetime | None
    receipt_url: str


class CatalogSource(Protocol):
    async def shops(self) -> Sequence[Shop]: ...


class PayoutAccount(Protocol):
    async def account_for(self, shop_id: str) -> str | None:
        """The shop's connected Stripe account, or None when it has not been set up."""
        ...


class OrderSink(Protocol):
    async def receive(self, notice: OrderNotice) -> None:
        """Called at least once per order, so it must accept repeats."""
        ...
