"""Refunds: pull the creator's held share back, then refund the buyer, then record both.

The Razorpay calls are check-then-act with keys built from the amount refunded before this
refund, which only changes when the final transaction commits. A crash or timeout at any point
is retried by the queue and finds what the first attempt already did.
"""

from opentelemetry import trace

from packages.application import payouts
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.domain.entries import EntryKind
from packages.domain.money import Funding, fund_refund
from packages.storage.models import Order, Payout, Refund

tracer = trace.get_tracer(__name__)


class NothingToRefund(Exception):
    pass


async def issue(
    app: App, order_id: str, amount: int, *, case_id: str | None, reason: str
) -> Refund:
    async with app.sessions() as db:
        order = await db.get_one(Order, order_id)
        payout = await db.get(Payout, order_id)
    amount = min(amount, order.amount - order.refunded)
    if amount <= 0 or order.razorpay_payment is None:
        raise NothingToRefund(order_id)
    funding = _funding(order, payout, amount)
    key = f"{order.id}:{order.refunded}"
    reversal_id = None
    with tracer.start_as_current_span("razorpay.refund") as span:
        span.set_attributes({"refund.amount": amount, "refund.from_creator": funding.from_creator})
        if (
            payout is not None
            and payout.mode == "route"
            and payout.transfer_id
            and funding.from_creator
        ):
            reversal_id = await app.rails.reverse(
                payout.transfer_id, funding.from_creator, key=f"rev:{key}"
            )
        refund = await app.rails.refund(order.razorpay_payment, amount, key=f"rfd:{key}")
    async with app.sessions.begin() as db:
        locked = await payouts.lock_order(db, order_id)
        assert locked is not None
        if f"{locked.id}:{locked.refunded}" != key:
            # Another attempt finished first and recorded it.
            existing = await db.get(Refund, _refund_row_id(refund.id))
            if existing is not None:
                return existing
        held = await payouts.lock_payout(db, order_id)
        locked.refunded += amount
        locked.status = "refunded" if locked.refunded >= locked.amount else "partially_refunded"
        row = Refund(
            id=_refund_row_id(refund.id),
            order_id=order_id,
            case_id=case_id,
            razorpay_refund=refund.id,
            amount=amount,
            from_creator=funding.from_creator,
            from_platform=funding.from_platform,
            reversal_id=reversal_id,
            status=refund.status,
            created_at=app.now(),
        )
        db.add(row)
        if held is not None and funding.from_creator:
            held.reversed += funding.from_creator
            held.updated_at = app.now()
            if held.reversed >= held.amount:
                held.on_hold = False
                held.hold_reason = "nothing_left_to_pay"
            await record(
                db,
                app,
                creator_id=locked.creator_id,
                order_id=order_id,
                case_id=case_id,
                kind=EntryKind.PAYOUT_REVERSED,
                data={
                    "amount": funding.from_creator,
                    "mode": held.mode,
                    "transfer": held.transfer_id,
                    "reversal": reversal_id,
                    "from_hold": held.released_at is None,
                },
            )
        await record(
            db,
            app,
            creator_id=locked.creator_id,
            order_id=order_id,
            case_id=case_id,
            kind=EntryKind.REFUND_ISSUED,
            data={
                "refund": refund.id,
                "amount": amount,
                "from_creator": funding.from_creator,
                "from_platform": funding.from_platform,
                "currency": locked.currency,
                "reason": reason,
            },
        )
    return row


def _funding(order: Order, payout: Payout | None, amount: int) -> Funding:
    if payout is None:
        return Funding(0, amount)
    return fund_refund(
        amount=amount,
        paid=order.amount,
        refunded=order.refunded,
        share=payout.amount,
        reversed_=payout.reversed,
    )


def _refund_row_id(razorpay_refund: str) -> str:
    return f"rfd_{razorpay_refund.removeprefix('rfnd_')}"
