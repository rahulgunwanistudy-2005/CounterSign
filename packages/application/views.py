"""Read models for the web app. The console is a public demo, so emails are masked."""

import json
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import receipts
from packages.application.app import App
from packages.application.privacy import mask_email
from packages.domain.consent import ConsentLevel
from packages.domain.disputes import CLOSED_STATUSES, Stage
from packages.domain.release import Tier
from packages.storage.models import (
    AccessEvent,
    AgentRequest,
    Consent,
    Creator,
    Delivery,
    Dispute,
    LedgerChain,
    LedgerCheckpoint,
    LedgerEntry,
    Order,
    PayoutHold,
    Product,
    Refund,
    TraceSpan,
    Transfer,
)
from packages.storage.outbox import queue_status

OUTCOME_SOURCE = "Stripe test-mode simulated outcome"


class ProductView(BaseModel):
    id: str
    title: str
    description: str
    unit_amount: int
    currency: str


class StorefrontView(BaseModel):
    handle: str
    name: str
    bio: str
    refund_policy: str
    products: list[ProductView]


class EntryView(BaseModel):
    seq: int
    kind: str
    at: datetime
    entry_hash: str
    data: dict[str, Any]


class LineView(BaseModel):
    product: str
    title: str
    unit_amount: int
    quantity: int


class ConsentView(BaseModel):
    level: str
    method: str
    verified_at: datetime


class HoldView(BaseModel):
    tier: str
    reasons: list[str]
    policy_release_at: datetime | None
    due_at: datetime | None


class TransferView(BaseModel):
    id: str
    amount: int
    reversed: int


class RefundView(BaseModel):
    amount: int
    reason: str
    at: datetime


class AgentRequestView(BaseModel):
    id: str
    order_id: str
    agent: str | None
    text: str
    extracted: dict[str, Any] | None
    extractor: str
    outcome: str
    reasons: list[str]
    amount: int
    at: datetime


class FileView(BaseModel):
    id: str
    filename: str
    sha256: str
    size: int


class DisputeSummary(BaseModel):
    id: str
    order_id: str
    reason: str
    amount: int
    currency: str
    status: str
    stage: str
    opened_at: datetime


class OrderSummary(BaseModel):
    id: str
    creator: str
    channel: str
    agent: str | None
    title: str
    amount: int
    refunded: int
    currency: str
    status: str
    consent: str
    delivered: bool
    opened: bool
    tier: str | None
    reasons: list[str]
    policy_release_at: datetime | None
    paid_at: datetime | None
    created_at: datetime


class OrderView(OrderSummary):
    buyer: str
    lines: list[LineView]
    cart_hash: str
    consents: list[ConsentView]
    hold: HoldView | None
    transfer: TransferView | None
    refunds: list[RefundView]
    requests: list[AgentRequestView]
    files: list[FileView]
    access_count: int
    disputes: list[DisputeSummary]
    trace_id: str | None


class DisputeView(DisputeSummary):
    stripe_id: str
    outcome_source: str
    stages: list[str]
    due_by: datetime | None
    submitted_at: datetime | None
    plan: dict[str, Any] | None
    verifier: dict[str, Any] | None
    missing: list[str]
    files: dict[str, str]
    model_calls: list[dict[str, Any]]
    has_packet: bool


class ConsoleView(BaseModel):
    payments_simulated: bool
    paid_orders: int
    held_amount: int
    released_amount: int
    open_disputes: int
    submitted_disputes: int
    seconds_per_policy_day: float
    orders: list[OrderSummary]
    disputes: list[DisputeSummary]
    requests: list[AgentRequestView]


class SpanView(BaseModel):
    id: str
    parent: str | None
    name: str
    started_at: datetime
    duration_ms: float
    status: str
    attributes: dict[str, Any]


class ChainView(BaseModel):
    creator: str
    handle: str
    name: str
    size: int
    head_hash: str
    checkpoint_size: int
    checkpoint_at: str | None


