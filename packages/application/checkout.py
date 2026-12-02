"""Checkout sessions, shared by ACP, MCP and the storefront page."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from opentelemetry import trace
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application import consent, fulfillment, payouts, receipts, tokens
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.application.mail import Email
from packages.application.privacy import email_hash
from packages.domain.checkout import (
    Cart,
    CartLine,
    InvalidTransition,
    SessionStatus,
    is_open,
    merge_lines,
    transition,
)
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.ledger.receipt import hash_cart
from packages.protocols import ap2
from packages.storage.models import CheckoutSession, Creator, Order, Product
from packages.storage.outbox import enqueue
from packages.stripe_adapter.gateway import ChargeRequest, Payment, StripeRejected

tracer = trace.get_tracer(__name__)

SESSION_LIFETIME = timedelta(hours=6)
RECOVER_AFTER = timedelta(seconds=60)
MAX_QUANTITY = 10
RECOVER_JOB = "checkout.recover"
EMAIL_JOB = "order.email"
CHECKPOINT_JOB = "ledger.checkpoint"
_TEST_TOKENS = ("pm_card_", "spt_")


class CheckoutError(Exception):
    def __init__(self, code: str, message: str, *, param: str | None = None, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.param = param
        self.status = status


@dataclass(frozen=True, slots=True)
class Caller:
    channel: str
    agent_name: str | None


def to_cart(session: CheckoutSession) -> Cart:
    return Cart(
        session_id=session.id,
        creator_id=session.creator_id,
        currency=session.currency,
        lines=tuple(CartLine(**line) for line in session.lines),
    )


async def _price(db: AsyncSession, product_ids: Sequence[str]) -> tuple[str, str, list[CartLine]]:
    """Prices come from the catalog. Amounts sent by an agent are ignored."""
    if not product_ids:
        raise CheckoutError("missing", "Add at least one product", param="$.line_items")
    lines: list[CartLine] = []
    creators: set[str] = set()
    currencies: set[str] = set()
    for index, (product_id, quantity) in enumerate(merge_lines(product_ids)):
        product = await db.get(Product, product_id)
        param = f"$.line_items[{index}].id"
        if product is None or not product.active:
            raise CheckoutError("not_found", f"No product {product_id[:80]}", param=param)
        if quantity > MAX_QUANTITY:
            raise CheckoutError(
                "quantity_exceeded", f"At most {MAX_QUANTITY} copies per order", param=param
            )
        creators.add(product.creator_id)
        currencies.add(product.currency)
        lines.append(CartLine(product.id, product.title, product.unit_amount, quantity))
    if len(creators) > 1 or len(currencies) > 1:
        raise CheckoutError(
            "unsupported", "One checkout covers one creator and one currency", param="$.line_items"
        )
    return creators.pop(), currencies.pop(), lines


def _line_dicts(lines: Sequence[CartLine]) -> list[dict[str, Any]]:
    return [
        {
            "product_id": line.product_id,
            "title": line.title,
            "unit_amount": line.unit_amount,
            "quantity": line.quantity,
        }
        for line in lines
    ]


async def create(
    app: App,
    caller: Caller,
    product_ids: Sequence[str],
    *,
    currency: str | None = None,
    buyer: dict[str, Any] | None = None,
) -> CheckoutSession:
    async with app.sessions.begin() as db:
        creator_id, priced_in, lines = await _price(db, product_ids)
        if currency and currency.lower() != priced_in:
            raise CheckoutError(
                "unsupported", f"This store sells in {priced_in}", param="$.currency"
            )
        now = app.now()
        session = CheckoutSession(
            id=new_id("cs"),
            creator_id=creator_id,
            channel=caller.channel,
            agent_name=caller.agent_name,
            status=SessionStatus.READY if buyer else SessionStatus.NOT_READY,
            currency=priced_in,
            lines=_line_dicts(lines),
            buyer=buyer,
            created_at=now,
            updated_at=now,
            expires_at=now + SESSION_LIFETIME,
        )
        db.add(session)
        return session


async def _load(
    db: AsyncSession, app: App, caller: Caller, session_id: str, *, lock: bool = False
) -> CheckoutSession:
    query = select(CheckoutSession).where(CheckoutSession.id == session_id)
    session = await db.scalar(query.with_for_update() if lock else query)
    # Another agent's session looks exactly like a missing one.
    if session is None or (session.channel, session.agent_name) != (
        caller.channel,
        caller.agent_name,
    ):
        raise CheckoutError("not_found", "No such checkout session", status=404)
    if is_open(SessionStatus(session.status)) and session.expires_at <= app.now():
        session.status = SessionStatus.EXPIRED
    return session


async def get(app: App, caller: Caller, session_id: str) -> CheckoutSession:
    async with app.sessions.begin() as db:
        return await _load(db, app, caller, session_id)


async def change(
    app: App,
    caller: Caller,
    session_id: str,
    *,
    product_ids: Sequence[str] | None = None,
    buyer: dict[str, Any] | None = None,
) -> CheckoutSession:
    async with app.sessions.begin() as db:
        session = await _load(db, app, caller, session_id, lock=True)
        _require_open(session)
        if product_ids is not None:
            creator_id, _, lines = await _price(db, product_ids)
            if creator_id != session.creator_id:
                raise CheckoutError("unsupported", "One checkout covers one creator")
            session.lines = _line_dicts(lines)
        if buyer is not None:
            session.buyer = buyer
        session.status = SessionStatus.READY if session.buyer else SessionStatus.NOT_READY
        session.updated_at = app.now()
        return session


async def cancel(app: App, caller: Caller, session_id: str) -> CheckoutSession:
    async with app.sessions.begin() as db:
        session = await _load(db, app, caller, session_id, lock=True)
        try:
            session.status = transition(SessionStatus(session.status), SessionStatus.CANCELED)
        except InvalidTransition as exc:
            raise CheckoutError("conflict", str(exc), status=405) from exc
        session.updated_at = app.now()
        return session


def _require_open(session: CheckoutSession) -> None:
    if not is_open(SessionStatus(session.status)):
        raise CheckoutError("conflict", f"This checkout is {session.status}", status=409)


async def signed_checkout(app: App, session: CheckoutSession) -> str:
    """The merchant-signed JWT an AP2 trusted surface shows to the buyer."""
    cart = to_cart(session).to_payload()
    return ap2.sign_checkout(
        app.settings.ap2_key,
        issuer=app.settings.api_url,
        cart=cart,
        cart_hash=hash_cart(cart),
        now=app.now(),
    )


async def complete(
    app: App,
    caller: Caller,
    session_id: str,
    *,
    payment_token: str,
    buyer: dict[str, Any] | None = None,
    ap2_mandate: str | None = None,
) -> Order:
    """Charge the buyer and fulfil the order.

    The charge sits between two transactions. If we crash after it, either the payment
    webhook or the recovery job finishes the order, and Stripe's idempotency key makes sure
    the card is charged once.
    """
    if not payment_token.startswith(_TEST_TOKENS):
        raise CheckoutError(
            "invalid",
            "Only Stripe test payment methods are accepted",
            param="$.payment_data.instrument.credential.token",
        )
    with tracer.start_as_current_span("checkout.complete") as span:
        order = await _start(app, caller, session_id, payment_token, buyer, ap2_mandate)
        span.set_attributes({"order.id": order.id, "checkout.channel": caller.channel})
        return await _charge(app, order.id)


async def _start(
    app: App,
    caller: Caller,
    session_id: str,
    payment_token: str,
    buyer: dict[str, Any] | None,
    ap2_mandate: str | None,
) -> Order:
    async with app.sessions.begin() as db:
        session = await _load(db, app, caller, session_id, lock=True)
        _require_open(session)
        if buyer is not None:
            session.buyer = buyer
        if not session.buyer:
            raise CheckoutError("missing", "Buyer email is required", param="$.buyer.email")
        session.status = SessionStatus.READY
        cart = to_cart(session)
        payload = cart.to_payload()
        cart_hash = hash_cart(payload)
        mandate = _check_mandate(app, ap2_mandate, cart_hash)
        session.status = transition(SessionStatus.READY, SessionStatus.IN_PROGRESS)
        now = app.now()
        session.updated_at = now
        context = trace.get_current_span().get_span_context()
        order = Order(
            id=new_id("ord"),
            session_id=session.id,
            creator_id=session.creator_id,
            channel=session.channel,
            agent_name=session.agent_name,
            buyer_email=session.buyer["email"],
            buyer_email_hash=email_hash(app.settings, session.buyer["email"]),
            amount=cart.total,
            refunded=0,
            currency=session.currency,
            cart=payload,
            cart_hash=cart_hash,
            status="processing",
            payment_token=payment_token,
            risk_level="unknown",
            early_fraud_warning=False,
            ap2=mandate,
            trace_id=f"{context.trace_id:032x}" if context.is_valid else None,
            created_at=now,
        )
        db.add(order)
        await enqueue(
            db,
            RECOVER_JOB,
            {"order_id": order.id},
            run_at=now + RECOVER_AFTER,
            dedupe_key=f"{RECOVER_JOB}:{order.id}",
        )
        return order


def _check_mandate(app: App, mandate: str | None, cart_hash: str) -> dict[str, Any] | None:
    if mandate is None:
        return None
    try:
        verified = ap2.verify_mandate(
            mandate,
            merchant_key=app.settings.ap2_key,
            issuer=app.settings.api_url,
            trusted_issuers=app.settings.ap2_trusted_issuers,
            cart_hash=cart_hash,
            now=app.now(),
        )
    except ap2.MandateRejected as exc:
        raise CheckoutError(exc.code, f"AP2 mandate refused: {exc.description}") from exc
    return {
        "mandate": mandate,
        "issuer_kid": verified.issuer_kid,
        "reference": verified.reference,
        "checkout_hash": verified.checkout_hash,
    }


async def _charge(app: App, order_id: str) -> Order:
    async with app.sessions() as db:
        order = await db.get_one(Order, order_id)
        title = ", ".join(line["title"] for line in order.cart["lines"])
    try:
        payment = await app.payments.charge(
            ChargeRequest(
                order_id=order.id,
                amount=order.amount,
                currency=order.currency,
                payment_token=order.payment_token,
                description=title[:200],
                idempotency_key=f"charge:{order.id}",
            )
        )
    except StripeRejected as exc:
        await _decline(app, order.id, exc.code)
        raise CheckoutError("payment_declined", str(exc), status=402) from exc
    return await finalize(app, order.id, payment)


async def _decline(app: App, order_id: str, code: str) -> None:
    async with app.sessions.begin() as db:
        order = await payouts.lock_order(db, order_id)
        if order is None or order.status != "processing":
            return
        order.status = "declined"
        order.decline_code = code
        await db.execute(
            update(CheckoutSession)
            .where(CheckoutSession.id == order.session_id)
            .values(status=SessionStatus.READY, updated_at=app.now())
        )


async def finalize(app: App, order_id: str, payment: Payment) -> Order:
    """Record the paid order. Safe to call again: only the first call does anything."""
    async with app.sessions.begin() as db:
        order = await payouts.lock_order(db, order_id)
        if order is None:
            raise LookupError(f"no order {order_id}")
        if order.status != "processing":
            return order
        now = app.now()
        order.status = "paid"
        order.paid_at = now
        order.payment_intent_id = payment.intent_id
        order.charge_id = payment.charge_id
        order.risk_level = payment.risk_level
        await db.execute(
            update(CheckoutSession)
            .where(CheckoutSession.id == order.session_id)
            .values(status=SessionStatus.COMPLETED, updated_at=now)
        )
        creator = await db.get_one(Creator, order.creator_id)
        await _record_sale(db, app, order, creator, payment)
        if order.ap2 is not None:
            await consent.record_ap2(db, app, order, order.ap2)
        await fulfillment.deliver(db, app, order)
        await payouts.reassess(db, app, order)
        for kind, payload in (
            (EMAIL_JOB, {"order_id": order.id}),
            (CHECKPOINT_JOB, {"creator_id": order.creator_id}),
        ):
            await enqueue(db, kind, payload, run_at=now, dedupe_key=f"{kind}:{order.id}")
        return order


async def _record_sale(
    db: AsyncSession, app: App, order: Order, creator: Creator, payment: Payment
) -> None:
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.ORDER_PLACED,
        data={
            "cart_hash": order.cart_hash,
            "lines": order.cart["lines"],
            "total": order.amount,
            "currency": order.currency,
            "buyer": order.buyer_email_hash,
            "channel": order.channel,
            "agent": order.agent_name,
            "refund_policy": creator.refund_policy_text,
        },
    )
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.PAYMENT_CAPTURED,
        data={
            "amount": payment.amount,
            "currency": order.currency,
            "charge": payment.charge_id,
            "risk": payment.risk_level,
        },
    )


async def recover(app: App, payload: dict[str, Any]) -> None:
    """Finish an order whose request died around the charge."""
    async with app.sessions() as db:
        order = await db.get(Order, payload["order_id"])
    if order is None or order.status != "processing":
        return
    try:
        await _charge(app, order.id)
    except CheckoutError:
        return


async def send_receipt(app: App, payload: dict[str, Any]) -> None:
    async with app.sessions() as db:
        order = await db.get_one(Order, payload["order_id"])
    token = tokens.issue(app.settings, tokens.TokenKind.BUYER, order.id, app.now())
    titles = ", ".join(line["title"] for line in order.cart["lines"])
    await app.mailer.send(
        Email(
            to=order.buyer_email,
            subject=f"Your receipt for {titles}",
            text=(
                f"Thanks for buying {titles}.\n\n"
                f"Get your file and confirm this purchase:\n{buyer_url(app, token)}\n\n"
                f"Check your signed receipt any time:\n{receipt_url(app, order.id)}\n\n"
                "This is a Stripe test-mode purchase. No real money moved."
            ),
            idempotency_key=f"receipt-{order.id}",
        )
    )


def buyer_url(app: App, token: str) -> str:
    # The token sits in the fragment, so it never reaches a server log.
    return f"{app.settings.web_url}/confirm#{token}"


def receipt_url(app: App, order_id: str) -> str:
    return f"{app.settings.web_url}/r/{order_id}"


async def checkpoint(app: App, payload: dict[str, Any]) -> None:
    await receipts.create_checkpoint(app, payload["creator_id"])


async def order_for_session(app: App, session_id: str) -> Order | None:
    async with app.sessions() as db:
        order: Order | None = await db.scalar(
            select(Order).where(Order.session_id == session_id, Order.status != "declined")
        )
        return order
