"""Deliver fingerprinted files and log every time one is opened."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from packages.application import payouts, tokens
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.application.privacy import client_hash, coarse_network
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.evidence.fingerprint import fingerprint_id, fingerprint_pdf
from packages.ledger.canonical import sha256_hex
from packages.storage.models import AccessEvent, Delivery, Order, Product


async def deliver(session: AsyncSession, app: App, order: Order) -> None:
    for line in order.cart["lines"]:
        product = await session.scalar(
            select(Product).where(Product.id == line["product"]).options(undefer(Product.asset))
        )
        assert product is not None
        now = app.now()
        fingerprint = fingerprint_id(order.id, product.id)
        content = fingerprint_pdf(
            product.asset, order_id=order.id, fingerprint=fingerprint, delivered_at=now
        )
        delivery = Delivery(
            id=new_id("dlv"),
            order_id=order.id,
            product_id=product.id,
            filename=product.filename,
            fingerprint=fingerprint,
            sha256=sha256_hex(content),
            content=content,
            size=len(content),
            delivered_at=now,
        )
        session.add(delivery)
        await record(
            session,
            app,
            creator_id=order.creator_id,
            order_id=order.id,
            kind=EntryKind.FILE_DELIVERED,
            data={
                "product": product.id,
                "fingerprint": fingerprint,
                "sha256": delivery.sha256,
                "size": delivery.size,
            },
        )


@dataclass(frozen=True, slots=True)
class Download:
    filename: str
    content: bytes
    sha256: str


async def open_download(
    app: App, token: str, *, address: str | None, user_agent: str
) -> Download | None:
    """Serve the stored bytes and record the access before they leave."""
    delivery_id = tokens.read(app.settings, tokens.TokenKind.DOWNLOAD, token, app.now())
    if delivery_id is None:
        return None
    async with app.sessions.begin() as session:
        delivery = await session.scalar(
            select(Delivery).where(Delivery.id == delivery_id).options(undefer(Delivery.content))
        )
        if delivery is None:
            return None
        order = await payouts.lock_order(session, delivery.order_id)
        if order is None or order.status not in {"paid", "partially_refunded"}:
            return None
        event = AccessEvent(
            id=new_id("acc"),
            delivery_id=delivery.id,
            order_id=order.id,
            network=coarse_network(address),
            client=client_hash(app.settings, user_agent),
            at=app.now(),
        )
        session.add(event)
        await record(
            session,
            app,
            creator_id=order.creator_id,
            order_id=order.id,
            kind=EntryKind.FILE_ACCESSED,
            data={
                "fingerprint": delivery.fingerprint,
                "sha256": delivery.sha256,
                "network": event.network,
                "client": event.client,
            },
        )
        await payouts.reassess(session, app, order)
        return Download(delivery.filename, delivery.content, delivery.sha256)
