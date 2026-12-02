"""Any change to a signed ledger must be caught."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from packages.ledger.canonical import NotCanonical, canonicalize
from packages.ledger.chain import (
    GENESIS,
    Entry,
    append,
    build_payload,
    verify_chain,
    verify_entry,
)
from packages.ledger.checkpoint import make_checkpoint, verify_against_checkpoint
from packages.ledger.keys import KeyRing, Purpose, SigningKey
from packages.ledger.merkle import inclusion_proof, merkle_root, verify_inclusion

pytestmark = pytest.mark.property

KEY = SigningKey(b"\x07" * 32)
KEYS = KeyRing([KEY.public])
NOW = datetime(2026, 12, 2, tzinfo=UTC)

scalars = st.none() | st.booleans() | st.integers(-(2**53) + 1, 2**53 - 1) | st.text(max_size=20)
objects = st.dictionaries(st.text(max_size=10), scalars | st.lists(scalars, max_size=3), max_size=4)
chains = st.lists(objects, min_size=1, max_size=12)


def build(payloads: list[dict[str, Any]]) -> list[Entry]:
    entries: list[Entry] = []
    previous = GENESIS
    for seq, data in enumerate(payloads, start=1):
        payload = build_payload(
            chain="creator", seq=seq, kind="test", at=NOW, order_id=None, data=data
        )
        entries.append(append(KEY, previous, seq, payload))
        previous = entries[-1].link.entry_hash
    return entries


@given(chains)
def test_untouched_chain_verifies(payloads: list[dict[str, Any]]) -> None:
    entries = build(payloads)
    assert verify_chain([entry.link for entry in entries], KEYS) is None
    assert all(verify_entry(entry, KEYS) is None for entry in entries)


@given(chains, st.data())
def test_any_payload_byte_change_is_caught(
    payloads: list[dict[str, Any]], data: st.DataObject
) -> None:
    entries = build(payloads)
    entry = data.draw(st.sampled_from(entries))
    raw = bytearray(entry.payload_jcs.encode())
    position = data.draw(st.integers(0, len(raw) - 1))
    raw[position] ^= data.draw(st.integers(1, 255))
    try:
        changed = raw.decode("utf-8")
    except UnicodeDecodeError:
        return
    assert verify_entry(replace(entry, payload_jcs=changed), KEYS) is not None


@given(chains, st.data())
def test_any_link_field_change_is_caught(
    payloads: list[dict[str, Any]], data: st.DataObject
) -> None:
    entries = build(payloads)
    index = data.draw(st.integers(0, len(entries) - 1))
    name = data.draw(st.sampled_from(["prev_hash", "payload_hash", "entry_hash", "signature"]))
    link = entries[index].link
    value: str = getattr(link, name)
    position = data.draw(st.integers(0, len(value) - 1))
    # The last base64url character carries spare bits, so change a fully significant one.
    position = min(position, 80) if name == "signature" else position
    replacement = data.draw(
        st.sampled_from([c for c in "0123456789abcdef" if c != value[position]])
    )
    tampered = replace(link, **{name: value[:position] + replacement + value[position + 1 :]})
    links = [entry.link for entry in entries]
    links[index] = tampered
    assert verify_chain(links, KEYS) is not None


@given(st.lists(objects, min_size=2, max_size=12), st.data())
def test_reordering_is_caught(payloads: list[dict[str, Any]], data: st.DataObject) -> None:
    links = [entry.link for entry in build(payloads)]
    first = data.draw(st.integers(0, len(links) - 2))
    second = data.draw(st.integers(first + 1, len(links) - 1))
    links[first], links[second] = links[second], links[first]
    assert verify_chain(links, KEYS) is not None


@given(st.lists(objects, min_size=2, max_size=12), st.data())
def test_removing_an_inner_entry_is_caught(
    payloads: list[dict[str, Any]], data: st.DataObject
) -> None:
    links = [entry.link for entry in build(payloads)]
    del links[data.draw(st.integers(0, len(links) - 2))]
    assert verify_chain(links, KEYS) is not None


@given(st.lists(objects, min_size=2, max_size=12), st.data())
def test_truncation_passes_the_chain_but_fails_the_checkpoint(
    payloads: list[dict[str, Any]], data: st.DataObject
) -> None:
    links = [entry.link for entry in build(payloads)]
    checkpoint = make_checkpoint(KEY, "creator", [link.entry_hash for link in links], NOW)
    shorter = links[: data.draw(st.integers(1, len(links) - 1))]
    assert verify_chain(shorter, KEYS) is None
    assert verify_against_checkpoint(links, checkpoint, KEYS) is None
    assert verify_against_checkpoint(shorter, checkpoint, KEYS) is not None


@settings(deadline=None)
@given(st.integers(1, 70), st.data())
def test_every_leaf_has_a_valid_inclusion_proof(size: int, data: st.DataObject) -> None:
    hashes = [f"{n:064x}" for n in range(size)]
    index = data.draw(st.integers(0, size - 1))
    root = merkle_root(hashes)
    proof = inclusion_proof(hashes, index)
    assert verify_inclusion(hashes[index], proof, root)
    assert not verify_inclusion(f"{size + 1:064x}", proof, root)


@given(objects)
def test_signatures_do_not_transfer_between_purposes(payload: dict[str, Any]) -> None:
    body = canonicalize(payload)
    signature = KEY.sign(Purpose.ENTRY, body)
    assert KEYS.verify(KEY.key_id, Purpose.ENTRY, body, signature)
    assert not KEYS.verify(KEY.key_id, Purpose.RECEIPT, body, signature)
    assert not KEYS.verify("ed25519-unknown", Purpose.ENTRY, body, signature)


@given(st.floats())
def test_floats_never_reach_the_ledger(value: float) -> None:
    with pytest.raises(NotCanonical):
        canonicalize({"amount": [value]})
