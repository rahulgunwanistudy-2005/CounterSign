"""How long from Stripe's dispute webhook to submitted evidence?"""

from datetime import timedelta

from sqlalchemy import select

from evals.report import percentile, save
from evals.world import SETUP, configured_model, open_file, open_world, with_model
from packages.application import consent
from packages.storage.models import LedgerEntry

DISPUTES = 50


async def run() -> None:
    model = configured_model()
    async with open_world() as world:
        if model:
            world = with_model(world, model)
        for _ in range(DISPUTES):
            order = await world.buy(card="pm_card_createDispute")
            await consent.confirm_email(world.app, order)
            await open_file(world, order)
            await world.settle()
        async with world.app.sessions() as db:
            entries = list(
                await db.scalars(
                    select(LedgerEntry)
                    .where(LedgerEntry.kind.in_(["dispute.opened", "dispute.evidence_submitted"]))
                    .order_by(LedgerEntry.seq)
                )
            )
    opened = {item.order_id: item.created_at for item in entries if item.kind == "dispute.opened"}
    waits = [
        (item.created_at - opened[item.order_id]) / timedelta(milliseconds=1)
        for item in entries
        if item.kind == "dispute.evidence_submitted"
    ]
    save(
        "latency",
        f"{SETUP} {DISPUTES} disputes, one after another. "
        "Jobs start as soon as they are queued, so the worker's polling wait is not included. "
        + (
            f"Model calls to {model.name} included."
            if model
            else "No model key, so no model calls are included."
        ),
        {
            "disputes": DISPUTES,
            "submitted": len(waits),
            "p50_ms": round(percentile(waits, 50)),
            "p95_ms": round(percentile(waits, 95)),
            "slowest_ms": round(max(waits)),
        },
    )
