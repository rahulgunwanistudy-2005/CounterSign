"""Buying a file: a Razorpay order, a verified payment, the delivery and the hold.

Two short transactions around the network calls, as in ADR 4: the order row is written before
anything is sent to Razorpay, and the sale is completed only after Razorpay confirms the
payment. Completing is idempotent, so the browser's callback and Razorpay's webhook can both
arrive, in any order, and the sale is recorded once.
"""

from dataclasses import dataclass
from datetime import datetime

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import catalog, payouts, tokens
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.application.privacy import email_hash, mask_email
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.domain.money import platform_fee
from packages.domain.payouts import HoldReason
from packages.razorpay.gateway import Payment, Transfer, TransferSpec
from packages.storage.models import Creator, Delivery, Order, Payout, Product, ProductVersion
from packages.storage.outbox import enqueue

tracer = trace.get_tracer(__name__)
SETTLE_JOB = "order.settle"


class CheckoutError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class Started:
    order_id: str
    razorpay_order: str
    key_id: str
    amount: int
    currency: str
    simulated: bool
    product_title: str
    creator_name: str


async def start(app: App, *, handle: str, slug: str, email: str) -> Started:
    async with app.sessions() as db:
        found = (
            await db.execute(
                select(Product, Creator)
                .join(Creator, Creator.id == Product.creator_id)
                .where(Creator.handle == handle, Product.slug == slug, Product.active)
            )
        ).first()
        if found is None:
            raise CheckoutError(404, "not_found", "That product is not for sale")
        product, creator = found
        version = await catalog.current_version(db, product)
    listing = version.listing
    amount = int(listing["price"])
    fee = platform_fee(amount, app.settings.platform_fee_bps)
    share = amount - fee
    order_id = new_id("ord")
    now = app.now()
    transfer = None
    if creator.razorpay_account:
        hold_until = now + app.settings.scale(app.settings.hold)
        transfer = TransferSpec(creator.razorpay_account, share, hold_until)
    with tracer.start_as_current_span("razorpay.create_order"):
        rp_order = await app.rails.create_order(
            amount=amount,
            currency=str(listing["currency"]),
            receipt=order_id,
            notes={"order_id": order_id, "product": product.id},
            transfer=transfer,
        )
    span = trace.get_current_span().get_span_context()
    async with app.sessions.begin() as db:
        db.add(
            Order(
                id=order_id,
                creator_id=creator.id,
                product_id=product.id,
                version_id=version.id,
                listing_hash=version.listing_hash,
                buyer_email=email,
                buyer_email_hash=email_hash(app.settings, email),
                amount=amount,
                fee=fee,
                share=share,
                currency=str(listing["currency"]),
                status="created",
                razorpay_order=rp_order.id,
                razorpay_payment=None,
                method=None,
                simulated=app.rails.simulated,
                trace_id=f"{span.trace_id:032x}" if span.is_valid else None,
                created_at=now,
                paid_at=None,
            )
        )
    return Started(
        order_id=order_id,
        razorpay_order=rp_order.id,
        key_id=app.rails.key_id,
        amount=amount,
        currency=str(listing["currency"]),
        simulated=app.rails.simulated,
        product_title=str(listing["title"]),
        creator_name=creator.name,
    )


async def confirm(app: App, *, order_id: str, payment_id: str, signature: str) -> str:
    """Checkout's handler result: verify the signature, then complete. Returns the buyer token."""
    async with app.sessions() as db:
        order = await db.get(Order, order_id)
    if order is None:
        raise CheckoutError(404, "not_found", "No such order")
    if not app.rails.signature_ok(order.razorpay_order, payment_id, signature):
        raise CheckoutError(400, "bad_signature", "The payment signature does not match")
    await complete(app, order.razorpay_order, payment_id)
    return tokens.issue(app.settings, tokens.TokenKind.BUYER, order_id, app.now())


