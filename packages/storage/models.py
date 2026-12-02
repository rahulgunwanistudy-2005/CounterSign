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
    stripe_account_id: Mapped[str | None]
    refund_policy_text: Mapped[str]
    refund_policy: Mapped[Json]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Product(Base):
    __tablename__ = "product"
    id: Mapped[str] = mapped_column(primary_key=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), index=True)
    title: Mapped[str]
    description: Mapped[str] = mapped_column(Text)
    unit_amount: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3))
    asset: Mapped[bytes] = mapped_column(deferred=True)
    filename: Mapped[str]
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class CheckoutSession(Base):
    __tablename__ = "checkout_session"
    id: Mapped[str] = mapped_column(primary_key=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"))
    channel: Mapped[str]
    agent_name: Mapped[str | None]
    status: Mapped[str]
    currency: Mapped[str] = mapped_column(String(3))
    lines: Mapped[list[Json]]
    buyer: Mapped[Json | None]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    expires_at: Mapped[datetime]


class Order(Base):
    __tablename__ = "order"
    id: Mapped[str] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("checkout_session.id"), index=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creator.id"), index=True)
    channel: Mapped[str]
    agent_name: Mapped[str | None]
    buyer_email: Mapped[str]
    buyer_email_hash: Mapped[str] = mapped_column(index=True)
    amount: Mapped[int]
    refunded: Mapped[int] = mapped_column(server_default="0")
    currency: Mapped[str] = mapped_column(String(3))
    cart: Mapped[Json]
    cart_hash: Mapped[str]
    status: Mapped[str]
    payment_token: Mapped[str]
    payment_intent_id: Mapped[str | None] = mapped_column(index=True)
    charge_id: Mapped[str | None] = mapped_column(index=True)
    risk_level: Mapped[str] = mapped_column(server_default="unknown")
    early_fraud_warning: Mapped[bool] = mapped_column(server_default="false")
    decline_code: Mapped[str | None]
    ap2: Mapped[Json | None]
    trace_id: Mapped[str | None]
    created_at: Mapped[datetime]
    paid_at: Mapped[datetime | None]
    __table_args__ = (
        # One session can be paid at most once, however many attempts were declined.
        Index(
            "uq_order_paid_session",
            "session_id",
            unique=True,
            postgresql_where=text("status <> 'declined'"),
        ),
    )


class Consent(Base):
    __tablename__ = "consent"
    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    level: Mapped[int]
    method: Mapped[str]
    proof: Mapped[Json]
    verified_at: Mapped[datetime]
    __table_args__ = (UniqueConstraint("order_id", "method"),)


class ConsentChallenge(Base):
    __tablename__ = "consent_challenge"
    nonce: Mapped[bytes] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"))
    purpose: Mapped[str]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class Passkey(Base):
    __tablename__ = "passkey"
    credential_id: Mapped[str] = mapped_column(primary_key=True)
    buyer_email_hash: Mapped[str] = mapped_column(index=True)
    public_key: Mapped[bytes]
    sign_count: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime]


class Delivery(Base):
    __tablename__ = "delivery"
    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"))
    product_id: Mapped[str] = mapped_column(ForeignKey("product.id"))
    filename: Mapped[str]
    fingerprint: Mapped[str]
    sha256: Mapped[str]
    content: Mapped[bytes] = mapped_column(deferred=True)
    size: Mapped[int]
    delivered_at: Mapped[datetime]
    __table_args__ = (UniqueConstraint("order_id", "product_id"),)


class AccessEvent(Base):
    __tablename__ = "access_event"
    id: Mapped[str] = mapped_column(primary_key=True)
    delivery_id: Mapped[str] = mapped_column(ForeignKey("delivery.id"), index=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    network: Mapped[str]
    client: Mapped[str]
    at: Mapped[datetime]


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


class Dispute(Base):
    __tablename__ = "dispute"
    id: Mapped[str] = mapped_column(primary_key=True)
    stripe_id: Mapped[str] = mapped_column(unique=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    reason: Mapped[str]
    amount: Mapped[int]
    status: Mapped[str]
    stage: Mapped[str]
    evidence_seq: Mapped[int | None]
    due_by: Mapped[datetime | None]
    plan: Mapped[Json | None]
    draft: Mapped[str | None] = mapped_column(Text)
    verifier_report: Mapped[Json | None]
    llm_trace: Mapped[list[Json]] = mapped_column(server_default="[]")
    missing: Mapped[list[str]] = mapped_column(server_default="[]")
    files: Mapped[Json] = mapped_column(server_default="{}")
    packet: Mapped[bytes | None] = mapped_column(deferred=True)
    opened_at: Mapped[datetime]
    submitted_at: Mapped[datetime | None]


class PayoutHold(Base):
    __tablename__ = "payout_hold"
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), primary_key=True)
    tier: Mapped[int]
    reasons: Mapped[list[str]]
    policy_release_at: Mapped[datetime | None]
    due_at: Mapped[datetime | None] = mapped_column(index=True)
    decided_at: Mapped[datetime]


class Transfer(Base):
    __tablename__ = "transfer"
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), primary_key=True)
    stripe_id: Mapped[str]
    amount: Mapped[int]
    reversed: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime]


class Refund(Base):
    __tablename__ = "refund"
    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    stripe_id: Mapped[str] = mapped_column(unique=True)
    amount: Mapped[int]
    reason: Mapped[str]
    created_at: Mapped[datetime]


class AgentRequest(Base):
    __tablename__ = "agent_request"
    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.id"), index=True)
    agent_name: Mapped[str | None]
    raw_text: Mapped[str] = mapped_column(Text)
    extracted: Mapped[Json | None]
    extractor: Mapped[str]
    outcome: Mapped[str]
    reasons: Mapped[list[str]]
    amount: Mapped[int]
    created_at: Mapped[datetime]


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
