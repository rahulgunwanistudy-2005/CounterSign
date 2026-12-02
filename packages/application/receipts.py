"""Checkpoints and receipts."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application.app import App
from packages.domain.consent import ConsentLevel
from packages.ledger.chain import Entry, Link
from packages.ledger.checkpoint import Checkpoint, make_checkpoint
from packages.ledger.merkle import inclusion_proof
from packages.ledger.receipt import ReceiptEntry, make_receipt
from packages.storage.models import Consent, Delivery, LedgerCheckpoint, LedgerEntry, Order


def to_link(row: LedgerEntry) -> Link:
    return Link(
        seq=row.seq,
        prev_hash=row.prev_hash,
        payload_hash=row.payload_hash,
        entry_hash=row.entry_hash,
        key_id=row.key_id,
        signature=row.signature,
    )


def to_checkpoint(row: LedgerCheckpoint) -> Checkpoint:
    return Checkpoint(
        chain=row.creator_id,
        size=row.size,
        root=row.root,
        at=row.at,
        key_id=row.key_id,
        signature=row.signature,
    )


async def latest_checkpoint(session: AsyncSession, creator_id: str) -> LedgerCheckpoint | None:
    row: LedgerCheckpoint | None = await session.scalar(
        select(LedgerCheckpoint)
        .where(LedgerCheckpoint.creator_id == creator_id)
        .order_by(LedgerCheckpoint.size.desc())
        .limit(1)
    )
    return row


async def _hashes(session: AsyncSession, creator_id: str, size: int | None = None) -> list[str]:
    query = select(LedgerEntry.entry_hash).where(LedgerEntry.creator_id == creator_id)
    if size is not None:
        query = query.where(LedgerEntry.seq <= size)
    return list(await session.scalars(query.order_by(LedgerEntry.seq)))


async def create_checkpoint(app: App, creator_id: str) -> None:
    async with app.sessions.begin() as session:
        hashes = await _hashes(session, creator_id)
        latest = await latest_checkpoint(session, creator_id)
        if not hashes or (latest and latest.size >= len(hashes)):
            return
        checkpoint = make_checkpoint(app.settings.signing_key, creator_id, hashes, app.now())
        await session.execute(
            insert(LedgerCheckpoint)
            .values(
                creator_id=creator_id,
                size=checkpoint.size,
                root=checkpoint.root,
                at=checkpoint.at,
                key_id=checkpoint.key_id,
                signature=checkpoint.signature,
            )
            .on_conflict_do_nothing()
        )


async def best_consent(session: AsyncSession, order_id: str) -> Consent | None:
    row: Consent | None = await session.scalar(
        select(Consent)
        .where(Consent.order_id == order_id)
        .order_by(Consent.level.desc(), Consent.verified_at)
        .limit(1)
    )
    return row


async def build_receipt(session: AsyncSession, app: App, order: Order) -> dict[str, Any]:
    entries = list(
        await session.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.creator_id == order.creator_id, LedgerEntry.order_id == order.id)
            .order_by(LedgerEntry.seq)
        )
    )
    checkpoint = await latest_checkpoint(session, order.creator_id)
    covered = (
        await _hashes(session, order.creator_id, checkpoint.size) if checkpoint is not None else []
    )
    consent = await best_consent(session, order.id)
    deliveries = await session.scalars(select(Delivery).where(Delivery.order_id == order.id))
    return make_receipt(
        app.settings.signing_key,
        chain=order.creator_id,
        order={
            "id": order.id,
            "channel": order.channel,
            "agent": order.agent_name,
            "amount": order.amount,
            "currency": order.currency,
            "paid_at": order.paid_at.isoformat() if order.paid_at else None,
            "files": [
                {"name": item.filename, "sha256": item.sha256, "fingerprint": item.fingerprint}
                for item in deliveries
            ],
        },
        cart=order.cart,
        consent=(
            {
                "level": ConsentLevel(consent.level).label,
                "method": consent.method,
                "proof": consent.proof,
            }
            if consent
            else None
        ),
        entries=[
            ReceiptEntry(
                Entry(to_link(row), row.payload_jcs),
                inclusion_proof(covered, row.seq - 1) if row.seq <= len(covered) else [],
            )
            for row in entries
        ],
        checkpoint=to_checkpoint(checkpoint) if checkpoint else None,
    )
