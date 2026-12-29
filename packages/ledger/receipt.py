"""Verdict receipts: a signed bundle anyone can check without our server.

A receipt carries the order's ledger entries with their signatures, a Merkle proof for each into
a signed checkpoint of the creator's whole chain, and the facts the verdict rests on: the hash of
the listing as bought and the hash of the file as delivered. The checks below run the same way
in Python (tools/verify_receipt.py) and in the browser.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from packages.ledger.canonical import canonicalize
from packages.ledger.chain import Entry, Link, verify_entry
from packages.ledger.checkpoint import Checkpoint
from packages.ledger.keys import KeyRing, Purpose, SigningKey
from packages.ledger.merkle import ProofStep, verify_inclusion


@dataclass(frozen=True, slots=True)
class ReceiptEntry:
    entry: Entry
    proof: list[ProofStep]


def make_receipt(
    key: SigningKey,
    *,
    chain: str,
    subject: dict[str, Any],
    entries: Sequence[ReceiptEntry],
    checkpoint: Checkpoint,
) -> dict[str, Any]:
    """`subject` names the order and the two hashes the verdict depends on."""
    body: dict[str, Any] = {
        "v": 2,
        "chain": chain,
        "subject": subject,
        "entries": [
            {
                **asdict(item.entry.link),
                "payload_jcs": item.entry.payload_jcs,
                "proof": [asdict(step) for step in item.proof],
            }
            for item in entries
        ],
        "checkpoint": asdict(checkpoint),
        "key_id": key.key_id,
    }
    return {**body, "signature": key.sign(Purpose.RECEIPT, canonicalize(body))}


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    passed: bool
    detail: str


def verify_receipt(receipt: dict[str, Any], keys: KeyRing) -> list[Check]:
    body = {name: value for name, value in receipt.items() if name != "signature"}
    checks = [
        Check(
            "receipt signature",
            keys.verify(
                receipt["key_id"], Purpose.RECEIPT, canonicalize(body), receipt["signature"]
            ),
            f"signed by {receipt['key_id']}",
        )
    ]
    checkpoint = Checkpoint(**receipt["checkpoint"])
    previous_seq = 0
    payloads: list[dict[str, Any]] = []
    for raw in receipt["entries"]:
        link = Link(**{name: raw[name] for name in Link.__slots__})
        reason = verify_entry(Entry(link, raw["payload_jcs"]), keys)
        if reason is None and link.seq <= previous_seq:
            reason = "entries are out of order"
        previous_seq = link.seq
        payload = json.loads(raw["payload_jcs"])
        payloads.append(payload)
        checks.append(
            Check(f"entry {link.seq} {payload['kind']}", reason is None, reason or link.entry_hash)
        )
        included = link.seq <= checkpoint.size and verify_inclusion(
            link.entry_hash, [ProofStep(**step) for step in raw["proof"]], checkpoint.root
        )
        checks.append(
            Check(
                f"entry {link.seq} in checkpoint",
                included,
                "included" if included else "not in the signed tree",
            )
        )
    checks.append(
        Check(
            "checkpoint signature",
            checkpoint.chain == receipt["chain"] and checkpoint.is_signed_by(keys),
            f"covers {checkpoint.size} entries",
        )
    )
    checks.extend(_facts(receipt["subject"], payloads))
    return checks


def _facts(subject: dict[str, Any], payloads: list[dict[str, Any]]) -> list[Check]:
    """The hashes in the subject must be the ones the ledger recorded."""
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for payload in payloads:
        by_kind.setdefault(payload["kind"], []).append(payload["data"])
    found = []
    listing = subject.get("listing_hash")
    if listing:
        sold = any(d.get("listing_hash") == listing for d in by_kind.get("order.placed", []))
        found.append(
            Check(
                "listing as bought",
                sold,
                listing if sold else "not the listing recorded at the sale",
            )
        )
    file_hash = subject.get("file_sha256")
    if file_hash:
        kinds = ("file.delivered", "case.file_inspected", "case.fix_delivered")
        seen = any(
            d.get("sha256") == file_hash or d.get("file_sha256") == file_hash
            for kind in kinds
            for d in by_kind.get(kind, [])
        )
        found.append(
            Check(
                "file as delivered", seen, file_hash if seen else "not a file the ledger recorded"
            )
        )
    return found
