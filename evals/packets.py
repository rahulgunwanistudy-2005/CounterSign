"""Is every evidence field the ledger can support really in the submitted packet?

One dispute per Stripe reason and proof level runs through the whole pipeline. The submitted
evidence is then compared with the playbook, field by field.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select

from evals.report import save
from evals.world import SETUP, open_file, open_world
from packages.application import consent
from packages.domain.disputes import DisputeReason
from packages.evidence.playbooks import PLAYBOOKS
from packages.storage.models import Dispute, Order
from tests.support.world import World
from tools.stripe_simulator.server import DISPUTE_REASONS


async def _full(world: World, order: Order) -> None:
    await consent.confirm_email(world.app, order)
    await open_file(world, order)


async def _no_consent(world: World, order: Order) -> None:
    await open_file(world, order)


async def _never_opened(world: World, order: Order) -> None:
    await consent.confirm_email(world.app, order)


PROOFS: dict[str, Callable[[World, Order], Awaitable[None]]] = {
    "consent, delivered, opened": _full,
    "delivered, opened": _no_consent,
    "consent, delivered": _never_opened,
}


async def run() -> None:
    rows: list[dict[str, Any]] = []
    async with open_world() as world:
        for reason in DisputeReason:
            # Stripe has test cards for only some reasons, so the simulator gets one per reason.
            card = f"pm_card_eval_{reason}"
            DISPUTE_REASONS[card] = reason
            for proof, collect in PROOFS.items():
                order = await world.buy(card=card)
                await collect(world, order)
                await world.settle()
                async with world.app.sessions() as db:
                    dispute = await db.scalar(select(Dispute).where(Dispute.order_id == order.id))
                assert dispute is not None
                sent = world.stripe.state.disputes[dispute.stripe_id]["evidence"]
                expected = [item.value for item in PLAYBOOKS[reason].items]
                supported = [name for name in expected if name not in dispute.missing]
                rows.append(
                    {
                        "reason": reason.value,
                        "proof": proof,
                        "playbook_fields": len(expected),
                        "ledger_supports": len(supported),
                        "submitted": sum(bool(sent.get(name)) for name in supported),
                        "not_supported": dispute.missing,
                    }
                )
    supported = sum(row["ledger_supports"] for row in rows)
    submitted = sum(row["submitted"] for row in rows)
    save(
        "packets",
        f"{SETUP} {len(DisputeReason)} reasons, {len(PROOFS)} proof levels, no model.",
        {
            "disputes": len(rows),
            "fields_the_ledger_supports": supported,
            "fields_submitted": submitted,
            "playbook_fields": sum(row["playbook_fields"] for row in rows),
            "rows": rows,
        },
    )
