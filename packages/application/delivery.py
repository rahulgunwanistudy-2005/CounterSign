"""Serve the delivered file and record every time it is opened."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import undefer

from packages.application import payouts, tokens
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.application.privacy import client_hash, coarse_network
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.storage.models import AccessEvent, Delivery, ProductVersion


@dataclass(frozen=True, slots=True)
class Download:
    filename: str
    content: bytes
    sha256: str


async def file_bytes(app: App, delivery: Delivery) -> bytes:
    async with app.sessions() as db:
        version = await db.scalar(
            select(ProductVersion)
            .where(ProductVersion.id == delivery.version_id)
            .options(undefer(ProductVersion.file))
        )
    assert version is not None
    return version.file


async def open_download(
    app: App, token: str, *, address: str | None, user_agent: str
) -> Download | None:
    """Record the access, then hand over the exact bytes whose hash the ledger holds."""
    delivery_id = tokens.read(app.settings, tokens.TokenKind.DOWNLOAD, token, app.now())
    if delivery_id is None:
        return None
    async with app.sessions.begin() as db:
        delivery = await db.get(Delivery, delivery_id)
        if delivery is None:
            return None
        order = await payouts.lock_order(db, delivery.order_id)
        if order is None or order.paid_at is None or order.refunded >= order.amount:
            return None
        event = AccessEvent(
            id=new_id("acc"),
            delivery_id=delivery.id,
            order_id=order.id,
            network=coarse_network(address),
            client=client_hash(app.settings, user_agent),
            at=app.now(),
        )
        db.add(event)
        await record(
            db,
            app,
            creator_id=order.creator_id,
            order_id=order.id,
            kind=EntryKind.FILE_ACCESSED,
            data={"delivery": delivery.id, "sha256": delivery.sha256, "network": event.network},
        )
    content = await file_bytes(app, delivery)
    return Download(delivery.filename, content, delivery.sha256)
