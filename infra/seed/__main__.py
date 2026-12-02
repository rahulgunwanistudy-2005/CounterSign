"""Load the demo catalog. Safe to run again: existing rows are updated in place."""

import asyncio
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy.dialects.postgresql import insert

from infra.seed.catalog import CATALOG, SeedCreator, SeedProduct
from packages.settings import Settings
from packages.storage.database import Sessions, build_engine, build_sessions
from packages.storage.models import Creator, Product

SIMULATED_ACCOUNT = "acct_sim_{handle}"


def render_product(creator: SeedCreator, product: SeedProduct) -> bytes:
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=A4, invariant=True)
    canvas.setTitle(product.title)
    canvas.setAuthor(creator.name)
    for number, (heading, body) in enumerate(product.pages, start=1):
        canvas.setFont("Times-Roman", 11)
        canvas.drawString(72, 780, f"{product.title}  |  {creator.name}")
        canvas.line(72, 770, 523, 770)
        canvas.setFont("Times-Roman", 26)
        canvas.drawString(72, 720, heading)
        canvas.setFont("Times-Roman", 13)
        for index, line in enumerate(simpleSplit(body, "Times-Roman", 13, 451)):
            canvas.drawString(72, 685 - index * 20, line)
        canvas.drawRightString(523, 48, str(number))
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


async def seed(sessions: Sessions, *, simulated: bool) -> None:
    async with sessions.begin() as db:
        for creator in CATALOG:
            profile = {
                "handle": creator.handle,
                "name": creator.name,
                "bio": creator.bio,
                "refund_policy_text": creator.refund_policy_text,
                "refund_policy": {
                    "window_days": creator.window_days,
                    "auto_limit": creator.auto_limit,
                    "refund_on_early_fraud_warning": creator.refund_on_early_fraud_warning,
                },
            }
            account = SIMULATED_ACCOUNT.format(handle=creator.handle) if simulated else None
            # A real connected account is set by tools.stripe_bootstrap and never overwritten.
            await db.execute(
                insert(Creator)
                .values(id=creator.id, stripe_account_id=account, **profile)
                .on_conflict_do_update(index_elements=["id"], set_=profile)
            )
            for product in creator.products:
                values = {
                    "creator_id": creator.id,
                    "title": product.title,
                    "description": product.description,
                    "unit_amount": product.unit_amount,
                    "currency": "usd",
                    "asset": render_product(creator, product),
                    "filename": product.filename,
                }
                await db.execute(
                    insert(Product)
                    .values(id=product.id, **values)
                    .on_conflict_do_update(index_elements=["id"], set_=values)
                )


async def main() -> None:
    settings = Settings()
    engine = build_engine(settings.database_url)
    try:
        await seed(build_sessions(engine), simulated=settings.payments_are_simulated)
    finally:
        await engine.dispose()
    print(f"Seeded {len(CATALOG)} creators")


if __name__ == "__main__":
    asyncio.run(main())
