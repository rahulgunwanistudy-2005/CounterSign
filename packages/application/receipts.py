"""Issue a verdict receipt for an order, signing a fresh checkpoint of the creator's chain."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from packages.application.app import App
from packages.ledger.chain import Entry, Link
from packages.ledger.checkpoint import Checkpoint, make_checkpoint
from packages.ledger.merkle import inclusion_proof
from packages.ledger.receipt import ReceiptEntry, make_receipt
from packages.storage.models import Case, Delivery, LedgerCheckpoint, LedgerEntry, Order


async def for_order(app: App, order_id: str) -> dict[str, Any] | None:
    async with app.sessions.begin() as db:
        order = await db.get(Order, order_id)
        if order is None or order.paid_at is None:
            return None
        chain = (
            await db.scalars(
                select(LedgerEntry)
                .where(LedgerEntry.creator_id == order.creator_id)
                .order_by(LedgerEntry.seq)
            )
        ).all()
        hashes = [row.entry_hash for row in chain]
        latest = await db.scalar(
            select(LedgerCheckpoint)
            .where(LedgerCheckpoint.creator_id == order.creator_id)
            .order_by(LedgerCheckpoint.size.desc())
            .limit(1)
        )
        if latest is not None and latest.size == len(hashes):
            checkpoint = Checkpoint(
                order.creator_id,
                latest.size,
                latest.root,
                latest.at,
                latest.key_id,
                latest.signature,
            )
        else:
            checkpoint = make_checkpoint(
                app.settings.signing_key, order.creator_id, hashes, app.now()
            )
            await db.execute(
                insert(LedgerCheckpoint)
                .values(
                    creator_id=order.creator_id,
                    size=checkpoint.size,
                    root=checkpoint.root,
                    at=checkpoint.at,
                    key_id=checkpoint.key_id,
                    signature=checkpoint.signature,
                )
                .on_conflict_do_nothing()
            )
        delivery = await db.scalar(
            select(Delivery)
            .where(Delivery.order_id == order_id, Delivery.current)
            .order_by(Delivery.delivered_at.desc())
            .limit(1)
        )
        case = await db.scalar(
            select(Case).where(Case.order_id == order_id).order_by(Case.opened_at.desc()).limit(1)
        )
    mine = [(index, row) for index, row in enumerate(chain) if row.order_id == order_id]
    entries = [
        ReceiptEntry(
            Entry(
                Link(
                    row.seq,
                    row.prev_hash,
                    row.payload_hash,
                    row.entry_hash,
                    row.key_id,
                    row.signature,
                ),
                row.payload_jcs,
            ),
            inclusion_proof(hashes, index),
        )
        for index, row in mine
    ]
    subject = {
        "order": order.id,
        "amount": order.amount,
        "refunded": order.refunded,
        "currency": order.currency,
        "listing_hash": order.listing_hash,
        "file_sha256": delivery.sha256 if delivery else None,
        "case": case.id if case else None,
        "outcome": case.outcome if case else None,
        "payments": "razorpay_simulator" if order.simulated else "razorpay_test_mode",
    }
    return make_receipt(
        app.settings.signing_key,
        chain=order.creator_id,
        subject=subject,
        entries=entries,
        checkpoint=checkpoint,
    )
