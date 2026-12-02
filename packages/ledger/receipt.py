"""Receipts: a signed, self-contained bundle a buyer can verify without our server."""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from packages.ledger.canonical import canonicalize, sha256_hex
from packages.ledger.chain import Entry, Link, verify_entry
from packages.ledger.checkpoint import Checkpoint
from packages.ledger.keys import KeyRing, Purpose, SigningKey
from packages.ledger.merkle import ProofStep, verify_inclusion


@dataclass(frozen=True, slots=True)
class ReceiptEntry:
    entry: Entry
    proof: list[ProofStep]


def hash_cart(cart: dict[str, Any]) -> str:
    return sha256_hex(canonicalize(cart))


def make_receipt(
    key: SigningKey,
    *,
    chain: str,
    order: dict[str, Any],
    cart: dict[str, Any],
    consent: dict[str, Any] | None,
    entries: Sequence[ReceiptEntry],
    checkpoint: Checkpoint | None,
) -> dict[str, Any]:
    """`consent` carries the passkey assertion so it can be checked client-side."""
    body: dict[str, Any] = {
        "v": 1,
        "chain": chain,
        "order": order,
        "cart": cart,
        "cart_hash": hash_cart(cart),
        "consent": consent,
        "entries": [
            {
                **asdict(item.entry.link),
                "payload_jcs": item.entry.payload_jcs,
                "proof": [asdict(step) for step in item.proof],
            }
            for item in entries
        ],
        "checkpoint": asdict(checkpoint) if checkpoint else None,
        "key_id": key.key_id,
    }
    return {**body, "signature": key.sign(Purpose.RECEIPT, canonicalize(body))}


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    passed: bool
    detail: str


def verify_receipt(receipt: dict[str, Any], keys: KeyRing) -> list[Check]:
    """Run every offline check. The browser verifier mirrors this function."""
    body = {name: value for name, value in receipt.items() if name != "signature"}
    checks = [
        Check(
            "receipt signature",
            keys.verify(
                receipt["key_id"], Purpose.RECEIPT, canonicalize(body), receipt["signature"]
            ),
            f"signed by {receipt['key_id']}",
        ),
        Check(
            "cart hash",
            hash_cart(receipt["cart"]) == receipt["cart_hash"],
            receipt["cart_hash"],
        ),
    ]
    checkpoint = Checkpoint(**receipt["checkpoint"]) if receipt["checkpoint"] else None
    previous_seq = 0
    for raw in receipt["entries"]:
        link = Link(**{name: raw[name] for name in Link.__slots__})
        reason = verify_entry(Entry(link, raw["payload_jcs"]), keys)
        if reason is None and link.seq <= previous_seq:
            reason = "entries are out of order"
        previous_seq = link.seq
        checks.append(Check(f"entry {link.seq}", reason is None, reason or link.entry_hash))
        if checkpoint and link.seq <= checkpoint.size:
            included = verify_inclusion(
                link.entry_hash, [ProofStep(**step) for step in raw["proof"]], checkpoint.root
            )
            checks.append(
                Check(
                    f"entry {link.seq} in checkpoint",
                    included,
                    "included" if included else "not in the published tree",
                )
            )
    if receipt["consent"]:
        checks.append(_check_consent(receipt))
    if checkpoint:
        checks.append(
            Check(
                "checkpoint signature",
                checkpoint.chain == receipt["chain"] and checkpoint.is_signed_by(keys),
                f"covers {checkpoint.size} entries",
            )
        )
    return checks


def _check_consent(receipt: dict[str, Any]) -> Check:
    """The proof shown in the receipt must be the one the ledger recorded."""
    proof_hash = sha256_hex(canonicalize(receipt["consent"]["proof"]))
    recorded = [json.loads(entry["payload_jcs"])["data"] for entry in receipt["entries"]]
    matches = any(
        data.get("proof_hash") == proof_hash and data.get("cart_hash") == receipt["cart_hash"]
        for data in recorded
    )
    return Check(
        "consent proof", matches, proof_hash if matches else "does not match the ledger entry"
    )
