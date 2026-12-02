"""Load the demo catalog. Safe to run again: existing rows are updated in place."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from infra.seed.catalog import CATALOG, SeedCreator, SeedProduct
from integrations.zyrelyx_style.connector import sync_catalog
from integrations.zyrelyx_style.ports import Product, RefundTerms, Shop
from packages.settings import Settings
from packages.storage.database import Sessions, build_engine, build_sessions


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


class DemoCatalog:
    """The demo shops, offered through the same port a platform would implement."""

    async def shops(self) -> Sequence[Shop]:
        return [
            Shop(
                id=creator.id,
                handle=creator.handle,
                name=creator.name,
                bio=creator.bio,
                refunds=RefundTerms(
                    creator.refund_policy_text,
                    creator.window_days,
                    creator.auto_limit,
                    creator.refund_on_early_fraud_warning,
                ),
                products=tuple(
                    Product(
                        id=product.id,
                        title=product.title,
                        description=product.description,
                        unit_amount=product.unit_amount,
                        currency="usd",
                        filename=product.filename,
                        content=render_product(creator, product),
                    )
                    for product in creator.products
                ),
            )
            for creator in CATALOG
        ]


@dataclass(frozen=True, slots=True)
class DemoAccounts:
    """Made-up accounts for the simulator. Real ones come from tools.stripe_bootstrap."""

    simulated: bool

    async def account_for(self, shop_id: str) -> str | None:
        return f"acct_sim_{shop_id}" if self.simulated else None


async def seed(sessions: Sessions, *, simulated: bool) -> None:
    await sync_catalog(sessions, DemoCatalog(), DemoAccounts(simulated))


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