class TrustView(BaseModel):
    chains: list[ChainView]
    queue_ready: int
    queue_failed: int
    queue_oldest_seconds: float


class LinkView(BaseModel):
    seq: int
    prev_hash: str
    payload_hash: str
    entry_hash: str
    key_id: str
    signature: str


class CheckpointView(BaseModel):
    chain: str
    size: int
    root: str
    at: str
    key_id: str
    signature: str


class SkeletonView(BaseModel):
    """Everything needed to check a chain, with no buyer data in it."""

    chain: str
    links: list[LinkView]
    checkpoints: list[CheckpointView]


async def storefront(db: AsyncSession, creator: Creator) -> StorefrontView:
    products = await db.scalars(
        select(Product)
        .where(Product.creator_id == creator.id, Product.active)
        .order_by(Product.unit_amount)
    )
    return StorefrontView(
        handle=creator.handle,
        name=creator.name,
        bio=creator.bio,
        refund_policy=creator.refund_policy_text,
        products=[
            ProductView(
                id=product.id,
                title=product.title,
                description=product.description,
                unit_amount=product.unit_amount,
                currency=product.currency,
            )
            for product in products
        ],
    )


async def storefronts(db: AsyncSession) -> list[StorefrontView]:
    creators = await db.scalars(select(Creator).order_by(Creator.created_at, Creator.id))
    return [await storefront(db, creator) for creator in creators]


async def timeline(db: AsyncSession, order_id: str, after: int = 0) -> list[EntryView]:
    rows = await db.scalars(
        select(LedgerEntry)
        .where(LedgerEntry.order_id == order_id, LedgerEntry.seq > after)
        .order_by(LedgerEntry.seq)
    )
    return [
        EntryView(
            seq=row.seq,
            kind=row.kind,
            at=row.created_at,
            entry_hash=row.entry_hash,
            data=json.loads(row.payload_jcs)["data"],
        )
        for row in rows
    ]


async def files(db: AsyncSession, order_id: str) -> list[FileView]:
    rows = await db.scalars(
        select(Delivery).where(Delivery.order_id == order_id).order_by(Delivery.filename)
    )
    return [
        FileView(id=row.id, filename=row.filename, sha256=row.sha256, size=row.size) for row in rows
    ]


async def _summaries(db: AsyncSession, orders: Sequence[Order]) -> list[OrderSummary]:
    ids = [order.id for order in orders]
    holds = {
        hold.order_id: hold
        for hold in await db.scalars(select(PayoutHold).where(PayoutHold.order_id.in_(ids)))
    }
    consent_rows = await db.execute(
        select(Consent.order_id, func.max(Consent.level))
        .where(Consent.order_id.in_(ids))
        .group_by(Consent.order_id)
    )
    consents = {order_id: level for order_id, level in consent_rows}
    delivered = set(
        await db.scalars(select(Delivery.order_id).where(Delivery.order_id.in_(ids)).distinct())
    )
    opened = set(
        await db.scalars(
            select(AccessEvent.order_id).where(AccessEvent.order_id.in_(ids)).distinct()
        )
    )
    names = {creator.id: creator.name for creator in await db.scalars(select(Creator))}
    summaries = []
    for order in orders:
        hold = holds.get(order.id)
        summaries.append(
            OrderSummary(
                id=order.id,
                creator=names[order.creator_id],
                channel=order.channel,
                agent=order.agent_name,
                title=", ".join(line["title"] for line in order.cart["lines"]),
                amount=order.amount,
                refunded=order.refunded,
                currency=order.currency,
                status=order.status,
                consent=ConsentLevel(consents.get(order.id, 0)).label,
                delivered=order.id in delivered,
                opened=order.id in opened,
                tier=Tier(hold.tier).name if hold else None,
                reasons=hold.reasons if hold else [],
                policy_release_at=hold.policy_release_at if hold else None,
                paid_at=order.paid_at,
                created_at=order.created_at,
            )
        )
    return summaries


