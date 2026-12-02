"""Initial schema: tables, append-only ledger, row level security."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


SCHEMA = "countersign"

APPEND_ONLY = """
CREATE FUNCTION countersign.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'ledger rows are append-only';
END $$
"""

# Every table is private to the service role. No policies means no access for other roles.
ENABLE_RLS = """
DO $$ DECLARE t record; BEGIN
    FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'countersign' LOOP
        EXECUTE format('ALTER TABLE countersign.%I ENABLE ROW LEVEL SECURITY', t.tablename);
    END LOOP;
END $$
"""


def upgrade() -> None:
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    op.create_table(
        "creator",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("handle", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("bio", sa.String(), nullable=False),
        sa.Column("stripe_account_id", sa.String(), nullable=True),
        sa.Column("refund_policy_text", sa.String(), nullable=False),
        sa.Column("refund_policy", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_creator")),
        sa.UniqueConstraint("handle", name=op.f("uq_creator_handle")),
        schema="countersign",
    )
    op.create_table(
        "daily_counter",
        sa.Column("day", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("day", "name", name=op.f("pk_daily_counter")),
        schema="countersign",
    )
    op.create_table(
        "idempotency_record",
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("request_hash", sa.String(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("scope", "key", name=op.f("pk_idempotency_record")),
        schema="countersign",
    )
    op.create_table(
        "outbox",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("dedupe_key", sa.String(), nullable=True),
        sa.Column("traceparent", sa.String(), nullable=True),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_by", sa.String(), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_outbox_dedupe_key")),
        schema="countersign",
    )
    op.create_index(
        "ix_outbox_ready",
        "outbox",
        ["run_at"],
        unique=False,
        schema="countersign",
        postgresql_where=sa.text("done_at IS NULL AND failed_at IS NULL"),
    )
    op.create_table(
        "passkey",
        sa.Column("credential_id", sa.String(), nullable=False),
        sa.Column("buyer_email_hash", sa.String(), nullable=False),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("sign_count", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("credential_id", name=op.f("pk_passkey")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_passkey_buyer_email_hash"),
        "passkey",
        ["buyer_email_hash"],
        unique=False,
        schema="countersign",
    )
    op.create_table(
        "trace_span",
        sa.Column("span_id", sa.String(), nullable=False),
        sa.Column("trace_id", sa.String(), nullable=False),
        sa.Column("parent_id", sa.String(), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("span_id", name=op.f("pk_trace_span")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_trace_span_trace_id"),
        "trace_span",
        ["trace_id"],
        unique=False,
        schema="countersign",
    )
    op.create_table(
        "webhook_event",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_webhook_event")),
        schema="countersign",
    )
    op.create_table(
        "checkout_session",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("agent_name", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("buyer", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_checkout_session_creator_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_checkout_session")),
        schema="countersign",
    )
    op.create_table(
        "ledger_chain",
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("head_seq", sa.Integer(), nullable=False),
        sa.Column("head_hash", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_ledger_chain_creator_id")
        ),
        sa.PrimaryKeyConstraint("creator_id", name=op.f("pk_ledger_chain")),
        schema="countersign",
    )
    op.create_table(
        "ledger_checkpoint",
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("root", sa.String(), nullable=False),
        sa.Column("at", sa.String(), nullable=False),
        sa.Column("key_id", sa.String(), nullable=False),
        sa.Column("signature", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_ledger_checkpoint_creator_id")
        ),
        sa.PrimaryKeyConstraint("creator_id", "size", name=op.f("pk_ledger_checkpoint")),
        schema="countersign",
    )
    op.create_table(
        "ledger_entry",
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=True),
        sa.Column("prev_hash", sa.String(), nullable=False),
        sa.Column("payload_hash", sa.String(), nullable=False),
        sa.Column("entry_hash", sa.String(), nullable=False),
        sa.Column("key_id", sa.String(), nullable=False),
        sa.Column("signature", sa.String(), nullable=False),
        sa.Column("payload_jcs", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_ledger_entry_creator_id")
        ),
        sa.PrimaryKeyConstraint("creator_id", "seq", name=op.f("pk_ledger_entry")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_ledger_entry_order_id"),
        "ledger_entry",
        ["order_id"],
        unique=False,
        schema="countersign",
    )
    op.create_table(
        "product",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("unit_amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("asset", sa.LargeBinary(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_product_creator_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_product_creator_id"), "product", ["creator_id"], unique=False, schema="countersign"
    )
    op.create_table(
        "order",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("agent_name", sa.String(), nullable=True),
        sa.Column("buyer_email", sa.String(), nullable=False),
        sa.Column("buyer_email_hash", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("refunded", sa.Integer(), server_default="0", nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("cart", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("cart_hash", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("payment_token", sa.String(), nullable=False),
        sa.Column("payment_intent_id", sa.String(), nullable=True),
        sa.Column("charge_id", sa.String(), nullable=True),
        sa.Column("risk_level", sa.String(), server_default="unknown", nullable=False),
        sa.Column("early_fraud_warning", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("decline_code", sa.String(), nullable=True),
        sa.Column("ap2", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("trace_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_order_creator_id")
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["countersign.checkout_session.id"], name=op.f("fk_order_session_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_order_buyer_email_hash"),
        "order",
        ["buyer_email_hash"],
        unique=False,
        schema="countersign",
    )
    op.create_index(
        op.f("ix_order_charge_id"), "order", ["charge_id"], unique=False, schema="countersign"
    )
    op.create_index(
        op.f("ix_order_creator_id"), "order", ["creator_id"], unique=False, schema="countersign"
    )
    op.create_index(
        op.f("ix_order_payment_intent_id"),
        "order",
        ["payment_intent_id"],
        unique=False,
        schema="countersign",
    )
    op.create_index(
        op.f("ix_order_session_id"), "order", ["session_id"], unique=False, schema="countersign"
    )
    op.create_index(
        "uq_order_paid_session",
        "order",
        ["session_id"],
        unique=True,
        schema="countersign",
        postgresql_where=sa.text("status <> 'declined'"),
    )
    op.create_table(
        "agent_request",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("agent_name", sa.String(), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("extracted", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("extractor", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_agent_request_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_request")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_agent_request_order_id"),
        "agent_request",
        ["order_id"],
        unique=False,
        schema="countersign",
    )
    op.create_table(
        "consent",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("proof", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_consent_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consent")),
        sa.UniqueConstraint("order_id", "method", name=op.f("uq_consent_order_id_method")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_consent_order_id"), "consent", ["order_id"], unique=False, schema="countersign"
    )
    op.create_table(
        "consent_challenge",
        sa.Column("nonce", sa.LargeBinary(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("purpose", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_consent_challenge_order_id")
        ),
        sa.PrimaryKeyConstraint("nonce", name=op.f("pk_consent_challenge")),
        schema="countersign",
    )
    op.create_table(
        "delivery",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("product_id", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("fingerprint", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_delivery_order_id")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["countersign.product.id"], name=op.f("fk_delivery_product_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_delivery")),
        sa.UniqueConstraint("order_id", "product_id", name=op.f("uq_delivery_order_id_product_id")),
        schema="countersign",
    )
    op.create_table(
        "dispute",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("stripe_id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("evidence_seq", sa.Integer(), nullable=True),
        sa.Column("due_by", sa.DateTime(timezone=True), nullable=True),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("draft", sa.Text(), nullable=True),
        sa.Column("verifier_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "llm_trace",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "missing", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column(
            "files", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("packet", sa.LargeBinary(), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_dispute_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispute")),
        sa.UniqueConstraint("stripe_id", name=op.f("uq_dispute_stripe_id")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_dispute_order_id"), "dispute", ["order_id"], unique=False, schema="countersign"
    )
    op.create_table(
        "payout_hold",
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("tier", sa.Integer(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("policy_release_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_payout_hold_order_id")
        ),
        sa.PrimaryKeyConstraint("order_id", name=op.f("pk_payout_hold")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_payout_hold_due_at"), "payout_hold", ["due_at"], unique=False, schema="countersign"
    )
    op.create_table(
        "refund",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("stripe_id", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_refund_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refund")),
        sa.UniqueConstraint("stripe_id", name=op.f("uq_refund_stripe_id")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_refund_order_id"), "refund", ["order_id"], unique=False, schema="countersign"
    )
    op.create_table(
        "transfer",
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("stripe_id", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reversed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_transfer_order_id")
        ),
        sa.PrimaryKeyConstraint("order_id", name=op.f("pk_transfer")),
        schema="countersign",
    )
    op.create_table(
        "access_event",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("delivery_id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("network", sa.String(), nullable=False),
        sa.Column("client", sa.String(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["delivery_id"], ["countersign.delivery.id"], name=op.f("fk_access_event_delivery_id")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_access_event_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_event")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_access_event_delivery_id"),
        "access_event",
        ["delivery_id"],
        unique=False,
        schema="countersign",
    )
    op.create_index(
        op.f("ix_access_event_order_id"),
        "access_event",
        ["order_id"],
        unique=False,
        schema="countersign",
    )
    op.execute(APPEND_ONLY)
    for table in ("ledger_entry", "ledger_checkpoint"):
        # Row triggers do not fire for TRUNCATE, so it needs its own.
        op.execute(
            f"CREATE TRIGGER no_truncate BEFORE TRUNCATE ON {SCHEMA}.{table} "
            f"FOR EACH STATEMENT EXECUTE FUNCTION {SCHEMA}.refuse_change()"
        )
        op.execute(
            f"CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON {SCHEMA}.{table} "
            f"FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.refuse_change()"
        )
    op.execute(ENABLE_RLS)


def downgrade() -> None:
    op.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
