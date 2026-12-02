"""Append-only hash chain.

entry_hash = SHA-256(prev_hash || SHA-256(jcs(payload)))

Hashing the payload first lets us publish the chain skeleton (hashes and signatures) so
anyone can check the whole chain without seeing other buyers' payloads.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from packages.ledger.canonical import JsonObject, canonicalize, sha256
from packages.ledger.keys import KeyRing, Purpose, SigningKey

GENESIS = "0" * 64


@dataclass(frozen=True, slots=True)
class Link:
    """The public skeleton of one entry."""

    seq: int
    prev_hash: str
    payload_hash: str
    entry_hash: str
    key_id: str
    signature: str

    def recompute(self) -> str:
        return hash_entry(self.prev_hash, self.payload_hash)


@dataclass(frozen=True, slots=True)
class Entry:
    link: Link
    payload_jcs: str


def hash_entry(prev_hash: str, payload_hash: str) -> str:
    return sha256(bytes.fromhex(prev_hash) + bytes.fromhex(payload_hash)).hex()


def build_payload(
    *,
    chain: str,
    seq: int,
    kind: str,
    at: datetime,
    order_id: str | None,
    data: JsonObject,
) -> dict[str, Any]:
    """The envelope binds an entry to its chain, position, kind and time."""
    return {
        "v": 1,
        "chain": chain,
        "seq": seq,
        "kind": kind,
        "at": at.isoformat(timespec="microseconds"),
        "order": order_id,
        "data": data,
    }


def append(key: SigningKey, prev_hash: str, seq: int, payload: JsonObject) -> Entry:
    encoded = canonicalize(payload)
    payload_hash = sha256(encoded).hex()
    entry_hash = hash_entry(prev_hash, payload_hash)
    return Entry(
        link=Link(
            seq=seq,
            prev_hash=prev_hash,
            payload_hash=payload_hash,
            entry_hash=entry_hash,
            key_id=key.key_id,
            signature=key.sign(Purpose.ENTRY, bytes.fromhex(entry_hash)),
        ),
        payload_jcs=encoded.decode("utf-8"),
    )


@dataclass(frozen=True, slots=True)
class ChainError:
    seq: int
    reason: str


def verify_link(link: Link, keys: KeyRing) -> str | None:
    """Return why the link is invalid, or None."""
    if link.recompute() != link.entry_hash:
        return "entry hash does not match its contents"
    if not keys.verify(link.key_id, Purpose.ENTRY, bytes.fromhex(link.entry_hash), link.signature):
        return "entry signature is not valid"
    return None


def verify_entry(entry: Entry, keys: KeyRing) -> str | None:
    if sha256(entry.payload_jcs.encode("utf-8")).hex() != entry.link.payload_hash:
        return "payload does not match its hash"
    return verify_link(entry.link, keys)


def verify_chain(links: Sequence[Link], keys: KeyRing) -> ChainError | None:
    """Check a full chain from genesis. Truncation needs a checkpoint to detect."""
    previous = GENESIS
    for position, link in enumerate(links, start=1):
        if link.seq != position:
            return ChainError(position, f"expected sequence {position}, found {link.seq}")
        if link.prev_hash != previous:
            return ChainError(position, "entry does not follow the one before it")
        if reason := verify_link(link, keys):
            return ChainError(position, reason)
        previous = link.entry_hash
    return None
