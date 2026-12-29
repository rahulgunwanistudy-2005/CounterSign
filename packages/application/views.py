"""Read models for the pages. Each view is one query family and returns plain data."""

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import catalog, tokens
from packages.application.app import App
from packages.application.cases import STEPS
from packages.domain.cases import OPEN
from packages.domain.money import format_inr
from packages.domain.verdict import RULE_VERSION
from packages.storage.models import (
    AccessEvent,
    Case,
    CaseStep,
    Creator,
    Delivery,
    LedgerEntry,
    Order,
    Payout,
    Product,
    ProductVersion,
    Refund,
)

MAX_ITEMS_SHOWN = 400
AGENTS: dict[str, tuple[str, str]] = {
    "note": ("Note reader", "Reads the buyer's words. They are shown, never used to decide."),
    "hold": ("Hold keeper", "Pauses the creator's payout while the report is open."),
    "listing": ("Listing reader", "Finds the countable promises in the listing as bought."),
    "inspect": ("File inspector", "Counts what the exact delivered file holds."),
    "decide": ("Refund rule", "Compares the two and decides. Fixed code, no model."),
    "explain": ("Writer", "Explains the decision in plain words."),
    "settle": ("Treasurer", "Moves the money on Razorpay, or puts the payout back on schedule."),
}


class CreatorCard(BaseModel):
    handle: str
    name: str
    bio: str
    city: str
    route: bool


class ProductCard(BaseModel):
    slug: str
    title: str
    category: str
    price: int
    price_label: str
    highlights: list[str]
    cover: str
    version: int


class StorefrontView(BaseModel):
    creator: CreatorCard
    products: list[ProductCard]
    policy: str


class ListingView(BaseModel):
    title: str
    description: str
    highlights: list[str]
    price: int
    price_label: str
    currency: str
    category: str
    policy: str
    hash: str


class ProductView(BaseModel):
    creator: CreatorCard
    slug: str
    version: int
    listing: ListingView
    filename: str
    file_size: int
    simulated_payments: bool


class EntryView(BaseModel):
    seq: int
    kind: str
    at: datetime
    entry_hash: str
    prev_hash: str
    key_id: str
    signature: str
    data: dict[str, Any]


class DeliveryView(BaseModel):
    id: str
    filename: str
    size: int
    sha256: str
    delivered_at: datetime
    opens: int
    download_token: str | None


class CaseSummary(BaseModel):
    id: str
    status: str
    outcome: str | None
    refund: int
    refund_label: str
    opened_at: datetime
    product: str
    buyer: str


class OrderView(BaseModel):
    id: str
    product: str
    product_slug: str
    creator: CreatorCard
    amount: int
    amount_label: str
    status: str
    method: str | None
    paid_at: datetime | None
    refunded: int
    refunded_label: str
    simulated: bool
    razorpay_order: str
    razorpay_payment: str | None
    listing: ListingView
    delivery: DeliveryView | None
    open_case: str | None
    cases: list[CaseSummary]
    offers_fixes: bool


class StepView(BaseModel):
    step: str
    agent: str
    role: str
    status: str
    attempts: int
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    summary: str
    detail: dict[str, Any]
    error: str | None
    ledger_seq: int | None


class PayoutView(BaseModel):
    mode: str
    transfer_id: str | None
    amount: int
    amount_label: str
    reversed: int
    reversed_label: str
    on_hold: bool
    hold_until: datetime | None
    released_at: datetime | None
    reason: str


class RefundView(BaseModel):
    razorpay_refund: str
    amount: int
    amount_label: str
    from_creator: int
    from_creator_label: str
    from_platform: int
    from_platform_label: str
    reversal_id: str | None
    status: str
    created_at: datetime


class CaseView(BaseModel):
    id: str
    status: str
    open: bool
    remedy: str
    note: str
    note_reading: dict[str, Any] | None
    opened_at: datetime
    decided_at: datetime | None
    closed_at: datetime | None
    fix_due: datetime | None
    creator_note: str | None
    order_id: str
    product: str
    creator: CreatorCard
    amount: int
    amount_label: str
    paid_at: datetime | None
    simulated: bool
    listing: ListingView
    claims: dict[str, Any] | None
    inspection: dict[str, Any] | None
    verdict: dict[str, Any] | None
    explanation: dict[str, Any] | None
    refund: int
    refund_label: str
    refunds: list[RefundView]
    payout: PayoutView | None
    steps: list[StepView]
    entries: list[EntryView]
    rule: str
    trace_id: str | None


