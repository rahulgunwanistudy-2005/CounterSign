"""Tables. Row locks and unique constraints carry the concurrency rules."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "countersign"
Json = dict[str, Any]


class Base(DeclarativeBase):
    metadata = MetaData(
        schema=SCHEMA,
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        },
    )
    type_annotation_map = {  # noqa: RUF012
        datetime: DateTime(timezone=True),
        Json: JSONB,
        list[Json]: JSONB,
        list[str]: JSONB,
        str: String,
        bytes: LargeBinary,
    }


class Creator(Base):
    __tablename__ = "creator"
    id: Mapped[str] = mapped_column(primary_key=True)
    handle: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    bio: Mapped[str]
    city: Mapped[str] = mapped_column(server_default="")
    # Razorpay Route linked account. None means the hold lives in our ledger only.
    razorpay_account: Mapped[str | None]
    # A creator may choose to give buyers the option of a corrected file instead of a refund.
    offers_fixes: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Product(Base):
    __tablename__ = "product"
    id: Mapped[str] = mapped_column(primary_key=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), index=True)
    slug: Mapped[str]
    current_version: Mapped[int]
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    cover: Mapped[str] = mapped_column(server_default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    __table_args__ = (UniqueConstraint("creator_id", "slug"),)


class ProductVersion(Base):
    """A listing and its file, frozen together. Editing either makes a new version."""

    __tablename__ = "product_version"
    id: Mapped[str] = mapped_column(primary_key=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("product.id"), index=True)
    version: Mapped[int]
    listing: Mapped[Json]
    listing_hash: Mapped[str]
    filename: Mapped[str]
    file_sha256: Mapped[str]
    file_size: Mapped[int] = mapped_column(BigInteger)
    file: Mapped[bytes] = mapped_column(deferred=True)
    # A corrected file uploaded to fix one order. It never replaces the public listing.
    fix_for_order: Mapped[str | None]
    created_at: Mapped[datetime]
    __table_args__ = (UniqueConstraint("product_id", "version"),)


class Order(Base):
    __tablename__ = "order"
    id: Mapped[str] = mapped_column(primary_key=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("product.id"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("product_version.id"))
    listing_hash: Mapped[str]
    buyer_email: Mapped[str]
    buyer_email_hash: Mapped[str] = mapped_column(index=True)
    amount: Mapped[int]
    fee: Mapped[int]
    share: Mapped[int]
    refunded: Mapped[int] = mapped_column(server_default="0")
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str]
    razorpay_order: Mapped[str] = mapped_column(unique=True)
    razorpay_payment: Mapped[str | None] = mapped_column(unique=True)
    method: Mapped[str | None]
    simulated: Mapped[bool]
    trace_id: Mapped[str | None]
    created_at: Mapped[datetime]
    paid_at: Mapped[datetime | None]


class Payout(Base):
    """The creator's share of one order and its hold, whether Route or our ledger holds it."""

    __tablename__ = "payout"
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), primary_key=True)
    mode: Mapped[str]  # "route" or "ledger"
    transfer_id: Mapped[str | None] = mapped_column(unique=True)
    amount: Mapped[int]
    reversed: Mapped[int] = mapped_column(server_default="0")
    on_hold: Mapped[bool]
    hold_until: Mapped[datetime | None] = mapped_column(index=True)
    released_at: Mapped[datetime | None]
    hold_reason: Mapped[str]
    updated_at: Mapped[datetime]


class Delivery(Base):
    __tablename__ = "delivery"
    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("product_version.id"))
    filename: Mapped[str]
    sha256: Mapped[str]
    size: Mapped[int] = mapped_column(BigInteger)
    # True for the delivery the buyer's report is about. A fix makes a newer delivery current.
    current: Mapped[bool] = mapped_column(server_default="true")
    delivered_at: Mapped[datetime]


