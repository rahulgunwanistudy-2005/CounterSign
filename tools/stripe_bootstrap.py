"""Prepare a Stripe sandbox: a connected test account per demo creator, and the webhook.

    python -m tools.stripe_bootstrap
    python -m tools.stripe_bootstrap --webhook https://your-api.example/webhooks/stripe

Uses Stripe's published test identity values. Safe to run again: creators that already have an
account are skipped. Refuses live keys, because Settings does.
"""

import argparse
import asyncio
import time
from typing import Any

import stripe
from sqlalchemy import select

from packages.application.webhooks import HANDLED
from packages.settings import Settings
from packages.storage.database import build_engine, build_sessions
from packages.storage.models import Creator


def test_account(creator: Creator, web_url: str) -> dict[str, Any]:
    """A United States test account that Stripe verifies right away."""
    return {
        "type": "custom",
        "country": "US",
        "email": f"{creator.handle}@example.com",
        "business_type": "individual",
        "capabilities": {"transfers": {"requested": True}},
        "business_profile": {"mcc": "5815", "url": "https://accessible.stripe.com"},
        "individual": {
            "first_name": creator.name.split()[0],
            "last_name": creator.name.split()[-1],
            "email": f"{creator.handle}@example.com",
            "phone": "0000000000",
            "id_number": "000000000",
            "ssn_last_4": "0000",
            "dob": {"day": 1, "month": 1, "year": 1901},
            "address": {
                "line1": "address_full_match",
                "city": "San Francisco",
                "state": "CA",
                "postal_code": "94111",
                "country": "US",
            },
        },
        "external_account": "btok_us_verified",
        "tos_acceptance": {"date": int(time.time()), "ip": "127.0.0.1"},
        "metadata": {"countersign_creator": creator.id, "web": web_url},
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a Stripe sandbox")
    parser.add_argument("--webhook", help="public https address of /webhooks/stripe")
    args = parser.parse_args()
    settings = Settings()
    if settings.payments_are_simulated:
        raise SystemExit("STRIPE_API_BASE points at the simulator. Unset it to use Stripe.")
    client = stripe.StripeClient(settings.stripe_secret_key)
    engine = build_engine(settings.database_url)
    try:
        async with build_sessions(engine).begin() as db:
            for creator in await db.scalars(select(Creator).order_by(Creator.id)):
                if (creator.stripe_account_id or "").startswith("acct_1"):
                    print(f"{creator.name}: already has {creator.stripe_account_id}")
                    continue
                params: Any = test_account(creator, settings.web_url)
                account = await client.v1.accounts.create_async(params)
                creator.stripe_account_id = account.id
                print(f"{creator.name}: created {account.id}")
    finally:
        await engine.dispose()
    if args.webhook:
        webhook: Any = {"url": args.webhook, "enabled_events": sorted(HANDLED)}
        endpoint = await client.v1.webhook_endpoints.create_async(webhook)
        print("Put this in the API host's secrets. Stripe shows it once:")
        print(f"STRIPE_WEBHOOK_SECRET={endpoint.secret}")


if __name__ == "__main__":
    asyncio.run(main())