class OrderRow(BaseModel):
    id: str
    product: str
    amount_label: str
    paid_at: datetime | None
    payout: str
    hold_until: datetime | None
    case: str | None
    refunded_label: str


class Stats(BaseModel):
    sales: int
    gross_label: str
    held_label: str
    released_label: str
    refunded_label: str
    refunds_from_holds_label: str
    reports: int
    kept_final: int
    refunded_reports: int
    waiting: int
    median_decision_ms: int | None


class ConsoleView(BaseModel):
    creator: CreatorCard
    stats: Stats
    orders: list[OrderRow]
    cases: list[CaseSummary]
    products: list[ProductCard]
    simulated_payments: bool


def _creator(creator: Creator) -> CreatorCard:
    return CreatorCard(
        handle=creator.handle,
        name=creator.name,
        bio=creator.bio,
        city=creator.city,
        route=bool(creator.razorpay_account),
    )


def _listing(listing: dict[str, Any], digest: str) -> ListingView:
    return ListingView(
        title=str(listing["title"]),
        description=str(listing["description"]),
        highlights=[str(line) for line in listing.get("highlights") or []],
        price=int(listing["price"]),
        price_label=format_inr(int(listing["price"])),
        currency=str(listing["currency"]),
        category=str(listing["category"]),
        policy=str(listing["policy"]),
        hash=digest,
    )


async def _cards(db: AsyncSession, creator_id: str) -> list[ProductCard]:
    rows = (
        await db.execute(
            select(Product, ProductVersion)
            .join(
                ProductVersion,
                (ProductVersion.product_id == Product.id)
                & (ProductVersion.version == Product.current_version),
            )
            .where(Product.creator_id == creator_id, Product.active)
            .order_by(Product.created_at, Product.slug)
        )
    ).all()
    return [
        ProductCard(
            slug=product.slug,
            title=str(version.listing["title"]),
            category=str(version.listing["category"]),
            price=int(version.listing["price"]),
            price_label=format_inr(int(version.listing["price"])),
            highlights=[str(h) for h in version.listing.get("highlights") or []][:3],
            cover=product.cover,
            version=version.version,
        )
        for product, version in rows
    ]


async def storefront(app: App, handle: str) -> StorefrontView | None:
    async with app.sessions() as db:
        creator = await db.scalar(select(Creator).where(Creator.handle == handle))
        if creator is None:
            return None
        return StorefrontView(
            creator=_creator(creator),
            products=await _cards(db, creator.id),
            policy=catalog.ALL_SALES_FINAL,
        )


async def product(app: App, handle: str, slug: str) -> ProductView | None:
    async with app.sessions() as db:
        found = (
            await db.execute(
                select(Product, Creator)
                .join(Creator, Creator.id == Product.creator_id)
                .where(Creator.handle == handle, Product.slug == slug, Product.active)
            )
        ).first()
        if found is None:
            return None
        item, creator = found
        version = await catalog.current_version(db, item)
        return ProductView(
            creator=_creator(creator),
            slug=item.slug,
            version=version.version,
            listing=_listing(version.listing, version.listing_hash),
            filename=version.filename,
            file_size=version.file_size,
            simulated_payments=app.rails.simulated,
        )


async def _case_summaries(db: AsyncSession, where: Any, limit: int = 50) -> list[CaseSummary]:
    rows = (
        await db.execute(
            select(Case, Order, ProductVersion)
            .join(Order, Order.id == Case.order_id)
            .join(ProductVersion, ProductVersion.id == Order.version_id)
            .where(where)
            .order_by(Case.opened_at.desc())
            .limit(limit)
        )
    ).all()
    return [
        CaseSummary(
            id=case.id,
            status=case.status,
            outcome=case.outcome,
            refund=case.refund,
            refund_label=format_inr(case.refund),
            opened_at=case.opened_at,
            product=str(version.listing["title"]),
            buyer=_mask(order.buyer_email),
        )
        for case, order, version in rows
    ]


