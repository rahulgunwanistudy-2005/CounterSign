"""Keep the TypeScript verifier honest: it is tested on a receipt this service really made.

Run with `--write-fixture` to refresh packages/ts-sdk/test/fixture.json.
"""

import json
from pathlib import Path

import pytest

from packages.application import consent, receipts, views
from packages.ledger.receipt import verify_receipt
from packages.storage.models import Order
from tests.integration.test_sale import open_file
from tests.support.authenticator import SoftAuthenticator
from tests.support.world import World

pytestmark = pytest.mark.integration
FIXTURE = Path("packages/ts-sdk/test/fixture.json")


async def test_the_fixture_is_a_valid_receipt(world: World, request: pytest.FixtureRequest) -> None:
    if request.config.getoption("--write-fixture"):
        order, key = await world.buy(), SoftAuthenticator("shop.test", "https://shop.test")
        begun = await consent.begin_passkey(world.app, order)
        await consent.register_passkey(
            world.app, order, begun["nonce"], key.create(begun["options"])
        )
        begun = await consent.begin_passkey(world.app, order)
        await consent.confirm_passkey(world.app, order, begun["nonce"], key.sign(begun["options"]))
        await open_file(world, order)
        await world.settle()
        async with world.app.sessions() as db:
            paid = await db.get_one(Order, order.id)
            fixture = {
                "keys": world.app.settings.key_ring.to_jwks(),
                "receipt": await receipts.build_receipt(db, world.app, paid),
                "skeleton": (await views.skeleton(db, order.creator_id)).model_dump(),
            }
        FIXTURE.write_text(json.dumps(fixture, indent=1) + "\n")
    saved = json.loads(FIXTURE.read_text())
    checks = verify_receipt(saved["receipt"], world.app.settings.key_ring)
    assert all(check.passed for check in checks), checks