def _dispute_summary(dispute: Dispute, currency: str) -> DisputeSummary:
    return DisputeSummary(
        id=dispute.id,
        order_id=dispute.order_id,
        reason=dispute.reason,
        amount=dispute.amount,
        currency=currency,
        status=dispute.status,
        stage=dispute.stage,
        opened_at=dispute.opened_at,
    )


def _request(row: AgentRequest) -> AgentRequestView:
    return AgentRequestView(
        id=row.id,
        order_id=row.order_id,
        agent=row.agent_name,
        text=row.raw_text,
        extracted=row.extracted,
        extractor=row.extractor,
        outcome=row.outcome,
        reasons=row.reasons,
        amount=row.amount,
        at=row.created_at,
    )


async def order(db: AsyncSession, row: Order) -> OrderView:
    [summary] = await _summaries(db, [row])
    consents = await db.scalars(
        select(Consent).where(Consent.order_id == row.id).order_by(Consent.verified_at)
    )
    hold = await db.get(PayoutHold, row.id)
    transfer = await db.get(Transfer, row.id)
    refunds = await db.scalars(
        select(Refund).where(Refund.order_id == row.id).order_by(Refund.created_at)
    )
    requests = await db.scalars(
        select(AgentRequest)
        .where(AgentRequest.order_id == row.id)
        .order_by(AgentRequest.created_at)
    )
    disputes = await db.scalars(
        select(Dispute).where(Dispute.order_id == row.id).order_by(Dispute.opened_at)
    )
    accesses = await db.scalar(
        select(func.count()).select_from(AccessEvent).where(AccessEvent.order_id == row.id)
    )
    return OrderView(
        **summary.model_dump(),
        buyer=mask_email(row.buyer_email),
        lines=[LineView(**line) for line in row.cart["lines"]],
        cart_hash=row.cart_hash,
        consents=[
            ConsentView(
                level=ConsentLevel(item.level).label,
                method=item.method,
                verified_at=item.verified_at,
            )
            for item in consents
        ],
        hold=HoldView(
            tier=Tier(hold.tier).name,
            reasons=hold.reasons,
            policy_release_at=hold.policy_release_at,
            due_at=hold.due_at,
        )
        if hold
        else None,
        transfer=TransferView(
            id=transfer.stripe_id, amount=transfer.amount, reversed=transfer.reversed
        )
        if transfer
        else None,
        refunds=[
            RefundView(amount=item.amount, reason=item.reason, at=item.created_at)
            for item in refunds
        ],
        requests=[_request(item) for item in requests],
        files=await files(db, row.id),
        access_count=accesses or 0,
        disputes=[_dispute_summary(item, row.currency) for item in disputes],
        trace_id=row.trace_id,
    )


async def dispute(db: AsyncSession, row: Dispute) -> DisputeView:
    found = await db.get_one(Order, row.order_id)
    has_packet = await db.scalar(select(Dispute.packet.is_not(None)).where(Dispute.id == row.id))
    return DisputeView(
        **_dispute_summary(row, found.currency).model_dump(),
        stripe_id=row.stripe_id,
        outcome_source=OUTCOME_SOURCE,
        stages=[stage.value for stage in Stage],
        due_by=row.due_by,
        submitted_at=row.submitted_at,
        plan=row.plan,
        verifier=row.verifier_report,
        missing=row.missing,
        files=row.files,
        model_calls=row.llm_trace,
        has_packet=bool(has_packet),
    )


