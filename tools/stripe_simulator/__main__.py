import argparse
import asyncio

import httpx
import uvicorn

from packages.settings import Settings
from tools.stripe_simulator.server import create_simulator

RETRY_SECONDS = (0, 1, 2, 4, 8, 16)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Stripe simulator")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=12111)
    parser.add_argument("--webhook", default="http://localhost:8000/webhooks/stripe")
    args = parser.parse_args()

    async with httpx.AsyncClient(timeout=10) as client:

        async def deliver(payload: bytes, signature: str) -> None:
            for delay in RETRY_SECONDS:
                await asyncio.sleep(delay)
                try:
                    response = await client.post(
                        args.webhook, content=payload, headers={"Stripe-Signature": signature}
                    )
                except httpx.HTTPError:
                    continue
                if response.is_success:
                    return

        app = create_simulator(Settings().stripe_webhook_secret, deliver, event_delay=1.5)
        await uvicorn.Server(
            uvicorn.Config(app, host=args.host, port=args.port, log_level="warning")
        ).serve()


if __name__ == "__main__":
    asyncio.run(main())
