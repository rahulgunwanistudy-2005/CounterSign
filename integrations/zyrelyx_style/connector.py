"""Moves catalogs in and order notices out, through the ports."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from integrations.zyrelyx_style.ports import (
    CatalogSource,
    OrderNotice,
    OrderSink,
    PayoutAccount,
)
from packages.domain.consent import ConsentLevel
from packages.domain.release import Tier
from packages.storage.database import Sessions
from packages.storage.models import Consent, Creator, Order, PayoutHold, Product


async def sync_catalog(sessions: Sessions, source: CatalogSource, accounts: PayoutAccount) -> int:
    """Copy every shop and product in. Safe to repeat: rows are updated in place."""
    shops = await source.shops()
    async with sessions.begin() as db:
        for shop in shops:
            profile = {
                "handle": shop.handle,
                "name": shop.name,
                "bio": shop.bio,
                "refund_policy_text": shop.refunds.text,
                "refund_policy": {
                    "window_days": shop.refunds.window_days,
                    "auto_limit": shop.refunds.auto_limit,
                    "refund_on_early_fraud_warning": shop.refunds.refund_on_early_fraud_warning,
                },
            }
            row = insert(Creator).values(
                id=shop.id, stripe_account_id=await accounts.account_for(shop.id), **profile
            )
            # Keep a payout account that is already set, so a sync can never redirect money.
            account = func.coalesce(Creator.stripe_account_id, row.excluded.stripe_account_id)
            await db.execute(
                row.on_conflict_do_update(
                    index_elements=["id"], set_={**profile, "stripe_account_id": account}
                )
            )
            for product in shop.products:
                values = {
                    "creator_id": shop.id,
                    "title": product.title,
                    "description": product.description,
                    "unit_amount": product.unit_amount,
                    "currency": product.currency,
                    "asset": product.content,
                    "filename": product.filename,
                }
                await db.execute(
                    insert(Product)
                    .values(id=product.id, **values)
                    .on_conflict_do_update(index_elements=["id"], set_=values)
                )
    return len(shops)


async def send_orders(sessions: Sessions, sink: OrderSink, web_url: str, since: datetime) -> int:
    """Tell the platform about every sale paid since `since`, oldest first."""
    level = select(Consent.order_id, func.max(Consent.level).label("level"))
    consents = level.group_by(Consent.order_id).subquery()
    async with sessions() as db:
        rows = await db.execute(
            select(Order, PayoutHold, consents.c.level)
            .join(PayoutHold, PayoutHold.order_id == Order.id)
            .outerjoin(consents, consents.c.order_id == Order.id)
            .where(Order.paid_at >= since)
            .order_by(Order.paid_at)
        )
        notices = [
            OrderNotice(
                order_id=order.id,
                shop_id=order.creator_id,
                channel=order.channel,
                amount=order.amount,
                refunded=order.refunded,
                currency=order.currency,
                paid_at=order.paid_at,
                consent=ConsentLevel(consent or 0).label,
                payout_tier=Tier(hold.tier).name,
                payout_at=hold.policy_release_at,
                receipt_url=f"{web_url}/r/{order.id}",
            )
            for order, hold, consent in rows
        ]
    for notice in notices:
        await sink.receive(notice)
    return len(notices)
