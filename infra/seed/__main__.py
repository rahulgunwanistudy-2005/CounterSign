"""Load the demo stores. Safe to run again: unchanged listings are left alone.

python -m infra.seed            stores only
python -m infra.seed --sales    stores, plus a few sales and reports run through the real code
                                (simulator mode only)
"""

import asyncio
import hashlib
import sys

from infra.seed.catalog import creators
from packages.application import catalog
from packages.application.app import build_app
from packages.settings import Settings
from packages.storage.database import build_engine, build_sessions


def linked_account(settings: Settings, handle: str, route: bool) -> str | None:
    if not route:
        return None
    if settings.payments_are_simulated:
        return "acc_" + hashlib.sha256(handle.encode()).hexdigest()[:14]
    return settings.razorpay_linked_account or None


async def main(with_sales: bool) -> None:
    settings = Settings()
    engine = build_engine(settings.database_url)
    app = build_app(settings, build_sessions(engine))
    try:
        async with app.sessions.begin() as db:
            for demo in creators():
                creator = await catalog.ensure_creator(
                    db,
                    handle=demo.handle,
                    name=demo.name,
                    bio=demo.bio,
                    city=demo.city,
                    razorpay_account=linked_account(settings, demo.handle, demo.route),
                )
                for product in demo.products:
                    await catalog.publish(db, app, creator, product)
        if with_sales:
            from infra.seed.sales import run_sales

            await run_sales(app)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main("--sales" in sys.argv))
