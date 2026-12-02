"""Collect evidence, ask the release policy, schedule and send the transfer."""

import logging
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application.app import App
from packages.application.ledger_writer import record
from packages.domain.consent import ConsentLevel
from packages.domain.disputes import CLOSED_STATUSES
from packages.domain.entries import EntryKind
from packages.domain.money import creator_share, share_of_refund
from packages.domain.release import Evidence, RiskLevel, Tier, decide_release
from packages.storage.models import (
    AccessEvent,
    Consent,
    Creator,
    Delivery,
    Dispute,
    Order,
    PayoutHold,
    Transfer,
)
from packages.storage.outbox import enqueue

logger = logging.getLogger(__name__)
RELEASE_JOB = "payout.release"


async def lock_order(session: AsyncSession, order_id: str) -> Order | None:
    """Every money decision takes this lock first, so two can never race."""
    order: Order | None = await session.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return order


async def gather_evidence(session: AsyncSession, order: Order) -> Evidence:
    consent = await session.scalar(
        select(func.max(Consent.level)).where(Consent.order_id == order.id)
    )
    delivered_at = await session.scalar(
        select(func.max(Delivery.delivered_at)).where(Delivery.order_id == order.id)
    )
    accesses = await session.scalar(
        select(func.count()).select_from(AccessEvent).where(AccessEvent.order_id == order.id)
    )
    statuses = list(
        await session.scalars(select(Dispute.status).where(Dispute.order_id == order.id))
    )
    prior_disputes = await session.scalar(
        select(func.count())
        .select_from(Dispute)
        .join(Order, Dispute.order_id == Order.id)
        .where(Order.buyer_email_hash == order.buyer_email_hash, Order.id != order.id)
    )
    completed_sales = await session.scalar(
        select(func.count())
        .select_from(Order)
        .where(
            Order.creator_id == order.creator_id,
            Order.id != order.id,
            Order.status == "paid",
            ~exists().where(Dispute.order_id == Order.id),
        )
    )
    assert order.paid_at is not None
    return Evidence(
        paid_at=order.paid_at,
        consent=ConsentLevel(consent or 0),
        delivered_at=delivered_at,
        access_count=accesses or 0,
        risk_level=_risk(order.risk_level),
        early_fraud_warning=order.early_fraud_warning,
        dispute_open=any(status not in CLOSED_STATUSES for status in statuses),
        dispute_lost="lost" in statuses,
        fully_refunded=order.refunded >= order.amount,
        buyer_prior_disputes=prior_disputes or 0,
        amount=order.amount,
        creator_completed_sales=completed_sales or 0,
    )


def _risk(value: str) -> RiskLevel:
    try:
        return RiskLevel(value)
    except ValueError:
        return RiskLevel.UNKNOWN


async def reassess(session: AsyncSession, app: App, order: Order) -> PayoutHold:
    """Recompute the hold. The caller holds the order lock."""
    decision = decide_release(await gather_evidence(session, order))
    now = app.now()
    due_at = None
    if decision.release_at is not None:
        assert order.paid_at is not None
        due_at = order.paid_at + app.settings.scale(decision.release_at - order.paid_at)

    hold = await session.get(PayoutHold, order.id)
    reasons = [reason.value for reason in decision.reasons]
    changed = hold is None or hold.tier != decision.tier or hold.reasons != reasons
    if hold is None:
        hold = PayoutHold(order_id=order.id)
        session.add(hold)
    hold.tier = decision.tier
    hold.reasons = reasons
    hold.policy_release_at = decision.release_at
    hold.due_at = due_at
    hold.decided_at = now
    if changed:
        await record(
            session,
            app,
            creator_id=order.creator_id,
            order_id=order.id,
            kind=EntryKind.HOLD_DECIDED,
            data={
                "tier": Tier(decision.tier).name,
                "release_at": decision.release_at.isoformat() if decision.release_at else None,
                "reasons": reasons,
            },
        )
        if due_at is not None:
            await enqueue(
                session,
                RELEASE_JOB,
                {"order_id": order.id},
                run_at=due_at,
                dedupe_key=f"{RELEASE_JOB}:{order.id}:{due_at.isoformat()}",
            )
    return hold


async def reassess_by_id(app: App, order_id: str) -> None:
    async with app.sessions.begin() as session:
        if order := await lock_order(session, order_id):
            await reassess(session, app, order)


async def release(app: App, payload: dict[str, Any]) -> None:
    """Pay the creator, if the policy still agrees right now."""
    async with app.sessions.begin() as session:
        order = await lock_order(session, payload["order_id"])
        if order is None or await session.get(Transfer, order.id) is not None:
            return
        hold = await reassess(session, app, order)
        if hold.due_at is None or hold.due_at > app.now():
            return
        creator = await session.get_one(Creator, order.creator_id)
        if creator.stripe_account_id is None:
            logger.warning("payout waits for a connected account creator=%s", creator.id)
            return
        amount = creator_share(order.amount - order.refunded, app.settings.platform_fee_bps)
        assert order.charge_id is not None
        transfer_id = await app.payments.transfer(
            charge_id=order.charge_id,
            account=creator.stripe_account_id,
            amount=amount,
            currency=order.currency,
            order_id=order.id,
            key=f"transfer:{order.id}",
        )
        session.add(
            Transfer(
                order_id=order.id,
                stripe_id=transfer_id,
                amount=amount,
                reversed=0,
                created_at=app.now(),
            )
        )
        await record(
            session,
            app,
            creator_id=order.creator_id,
            order_id=order.id,
            kind=EntryKind.PAYOUT_RELEASED,
            data={
                "transfer": transfer_id,
                "amount": amount,
                "fee_bps": app.settings.platform_fee_bps,
                "tier": Tier(hold.tier).name,
            },
        )


async def claw_back(
    session: AsyncSession, app: App, order: Order, *, lost_or_refunded: int, reason: str
) -> None:
    """Reverse the matching share of a transfer that already went out."""
    transfer = await session.get(Transfer, order.id)
    if transfer is None:
        return
    target = share_of_refund(order.amount, min(lost_or_refunded, order.amount), transfer.amount)
    owed = target - transfer.reversed
    if owed <= 0:
        return
    reversal_id = await app.payments.reverse_transfer(
        transfer.stripe_id, owed, key=f"reverse:{order.id}:{transfer.reversed}"
    )
    transfer.reversed += owed
    await record(
        session,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.TRANSFER_REVERSED,
        data={"reversal": reversal_id, "amount": owed, "reason": reason},
    )