async def complete(app: App, razorpay_order: str, payment_id: str) -> Order:
    """Capture if needed, then record the sale once. Safe to call any number of times."""
    async with app.sessions() as db:
        found = (
            await db.execute(
                select(Order, Creator.razorpay_account)
                .join(Creator, Creator.id == Order.creator_id)
                .where(Order.razorpay_order == razorpay_order)
            )
        ).first()
    if found is None:
        raise CheckoutError(404, "not_found", "No order for this payment")
    order: Order = found[0]
    route_account: str | None = found[1]
    if order.paid_at is not None:
        return order
    with tracer.start_as_current_span("razorpay.capture"):
        payment = await app.rails.payment(payment_id)
        _check(order, payment)
        payment = await app.rails.capture(payment)
    transfers = await app.rails.transfers(payment.id) if route_account else []
    async with app.sessions.begin() as db:
        locked = await payouts.lock_order(db, order.id)
        assert locked is not None
        if locked.paid_at is not None:
            return locked
        await _record_sale(db, app, locked, payment, transfers[0] if transfers else None)
        return locked


def _check(order: Order, payment: Payment) -> None:
    if payment.order_id != order.razorpay_order:
        raise CheckoutError(400, "wrong_order", "This payment belongs to another order")
    if payment.amount != order.amount or payment.currency != order.currency:
        raise CheckoutError(400, "wrong_amount", "The payment amount does not match the order")
    if payment.status not in ("authorized", "captured"):
        raise CheckoutError(402, "not_paid", f"The payment is {payment.status}")


async def _record_sale(
    db: AsyncSession, app: App, order: Order, payment: Payment, transfer: Transfer | None
) -> None:
    now = app.now()
    version = await db.get_one(ProductVersion, order.version_id)
    order.status = "paid"
    order.paid_at = now
    order.razorpay_payment = payment.id
    order.method = payment.method
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.ORDER_PLACED,
        data={
            "product": order.product_id,
            "version": version.version,
            "listing_hash": order.listing_hash,
            "policy": version.listing.get("policy"),
            "amount": order.amount,
            "fee": order.fee,
            "share": order.share,
            "currency": order.currency,
            "buyer": mask_email(order.buyer_email),
        },
    )
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.PAYMENT_CAPTURED,
        data={
            "razorpay_order": order.razorpay_order,
            "razorpay_payment": payment.id,
            "method": payment.method,
            "amount": payment.amount,
            "simulated": order.simulated,
        },
    )
    delivery = Delivery(
        id=new_id("dlv"),
        order_id=order.id,
        version_id=version.id,
        filename=version.filename,
        sha256=version.file_sha256,
        size=version.file_size,
        current=True,
        delivered_at=now,
    )
    db.add(delivery)
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.FILE_DELIVERED,
        data={
            "delivery": delivery.id,
            "filename": delivery.filename,
            "sha256": delivery.sha256,
            "size": delivery.size,
        },
    )
    hold_until = now + app.settings.scale(app.settings.hold)
    if transfer is not None and transfer.hold_until is not None:
        hold_until = transfer.hold_until
    payout = Payout(
        order_id=order.id,
        mode="route" if transfer is not None else "ledger",
        transfer_id=transfer.id if transfer is not None else None,
        amount=order.share,
        reversed=0,
        on_hold=True,
        hold_until=hold_until,
        released_at=None,
        hold_reason=HoldReason.PROTECTED_PERIOD.value,
        updated_at=now,
    )
    db.add(payout)
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.PAYOUT_HELD,
        data={
            "mode": payout.mode,
            "transfer": payout.transfer_id,
            "amount": payout.amount,
            "until": _iso(payout.hold_until),
        },
    )
    assert payout.hold_until is not None
    await payouts.schedule_release(db, payout, payout.hold_until)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def run_settle(app: App, payload: dict[str, str]) -> None:
    """From a payment.captured webhook: the buyer's tab may have closed before confirming."""
    await complete(app, payload["razorpay_order"], payload["razorpay_payment"])


async def enqueue_settle(
    db: AsyncSession, razorpay_order: str, payment_id: str, at: datetime
) -> None:
    await enqueue(
        db,
        SETTLE_JOB,
        {"razorpay_order": razorpay_order, "razorpay_payment": payment_id},
        run_at=at,
        dedupe_key=f"settle:{payment_id}",
    )
