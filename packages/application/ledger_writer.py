"""Append to a creator's chain inside the caller's transaction."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application.app import App
from packages.domain.entries import EntryKind
from packages.ledger.chain import GENESIS, append, build_payload
from packages.storage.models import LedgerChain, LedgerEntry


async def record(
    session: AsyncSession,
    app: App,
    *,
    creator_id: str,
    kind: EntryKind,
    data: dict[str, Any],
    order_id: str | None = None,
    case_id: str | None = None,
) -> LedgerEntry:
    await session.execute(
        insert(LedgerChain)
        .values(creator_id=creator_id, head_seq=0, head_hash=GENESIS)
        .on_conflict_do_nothing()
    )
    head = await session.scalar(
        select(LedgerChain)
        .where(LedgerChain.creator_id == creator_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert head is not None
    now = app.now()
    seq = head.head_seq + 1
    if case_id is not None:
        data = {"case": case_id, **data}
    payload = build_payload(
        chain=creator_id, seq=seq, kind=kind.value, at=now, order_id=order_id, data=data
    )
    entry = append(app.settings.signing_key, head.head_hash, seq, payload)
    row = LedgerEntry(
        creator_id=creator_id,
        seq=seq,
        kind=kind.value,
        order_id=order_id,
        case_id=case_id,
        prev_hash=entry.link.prev_hash,
        payload_hash=entry.link.payload_hash,
        entry_hash=entry.link.entry_hash,
        key_id=entry.link.key_id,
        signature=entry.link.signature,
        payload_jcs=entry.payload_jcs,
        created_at=now,
    )
    session.add(row)
    head.head_seq = seq
    head.head_hash = entry.link.entry_hash
    await session.flush()
    return row
