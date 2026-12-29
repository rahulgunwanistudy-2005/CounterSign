"""The browser verifier must accept what this service signs.

UPDATE_TS_FIXTURE=1 writes a fresh receipt for packages/ts-sdk/test/fixture.json. Without it,
the committed fixture is checked here too, so Python and TypeScript agree on the same bytes.
"""

import json
import os
from dataclasses import asdict
from pathlib import Path

import pytest
from sqlalchemy import select

from packages.ledger.keys import KeyRing
from packages.ledger.receipt import verify_receipt
from packages.storage.models import LedgerCheckpoint, LedgerEntry
from tests.support.world import World

pytestmark = pytest.mark.integration
FIXTURE = Path(__file__).parents[2] / "packages/ts-sdk/test/fixture.json"


async def test_the_shared_fixture_verifies(world: World) -> None:
    if os.environ.get("UPDATE_TS_FIXTURE") == "1":
        order = await world.buy("pixelpatch", "coach-canva-templates")
        await world.report(order["buyer_token"], "Only 12 of 50.")
        await world.run_jobs()
        receipt = (await world.http.get(f"/v1/receipts/{order['order_id']}")).json()
        keys = (await world.http.get("/.well-known/countersign-keys.json")).json()
        async with world.app.sessions() as db:
            links = (await db.scalars(select(LedgerEntry).order_by(LedgerEntry.seq))).all()
            checkpoints = (await db.scalars(select(LedgerCheckpoint))).all()
        skeleton = {
            "chain": receipt["chain"],
            "links": [
                {
                    name: getattr(row, name)
                    for name in (
                        "seq",
                        "prev_hash",
                        "payload_hash",
                        "entry_hash",
                        "key_id",
                        "signature",
                    )
                }
                for row in links
                if row.creator_id == receipt["chain"]
            ],
            "checkpoints": [
                {
                    "chain": c.creator_id,
                    "size": c.size,
                    "root": c.root,
                    "at": c.at,
                    "key_id": c.key_id,
                    "signature": c.signature,
                }
                for c in checkpoints
            ],
        }
        FIXTURE.write_text(
            json.dumps({"keys": keys, "receipt": receipt, "skeleton": skeleton}, indent=1) + "\n"
        )
    saved = json.loads(FIXTURE.read_text())
    checks = verify_receipt(saved["receipt"], KeyRing.from_jwks(saved["keys"]))
    assert all(check.passed for check in checks), [asdict(c) for c in checks if not c.passed]
