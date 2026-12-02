"""Signed checkpoints over a chain prefix. They make truncation detectable."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from packages.ledger.canonical import canonicalize
from packages.ledger.chain import Link
from packages.ledger.keys import KeyRing, Purpose, SigningKey
from packages.ledger.merkle import merkle_root


@dataclass(frozen=True, slots=True)
class Checkpoint:
    chain: str
    size: int
    root: str
    at: str
    key_id: str
    signature: str

    def body(self) -> bytes:
        return canonicalize(
            {"chain": self.chain, "size": self.size, "root": self.root, "at": self.at}
        )

    def is_signed_by(self, keys: KeyRing) -> bool:
        return keys.verify(self.key_id, Purpose.CHECKPOINT, self.body(), self.signature)


def make_checkpoint(
    key: SigningKey, chain: str, entry_hashes: Sequence[str], at: datetime
) -> Checkpoint:
    unsigned = Checkpoint(
        chain=chain,
        size=len(entry_hashes),
        root=merkle_root(entry_hashes),
        at=at.isoformat(timespec="microseconds"),
        key_id=key.key_id,
        signature="",
    )
    return Checkpoint(
        unsigned.chain,
        unsigned.size,
        unsigned.root,
        unsigned.at,
        unsigned.key_id,
        key.sign(Purpose.CHECKPOINT, unsigned.body()),
    )


def verify_against_checkpoint(
    links: Sequence[Link], checkpoint: Checkpoint, keys: KeyRing
) -> str | None:
    """Return why the chain disagrees with a checkpoint, or None."""
    if not checkpoint.is_signed_by(keys):
        return "checkpoint signature is not valid"
    if len(links) < checkpoint.size:
        return f"chain has {len(links)} entries but the checkpoint covers {checkpoint.size}"
    if merkle_root([link.entry_hash for link in links[: checkpoint.size]]) != checkpoint.root:
        return "chain contents differ from the checkpoint"
    return None
