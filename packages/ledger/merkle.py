"""Merkle tree with inclusion proofs, using the RFC 6962 hashing rules."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from packages.ledger.canonical import sha256

_LEAF = b"\x00"
_NODE = b"\x01"


@dataclass(frozen=True, slots=True)
class ProofStep:
    side: Literal["left", "right"]
    hash: str


def leaf_hash(entry_hash: str) -> bytes:
    return sha256(_LEAF + bytes.fromhex(entry_hash))


def _node(left: bytes, right: bytes) -> bytes:
    return sha256(_NODE + left + right)


def _split(size: int) -> int:
    """Largest power of two strictly below size."""
    return 1 << (size - 1).bit_length() - 1


def _root(leaves: Sequence[bytes]) -> bytes:
    if len(leaves) == 1:
        return leaves[0]
    middle = _split(len(leaves))
    return _node(_root(leaves[:middle]), _root(leaves[middle:]))


def merkle_root(entry_hashes: Sequence[str]) -> str:
    if not entry_hashes:
        raise ValueError("a checkpoint needs at least one entry")
    return _root([leaf_hash(item) for item in entry_hashes]).hex()


def inclusion_proof(entry_hashes: Sequence[str], index: int) -> list[ProofStep]:
    if not 0 <= index < len(entry_hashes):
        raise IndexError("entry is outside the checkpoint")
    leaves = [leaf_hash(item) for item in entry_hashes]
    steps: list[ProofStep] = []
    while len(leaves) > 1:
        middle = _split(len(leaves))
        if index < middle:
            steps.append(ProofStep("right", _root(leaves[middle:]).hex()))
            leaves = leaves[:middle]
        else:
            steps.append(ProofStep("left", _root(leaves[:middle]).hex()))
            leaves = leaves[middle:]
            index -= middle
    return steps[::-1]


def verify_inclusion(entry_hash: str, proof: Sequence[ProofStep], root: str) -> bool:
    current = leaf_hash(entry_hash)
    for step in proof:
        sibling = bytes.fromhex(step.hash)
        current = _node(sibling, current) if step.side == "left" else _node(current, sibling)
    return current.hex() == root
