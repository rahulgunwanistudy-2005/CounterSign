"""The creator's share: held at the sale, held longer while a report is open, then released.

With Route the hold is the transfer's on_hold flag at Razorpay. Without Route (mode "ledger")
the platform keeps the money and this table and the ledger are the hold.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application.app import App
from packages.application.ledger_writer import record
from packages.domain.cases import OPEN
from packages.domain.entries import EntryKind
from packages.domain.payouts import HoldReason, PayoutPolicy, decide_hold
from packages.razorpay.gateway import RazorpayRejected
from packages.storage.models import Case, Order, Payout
from packages.storage.outbox import enqueue

RELEASE_JOB = "payout.release"


def policy(app: App) -> PayoutPolicy:
    return PayoutPolicy(hold=app.settings.hold)


async def lock_order(db: AsyncSession, order_id: str) -> Order | None:
    found: Order | None = await db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return found


async def lock_payout(db: AsyncSession, order_id: str) -> Payout | None:
    found: Payout | None = await db.scalar(
        select(Payout)
        .where(Payout.order_id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return found


async def has_open_case(db: AsyncSession, order_id: str) -> bool:
    found = await db.scalar(
        select(Case.id).where(Case.order_id == order_id, Case.status.in_(list(OPEN))).limit(1)
    )
    return found is not None


async def schedule_release(db: AsyncSession, payout: Payout, at: datetime) -> None:
    await enqueue(
        db,
        RELEASE_JOB,
        {"order_id": payout.order_id},
        run_at=at,
        dedupe_key=f"release:{payout.order_id}:{int(at.timestamp())}",
    )


async def extend_for_report(app: App, order_id: str, case_id: str) -> str:
    """Hold with no end date while the report is open. Returns a sentence for the trace."""
    async with app.sessions() as db:
        payout = await db.get(Payout, order_id)
    if payout is None:
        return "No payout to hold."
    if payout.released_at is not None:
        return "The payout was already released, so there is nothing left to hold."
    if payout.mode == "route" and payout.transfer_id:
        try:
            await app.rails.set_hold(payout.transfer_id, until=None)
        except RazorpayRejected as exc:
            return f"Razorpay would not extend the hold: {exc}"
    async with app.sessions.begin() as db:
        locked = await lock_payout(db, order_id)
        assert locked is not None
        order = await db.get_one(Order, order_id)
        locked.on_hold = True
        locked.hold_until = None
        locked.hold_reason = HoldReason.OPEN_REPORT.value
        locked.updated_at = app.now()
        await record(
            db,
            app,
            creator_id=order.creator_id,
            order_id=order_id,
            case_id=case_id,
            kind=EntryKind.PAYOUT_HOLD_EXTENDED,
            data={"mode": locked.mode, "transfer": locked.transfer_id, "until": None},
        )
    where = "on Razorpay Route" if payout.mode == "route" else "in the ledger"
    return f"The creator's share is held {where} until the report is decided."


async def restore(app: App, order_id: str, case_id: str | None) -> str:
    """The report closed without a full refund: back to the normal schedule."""
    async with app.sessions() as db:
        order = await db.get_one(Order, order_id)
        payout = await db.get(Payout, order_id)
        open_case = await has_open_case(db, order_id)
    if payout is None or payout.released_at is not None:
        return "Nothing left to restore."
    if payout.reversed >= payout.amount:
        return "Nothing left to pay out: the creator's whole share went to the refund."
    assert order.paid_at is not None
    decision = decide_hold(
        paid_at=order.paid_at,
        now=app.now(),
        open_report=open_case,
        remaining_share=payout.amount - payout.reversed,
        policy=policy(app),
        scale=app.settings.clock_scale,
    )
    if decision.on_hold and decision.until is None:
        return "Another report is open, so the hold stays."
    if not decision.on_hold:
        return await release(app, order_id)
    assert decision.until is not None
    if payout.mode == "route" and payout.transfer_id:
        await app.rails.set_hold(payout.transfer_id, until=decision.until)
    async with app.sessions.begin() as db:
        locked = await lock_payout(db, order_id)
        assert locked is not None
        locked.on_hold = True
        locked.hold_until = decision.until
        locked.hold_reason = decision.reason.value
        locked.updated_at = app.now()
        await record(
            db,
            app,
            creator_id=order.creator_id,
            order_id=order_id,
            case_id=case_id,
            kind=EntryKind.PAYOUT_HOLD_RESTORED,
            data={"until": decision.until.isoformat(), "transfer": locked.transfer_id},
        )
        await schedule_release(db, locked, decision.until)
    return "The hold is back on its normal schedule."


async def release(app: App, order_id: str) -> str:
    async with app.sessions() as db:
        order = await db.get_one(Order, order_id)
        payout = await db.get(Payout, order_id)
        open_case = await has_open_case(db, order_id)
    if payout is None or payout.released_at is not None:
        return "Already released."
    if payout.reversed >= payout.amount:
        return "Nothing left to release."
    if open_case:
        return "A report is open, so the payout waits."
    assert order.paid_at is not None
    decision = decide_hold(
        paid_at=order.paid_at,
        now=app.now(),
        open_report=False,
        remaining_share=payout.amount - payout.reversed,
        policy=policy(app),
        scale=app.settings.clock_scale,
    )
    if decision.on_hold:
        return "Not due yet."
    left = payout.amount - payout.reversed
    if left > 0 and payout.mode == "route" and payout.transfer_id:
        await app.rails.release(payout.transfer_id)
    async with app.sessions.begin() as db:
        locked = await lock_payout(db, order_id)
        assert locked is not None
        if locked.released_at is not None:
            return "Already released."
        locked.on_hold = False
        locked.released_at = app.now()
        locked.hold_reason = decision.reason.value
        locked.updated_at = app.now()
        await record(
            db,
            app,
            creator_id=order.creator_id,
            order_id=order_id,
            kind=EntryKind.PAYOUT_RELEASED,
            data={"amount": left, "mode": locked.mode, "transfer": locked.transfer_id},
        )
    return "Released to the creator."


async def run_release(app: App, payload: dict[str, str]) -> None:
    await release(app, payload["order_id"])