async def console(db: AsyncSession, app: App, limit: int = 40) -> ConsoleView:
    since = app.now() - timedelta(days=1)
    recent = (Order.paid_at.is_not(None), Order.created_at > since)
    orders = list(
        await db.scalars(
            select(Order).where(*recent).order_by(Order.created_at.desc()).limit(limit)
        )
    )
    disputes = (
        await db.execute(
            select(Dispute, Order.currency)
            .join(Order, Dispute.order_id == Order.id)
            .where(*recent)
            .order_by(Dispute.opened_at.desc())
            .limit(limit)
        )
    ).all()
    requests = await db.scalars(
        select(AgentRequest)
        .join(Order, AgentRequest.order_id == Order.id)
        .where(*recent)
        .order_by(AgentRequest.created_at.desc())
        .limit(limit)
    )
    paid, paid_amount = (
        await db.execute(
            select(func.count(), func.coalesce(func.sum(Order.amount - Order.refunded), 0)).where(
                *recent
            )
        )
    ).one()
    released_gross = await db.scalar(
        select(func.coalesce(func.sum(Order.amount - Order.refunded), 0))
        .join(Transfer, Transfer.order_id == Order.id)
        .where(*recent)
    )
    released = await db.scalar(
        select(func.coalesce(func.sum(Transfer.amount - Transfer.reversed), 0))
        .join(Order, Transfer.order_id == Order.id)
        .where(*recent)
    )
    return ConsoleView(
        payments_simulated=app.settings.payments_are_simulated,
        paid_orders=paid,
        held_amount=paid_amount - (released_gross or 0),
        released_amount=released or 0,
        open_disputes=sum(item.status not in CLOSED_STATUSES for item, _ in disputes),
        submitted_disputes=sum(item.stage == Stage.SUBMITTED for item, _ in disputes),
        seconds_per_policy_day=app.settings.seconds_per_policy_day,
        orders=await _summaries(db, orders),
        disputes=[_dispute_summary(item, currency) for item, currency in disputes],
        requests=[_request(item) for item in requests],
    )


async def spans(db: AsyncSession, trace_id: str) -> list[SpanView]:
    rows = await db.scalars(
        select(TraceSpan).where(TraceSpan.trace_id == trace_id).order_by(TraceSpan.started_at)
    )
    return [
        SpanView(
            id=row.span_id,
            parent=row.parent_id,
            name=row.name,
            started_at=row.started_at,
            duration_ms=row.duration_ms,
            status=row.status,
            attributes=row.attributes,
        )
        for row in rows
    ]


async def trust(db: AsyncSession, app: App) -> TrustView:
    chains = []
    rows = (
        await db.execute(
            select(LedgerChain, Creator)
            .join(Creator, LedgerChain.creator_id == Creator.id)
            .order_by(Creator.name)
        )
    ).all()
    for chain, creator in rows:
        checkpoint = await receipts.latest_checkpoint(db, chain.creator_id)
        chains.append(
            ChainView(
                creator=creator.id,
                handle=creator.handle,
                name=creator.name,
                size=chain.head_seq,
                head_hash=chain.head_hash,
                checkpoint_size=checkpoint.size if checkpoint else 0,
                checkpoint_at=checkpoint.at if checkpoint else None,
            )
        )
    queue = await queue_status(db, app.now())
    waited = (app.now() - queue.oldest_ready).total_seconds() if queue.oldest_ready else 0
    return TrustView(
        chains=chains,
        queue_ready=queue.ready,
        queue_failed=queue.failed,
        queue_oldest_seconds=round(max(waited, 0), 1),
    )


async def skeleton(db: AsyncSession, creator_id: str) -> SkeletonView:
    links = await db.scalars(
        select(LedgerEntry).where(LedgerEntry.creator_id == creator_id).order_by(LedgerEntry.seq)
    )
    checkpoints = await db.scalars(
        select(LedgerCheckpoint)
        .where(LedgerCheckpoint.creator_id == creator_id)
        .order_by(LedgerCheckpoint.size)
    )
    return SkeletonView(
        chain=creator_id,
        links=[LinkView(**asdict(receipts.to_link(row))) for row in links],
        checkpoints=[CheckpointView(**asdict(receipts.to_checkpoint(row))) for row in checkpoints],
    )