class AccessEvent(Base):
    __tablename__ = "access_event"
    id: Mapped[str] = mapped_column(primary_key=True)
    delivery_id: Mapped[str] = mapped_column(ForeignKey("delivery.id"), index=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    network: Mapped[str]
    client: Mapped[str]
    at: Mapped[datetime]


class Case(Base):
    __tablename__ = "case"
    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), index=True)
    status: Mapped[str]
    remedy: Mapped[str]
    note: Mapped[str] = mapped_column(Text)
    note_reading: Mapped[Json | None]
    claims: Mapped[Json | None]
    inspection: Mapped[Json | None]
    verdict: Mapped[Json | None]
    explanation: Mapped[Json | None]
    outcome: Mapped[str | None]
    refund: Mapped[int] = mapped_column(server_default="0")
    fix_due: Mapped[datetime | None]
    creator_note: Mapped[str | None] = mapped_column(Text)
    trace_id: Mapped[str | None]
    opened_at: Mapped[datetime]
    decided_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]
    __table_args__ = (
        # One open report per order at a time.
        Index(
            "uq_case_open_order",
            "order_id",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
    )


class CaseStep(Base):
    """One agent's turn on a case: what it read, what it did, how long it took."""

    __tablename__ = "case_step"
    case_id: Mapped[str] = mapped_column(ForeignKey("case.id"), primary_key=True)
    step: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str]
    attempts: Mapped[int] = mapped_column(server_default="0")
    worker: Mapped[str | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    duration_ms: Mapped[int | None]
    summary: Mapped[str] = mapped_column(Text, server_default="")
    detail: Mapped[Json] = mapped_column(server_default="{}")
    error: Mapped[str | None] = mapped_column(Text)
    ledger_seq: Mapped[int | None]


class Refund(Base):
    __tablename__ = "refund"
    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("case.id"), index=True)
    razorpay_refund: Mapped[str] = mapped_column(unique=True)
    amount: Mapped[int]
    from_creator: Mapped[int]
    from_platform: Mapped[int]
    reversal_id: Mapped[str | None]
    status: Mapped[str]
    created_at: Mapped[datetime]


class LedgerChain(Base):
    """Chain head. Locking this row serializes appends for one creator."""

    __tablename__ = "ledger_chain"
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), primary_key=True)
    head_seq: Mapped[int]
    head_hash: Mapped[str]


class LedgerEntry(Base):
    __tablename__ = "ledger_entry"
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    order_id: Mapped[str | None] = mapped_column(index=True)
    case_id: Mapped[str | None] = mapped_column(index=True)
    prev_hash: Mapped[str]
    payload_hash: Mapped[str]
    entry_hash: Mapped[str]
    key_id: Mapped[str]
    signature: Mapped[str]
    payload_jcs: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class LedgerCheckpoint(Base):
    __tablename__ = "ledger_checkpoint"
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), primary_key=True)
    size: Mapped[int] = mapped_column(primary_key=True)
    root: Mapped[str]
    at: Mapped[str]
    key_id: Mapped[str]
    signature: Mapped[str]


class SimulatorState(Base):
    """The Razorpay simulator's orders, payments and transfers, when no Razorpay keys are set."""

    __tablename__ = "simulator_state"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[dict[str, Any]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class WebhookEvent(Base):
    __tablename__ = "webhook_event"
    id: Mapped[str] = mapped_column(primary_key=True)
    type: Mapped[str]
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_record"
    scope: Mapped[str] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    request_hash: Mapped[str]
    status_code: Mapped[int | None]
    response: Mapped[Json | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DailyCounter(Base):
    __tablename__ = "daily_counter"
    day: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(primary_key=True)
    count: Mapped[int] = mapped_column(Integer)


class TraceSpan(Base):
    __tablename__ = "trace_span"
    span_id: Mapped[str] = mapped_column(primary_key=True)
    trace_id: Mapped[str] = mapped_column(index=True)
    parent_id: Mapped[str | None]
    name: Mapped[str]
    started_at: Mapped[datetime]
    duration_ms: Mapped[float]
    status: Mapped[str]
    attributes: Mapped[Json]


class OutboxJob(Base):
    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str]
    payload: Mapped[Json]
    dedupe_key: Mapped[str | None] = mapped_column(unique=True)
    traceparent: Mapped[str | None]
    run_at: Mapped[datetime]
    attempts: Mapped[int] = mapped_column(server_default="0")
    locked_by: Mapped[str | None]
    locked_until: Mapped[datetime | None]
    done_at: Mapped[datetime | None]
    failed_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        Index(
            "ix_outbox_ready",
            "run_at",
            postgresql_where=text("done_at IS NULL AND failed_at IS NULL"),
        ),
    )
