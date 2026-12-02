"""The only place Trusted values are made. Each one names where it came from."""

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.domain.disputes import CLOSED_STATUSES
from packages.domain.provenance import Trusted, TrustedSource
from packages.domain.refunds import RefundFacts, RefundPolicy
from packages.storage.models import AccessEvent, Creator, Dispute, Order


def refund_policy(settings: dict[str, Any]) -> RefundPolicy:
    return RefundPolicy(
        window=timedelta(days=settings["window_days"]),
        auto_limit=settings["auto_limit"],
        refund_on_early_fraud_warning=settings["refund_on_early_fraud_warning"],
    )


async def refund_facts(session: AsyncSession, order: Order) -> RefundFacts:
    """`order` was found by its signed order token and is locked by the caller."""
    creator = await session.get_one(Creator, order.creator_id)
    accesses = await session.scalar(
        select(func.count()).select_from(AccessEvent).where(AccessEvent.order_id == order.id)
    )
    open_disputes = await session.scalar(
        select(func.count())
        .select_from(Dispute)
        .where(Dispute.order_id == order.id, Dispute.status.not_in(CLOSED_STATUSES))
    )
    assert order.paid_at is not None
    return RefundFacts(
        order_id=Trusted(order.id, TrustedSource.ORDER_TOKEN),
        paid_at=Trusted(order.paid_at, TrustedSource.STRIPE),
        paid=Trusted(order.amount, TrustedSource.STRIPE),
        refunded=Trusted(order.refunded, TrustedSource.STRIPE),
        access_count=Trusted(accesses or 0, TrustedSource.LEDGER),
        dispute_open=Trusted(bool(open_disputes), TrustedSource.STRIPE),
        policy=Trusted(refund_policy(creator.refund_policy), TrustedSource.CREATOR_SETTINGS),
    )