def _mask(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


async def order(app: App, order_id: str) -> OrderView | None:
    async with app.sessions() as db:
        row = await db.get(Order, order_id)
        if row is None:
            return None
        creator = await db.get_one(Creator, row.creator_id)
        version = await db.get_one(ProductVersion, row.version_id)
        current = await db.scalar(
            select(Delivery)
            .where(Delivery.order_id == order_id, Delivery.current)
            .order_by(Delivery.delivered_at.desc())
            .limit(1)
        )
        opens = 0
        if current is not None:
            opens = (
                await db.scalar(
                    select(func.count())
                    .select_from(AccessEvent)
                    .where(AccessEvent.delivery_id == current.id)
                )
                or 0
            )
        open_case = await db.scalar(
            select(Case.id).where(Case.order_id == order_id, Case.status.in_(list(OPEN))).limit(1)
        )
        summaries = await _case_summaries(db, Case.order_id == order_id)
    can_download = row.paid_at is not None and row.refunded < row.amount
    delivery_view = None
    if current is not None:
        delivery_view = DeliveryView(
            id=current.id,
            filename=current.filename,
            size=current.size,
            sha256=current.sha256,
            delivered_at=current.delivered_at,
            opens=opens,
            download_token=tokens.issue(
                app.settings, tokens.TokenKind.DOWNLOAD, current.id, app.now()
            )
            if can_download
            else None,
        )
    return OrderView(
        id=row.id,
        product=str(version.listing["title"]),
        product_slug=(await _slug(app, row.product_id)),
        creator=_creator(creator),
        amount=row.amount,
        amount_label=format_inr(row.amount),
        status=row.status,
        method=row.method,
        paid_at=row.paid_at,
        refunded=row.refunded,
        refunded_label=format_inr(row.refunded),
        simulated=row.simulated,
        razorpay_order=row.razorpay_order,
        razorpay_payment=row.razorpay_payment,
        listing=_listing(version.listing, row.listing_hash),
        delivery=delivery_view,
        open_case=open_case,
        cases=summaries,
        offers_fixes=creator.offers_fixes,
    )


async def _slug(app: App, product_id: str) -> str:
    async with app.sessions() as db:
        item = await db.get_one(Product, product_id)
    return item.slug


def entry_view(row: LedgerEntry) -> EntryView:
    payload = json.loads(row.payload_jcs)
    return EntryView(
        seq=row.seq,
        kind=row.kind,
        at=row.created_at,
        entry_hash=row.entry_hash,
        prev_hash=row.prev_hash,
        key_id=row.key_id,
        signature=row.signature,
        data=payload.get("data", {}),
    )


async def case(app: App, case_id: str) -> CaseView | None:
    async with app.sessions() as db:
        row = await db.get(Case, case_id)
        if row is None:
            return None
        order_row = await db.get_one(Order, row.order_id)
        creator = await db.get_one(Creator, row.creator_id)
        version = await db.get_one(ProductVersion, order_row.version_id)
        payout = await db.get(Payout, row.order_id)
        steps = {
            s.step: s for s in await db.scalars(select(CaseStep).where(CaseStep.case_id == case_id))
        }
        refund_rows = (
            await db.scalars(
                select(Refund).where(Refund.case_id == case_id).order_by(Refund.created_at)
            )
        ).all()
        entries = (
            await db.scalars(
                select(LedgerEntry)
                .where(
                    LedgerEntry.creator_id == row.creator_id, LedgerEntry.order_id == row.order_id
                )
                .order_by(LedgerEntry.seq)
            )
        ).all()
    inspection = dict(row.inspection) if row.inspection else None
    if inspection and len(inspection.get("items", [])) > MAX_ITEMS_SHOWN:
        inspection["items_total"] = len(inspection["items"])
        inspection["items"] = inspection["items"][:MAX_ITEMS_SHOWN]
    return CaseView(
        id=row.id,
        status=row.status,
        open=row.status in OPEN,
        remedy=row.remedy,
        note=row.note,
        note_reading=row.note_reading,
        opened_at=row.opened_at,
        decided_at=row.decided_at,
        closed_at=row.closed_at,
        fix_due=row.fix_due,
        creator_note=row.creator_note,
        order_id=order_row.id,
        product=str(version.listing["title"]),
        creator=_creator(creator),
        amount=order_row.amount,
        amount_label=format_inr(order_row.amount),
        paid_at=order_row.paid_at,
        simulated=order_row.simulated,
        listing=_listing(version.listing, order_row.listing_hash),
        claims=row.claims,
        inspection=inspection,
        verdict=row.verdict,
        explanation=row.explanation,
        refund=row.refund,
        refund_label=format_inr(row.refund),
        refunds=[
            RefundView(
                razorpay_refund=r.razorpay_refund,
                amount=r.amount,
                amount_label=format_inr(r.amount),
                from_creator=r.from_creator,
                from_creator_label=format_inr(r.from_creator),
                from_platform=r.from_platform,
                from_platform_label=format_inr(r.from_platform),
                reversal_id=r.reversal_id,
                status=r.status,
                created_at=r.created_at,
            )
            for r in refund_rows
        ],
        payout=_payout(payout),
        steps=[_step(steps[name]) for name in STEPS if name in steps],
        entries=[entry_view(e) for e in entries],
        rule=RULE_VERSION,
        trace_id=row.trace_id,
    )


def _payout(payout: Payout | None) -> PayoutView | None:
    if payout is None:
        return None
    return PayoutView(
        mode=payout.mode,
        transfer_id=payout.transfer_id,
        amount=payout.amount,
        amount_label=format_inr(payout.amount),
        reversed=payout.reversed,
        reversed_label=format_inr(payout.reversed),
        on_hold=payout.on_hold,
        hold_until=payout.hold_until,
        released_at=payout.released_at,
        reason=payout.hold_reason,
    )


def _step(row: CaseStep) -> StepView:
    agent, role = AGENTS[row.step]
    return StepView(
        step=row.step,
        agent=agent,
        role=role,
        status=row.status,
        attempts=row.attempts,
        started_at=row.started_at,
        finished_at=row.finished_at,
        duration_ms=row.duration_ms,
        summary=row.summary,
        detail=row.detail,
        error=row.error,
        ledger_seq=row.ledger_seq,
    )


async def console(app: App, handle: str) -> ConsoleView | None:
    async with app.sessions() as db:
        creator = await db.scalar(select(Creator).where(Creator.handle == handle))
        if creator is None:
            return None
        rows = (
            await db.execute(
                select(Order, Payout, ProductVersion)
                .join(Payout, Payout.order_id == Order.id, isouter=True)
                .join(ProductVersion, ProductVersion.id == Order.version_id)
                .where(Order.creator_id == creator.id, Order.paid_at.is_not(None))
                .order_by(Order.paid_at.desc())
                .limit(200)
            )
        ).all()
        open_rows = await db.execute(
            select(Case.order_id, Case.status).where(
                Case.creator_id == creator.id, Case.status.in_(list(OPEN))
            )
        )
        open_cases = {order_id: status for order_id, status in open_rows.tuples()}
        case_rows = (await db.scalars(select(Case).where(Case.creator_id == creator.id))).all()
        from_holds = (
            await db.scalar(
                select(func.coalesce(func.sum(Refund.from_creator), 0))
                .join(Order, Order.id == Refund.order_id)
                .where(Order.creator_id == creator.id)
            )
            or 0
        )
        summaries = await _case_summaries(db, Case.creator_id == creator.id)
        products = await _cards(db, creator.id)
    held = sum(p.amount - p.reversed for _, p, _ in rows if p and p.released_at is None)
    released = sum(p.amount - p.reversed for _, p, _ in rows if p and p.released_at is not None)
    durations = sorted(
        int((c.decided_at - c.opened_at).total_seconds() * 1000) for c in case_rows if c.decided_at
    )
    stats = Stats(
        sales=len(rows),
        gross_label=format_inr(sum(o.amount for o, _, _ in rows)),
        held_label=format_inr(held),
        released_label=format_inr(released),
        refunded_label=format_inr(sum(o.refunded for o, _, _ in rows)),
        refunds_from_holds_label=format_inr(int(from_holds)),
        reports=len(case_rows),
        kept_final=sum(c.status in ("final", "kept_final", "fixed") for c in case_rows),
        refunded_reports=sum(c.status == "refunded" for c in case_rows),
        waiting=sum(c.status in ("review", "fixing") for c in case_rows),
        median_decision_ms=durations[len(durations) // 2] if durations else None,
    )
    return ConsoleView(
        creator=_creator(creator),
        stats=stats,
        orders=[
            OrderRow(
                id=o.id,
                product=str(v.listing["title"]),
                amount_label=format_inr(o.amount),
                paid_at=o.paid_at,
                payout=_payout_state(p),
                hold_until=p.hold_until if p else None,
                case=open_cases.get(o.id),
                refunded_label=format_inr(o.refunded),
            )
            for o, p, v in rows
        ],
        cases=summaries,
        products=products,
        simulated_payments=app.rails.simulated,
    )


def _payout_state(payout: Payout | None) -> str:
    if payout is None:
        return "none"
    if payout.reversed >= payout.amount:
        return "refunded"
    if payout.released_at is not None:
        return "released"
    return "held for a report" if payout.hold_until is None else "held"


async def creators(app: App) -> list[CreatorCard]:
    async with app.sessions() as db:
        rows = (await db.scalars(select(Creator).order_by(Creator.created_at))).all()
    return [_creator(c) for c in rows]
