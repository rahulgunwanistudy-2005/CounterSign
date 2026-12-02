import copy
from datetime import UTC, datetime
from typing import Any

import pytest

from packages.domain.checkout import Cart, CartLine
from packages.ledger.chain import GENESIS, append, build_payload
from packages.ledger.checkpoint import make_checkpoint
from packages.ledger.keys import KeyRing, PublicKey, Purpose, SigningKey
from packages.ledger.merkle import inclusion_proof
from packages.ledger.receipt import ReceiptEntry, make_receipt, verify_receipt

pytestmark = pytest.mark.unit
KEY = SigningKey(b"\x01" * 32)
KEYS = KeyRing.from_jwks(KeyRing([KEY.public]).to_jwks())
NOW = datetime(2026, 12, 2, tzinfo=UTC)


def make() -> dict[str, Any]:
    entries, previous = [], GENESIS
    for seq in (1, 2, 3):
        payload = build_payload(
            chain="cr", seq=seq, kind="order.placed", at=NOW, order_id="o", data={"n": seq}
        )
        entries.append(append(KEY, previous, seq, payload))
        previous = entries[-1].link.entry_hash
    hashes = [entry.link.entry_hash for entry in entries]
    return make_receipt(
        KEY,
        chain="cr",
        order={"id": "o"},
        cart=Cart("cs", "cr", "usd", (CartLine("p", "P", 100, 1),)).to_payload(),
        consent=None,
        entries=[ReceiptEntry(e, inclusion_proof(hashes, i)) for i, e in enumerate(entries)],
        checkpoint=make_checkpoint(KEY, "cr", hashes, NOW),
    )


def failed(receipt: dict[str, Any], keys: KeyRing = KEYS) -> set[str]:
    return {check.name for check in verify_receipt(receipt, keys) if not check.passed}


def test_a_real_receipt_passes_every_check() -> None:
    receipt = make()
    assert failed(receipt) == set()
    assert len(verify_receipt(receipt, KEYS)) == 2 + 3 * 2 + 1


def test_changes_are_named() -> None:
    receipt = make()
    cart = copy.deepcopy(receipt)
    cart["cart"]["total"] = 1
    assert {"receipt signature", "cart hash"} <= failed(cart)
    payload = copy.deepcopy(receipt)
    payload["entries"][1]["payload_jcs"] = payload["entries"][1]["payload_jcs"].replace("2", "9")
    assert "entry 2" in failed(payload)
    root = copy.deepcopy(receipt)
    root["checkpoint"]["root"] = "0" * 64
    assert {"entry 1 in checkpoint", "checkpoint signature"} <= failed(root)
    order = copy.deepcopy(receipt)
    order["entries"].reverse()
    assert "entry 1" in failed(order)


def test_another_key_fails_everything_signed() -> None:
    other = KeyRing([SigningKey(b"\x02" * 32).public])
    assert {"receipt signature", "entry 1", "checkpoint signature"} <= failed(make(), other)


def test_receipt_without_checkpoint_skips_tree_checks() -> None:
    receipt = make_receipt(
        KEY, chain="cr", order={}, cart={}, consent=None, entries=[], checkpoint=None
    )
    assert failed(receipt) == set()


def test_only_ed25519_keys_load() -> None:
    with pytest.raises(ValueError):
        PublicKey.from_jwk({"kty": "EC", "crv": "P-256", "x": ""})
    assert not KEY.public.verify(Purpose.ENTRY, b"", "!!")
