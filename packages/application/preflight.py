"""The buyer's check, run by the creator before any buyer has to report anything.

Same listing reader, same inspector, same rule, no money and no ledger entry. A creator sees
which promises the file keeps and fixes the listing or the file before the first sale.
"""

import asyncio
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import undefer

from packages.application import catalog, trusted_facts
from packages.application.agents import read_listing_claims
from packages.application.app import App
from packages.domain.provenance import Trusted, TrustedSource
from packages.domain.verdict import PayoutState, SaleFacts, decide
from packages.inspection.inspect import inspect
from packages.listing.snapshot import Listing
from packages.storage.models import Product, ProductVersion

SAMPLE_PRICE = 100_00


class PreflightView(BaseModel):
    slug: str
    version: int
    outcome: str
    reasons: list[str]
    claims: list[dict[str, Any]]
    results: list[dict[str, Any]]
    totals: dict[str, Any]
    problems: list[str]
    read_by: str


async def check(app: App, creator_id: str, slug: str) -> PreflightView | None:
    async with app.sessions() as db:
        product = await db.scalar(
            select(Product).where(Product.creator_id == creator_id, Product.slug == slug)
        )
        if product is None:
            return None
        current = await catalog.current_version(db, product)
        version = await db.scalar(
            select(ProductVersion)
            .where(ProductVersion.id == current.id)
            .options(undefer(ProductVersion.file))
        )
    assert version is not None
    listing = Listing.from_json(version.listing)
    reading = await read_listing_claims(app.model, listing.fields())
    found = await asyncio.wait_for(asyncio.to_thread(inspect, version.filename, version.file), 60)
    now = datetime.now(UTC)
    verdict = decide(
        Trusted(reading.claims, TrustedSource.LISTING),
        Trusted(found, TrustedSource.INSPECTION),
        SaleFacts(
            Trusted(max(listing.price, SAMPLE_PRICE), TrustedSource.PLATFORM_POLICY),
            Trusted(0, TrustedSource.PLATFORM_POLICY),
            Trusted(now, TrustedSource.PLATFORM_POLICY),
            Trusted(now, TrustedSource.PLATFORM_POLICY),
            Trusted(PayoutState.HELD, TrustedSource.PLATFORM_POLICY),
        ),
        trusted_facts.verdict_policy(app),
    )
    return PreflightView(
        slug=slug,
        version=version.version,
        outcome=verdict.outcome.value,
        reasons=[r.value for r in verdict.reasons],
        claims=[c.to_json() for c in reading.claims],
        results=[r.to_json() for r in verdict.results],
        totals={
            u.value: {"amount": t.amount, "reading": t.reading, "unmeasured": t.unmeasured}
            for u, t in found.totals.items()
        },
        problems=list(found.problems),
        read_by=reading.worker.name,
    )
