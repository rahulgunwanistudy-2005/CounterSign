"""Initial schema: tables, an append-only ledger and row level security."""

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
        sa.Column("city", sa.String(), server_default="", nullable=False),
        sa.Column("razorpay_account", sa.String(), nullable=True),
        sa.Column("offers_fixes", sa.Boolean(), server_default="true", nullable=False),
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
        sa.Column("case_id", sa.String(), nullable=True),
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
        op.f("ix_ledger_entry_case_id"),
        "ledger_entry",
        ["case_id"],
        unique=False,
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
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("cover", sa.String(), server_default="", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_product_creator_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product")),
        sa.UniqueConstraint("creator_id", "slug", name=op.f("uq_product_creator_id_slug")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_product_creator_id"), "product", ["creator_id"], unique=False, schema="countersign"
    )
    op.create_table(
        "product_version",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("product_id", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("listing", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("listing_hash", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("file_sha256", sa.String(), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("file", sa.LargeBinary(), nullable=False),
        sa.Column("fix_for_order", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"], ["countersign.product.id"], name=op.f("fk_product_version_product_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_version")),
        sa.UniqueConstraint(
            "product_id", "version", name=op.f("uq_product_version_product_id_version")
        ),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_product_version_product_id"),
        "product_version",
        ["product_id"],
        unique=False,
        schema="countersign",
    )
    op.create_table(
        "order",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("product_id", sa.String(), nullable=False),
        sa.Column("version_id", sa.String(), nullable=False),
        sa.Column("listing_hash", sa.String(), nullable=False),
        sa.Column("buyer_email", sa.String(), nullable=False),
        sa.Column("buyer_email_hash", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("fee", sa.Integer(), nullable=False),
        sa.Column("share", sa.Integer(), nullable=False),
        sa.Column("refunded", sa.Integer(), server_default="0", nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("razorpay_order", sa.String(), nullable=False),
        sa.Column("razorpay_payment", sa.String(), nullable=True),
        sa.Column("method", sa.String(), nullable=True),
        sa.Column("simulated", sa.Boolean(), nullable=False),
        sa.Column("trace_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_order_creator_id")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["countersign.product.id"], name=op.f("fk_order_product_id")
        ),
        sa.ForeignKeyConstraint(
            ["version_id"], ["countersign.product_version.id"], name=op.f("fk_order_version_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order")),
        sa.UniqueConstraint("razorpay_order", name=op.f("uq_order_razorpay_order")),
        sa.UniqueConstraint("razorpay_payment", name=op.f("uq_order_razorpay_payment")),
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
        op.f("ix_order_creator_id"), "order", ["creator_id"], unique=False, schema="countersign"
    )
    op.create_index(
        op.f("ix_order_product_id"), "order", ["product_id"], unique=False, schema="countersign"
    )
    op.create_table(
        "case",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("creator_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("remedy", sa.String(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("note_reading", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("claims", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("inspection", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("verdict", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("explanation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("outcome", sa.String(), nullable=True),
        sa.Column("refund", sa.Integer(), server_default="0", nullable=False),
        sa.Column("fix_due", sa.DateTime(timezone=True), nullable=True),
        sa.Column("creator_note", sa.Text(), nullable=True),
        sa.Column("trace_id", sa.String(), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["creator_id"], ["countersign.creator.id"], name=op.f("fk_case_creator_id")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_case_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_case_creator_id"), "case", ["creator_id"], unique=False, schema="countersign"
    )
    op.create_index(
        op.f("ix_case_order_id"), "case", ["order_id"], unique=False, schema="countersign"
    )
    op.create_index(
        "uq_case_open_order",
        "case",
        ["order_id"],
        unique=True,
        schema="countersign",
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_table(
        "delivery",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("version_id", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("current", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_delivery_order_id")
        ),
        sa.ForeignKeyConstraint(
            ["version_id"], ["countersign.product_version.id"], name=op.f("fk_delivery_version_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_delivery")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_delivery_order_id"), "delivery", ["order_id"], unique=False, schema="countersign"
    )
    op.create_table(
        "payout",
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("transfer_id", sa.String(), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reversed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("on_hold", sa.Boolean(), nullable=False),
        sa.Column("hold_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hold_reason", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_payout_order_id")
        ),
        sa.PrimaryKeyConstraint("order_id", name=op.f("pk_payout")),
        sa.UniqueConstraint("transfer_id", name=op.f("uq_payout_transfer_id")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_payout_hold_until"), "payout", ["hold_until"], unique=False, schema="countersign"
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
    op.create_table(
        "case_step",
        sa.Column("case_id", sa.String(), nullable=False),
        sa.Column("step", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("worker", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "detail", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("ledger_seq", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["case_id"], ["countersign.case.id"], name=op.f("fk_case_step_case_id")
        ),
        sa.PrimaryKeyConstraint("case_id", "step", name=op.f("pk_case_step")),
        schema="countersign",
    )
    op.create_table(
        "refund",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("case_id", sa.String(), nullable=True),
        sa.Column("razorpay_refund", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("from_creator", sa.Integer(), nullable=False),
        sa.Column("from_platform", sa.Integer(), nullable=False),
        sa.Column("reversal_id", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"], ["countersign.case.id"], name=op.f("fk_refund_case_id")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["countersign.order.id"], name=op.f("fk_refund_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refund")),
        sa.UniqueConstraint("razorpay_refund", name=op.f("uq_refund_razorpay_refund")),
        schema="countersign",
    )
    op.create_index(
        op.f("ix_refund_case_id"), "refund", ["case_id"], unique=False, schema="countersign"
    )
    op.create_index(
        op.f("ix_refund_order_id"), "refund", ["order_id"], unique=False, schema="countersign"
    )
    op.execute(APPEND_ONLY)
    for table in ("ledger_entry", "ledger_checkpoint"):
        # Row triggers do not fire for TRUNCATE, so it needs its own.
        op.execute(
            f"CREATE TRIGGER no_truncate BEFORE TRUNCATE ON {SCHEMA}.{table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION countersign.refuse_change()"
        )
        op.execute(
            f"CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON {SCHEMA}.{table} "
            "FOR EACH ROW EXECUTE FUNCTION countersign.refuse_change()"
        )
    op.execute(ENABLE_RLS)


def downgrade() -> None:
    op.drop_index(op.f("ix_refund_order_id"), table_name="refund", schema="countersign")
    op.drop_index(op.f("ix_refund_case_id"), table_name="refund", schema="countersign")
    op.drop_table("refund", schema="countersign")
    op.drop_table("case_step", schema="countersign")
    op.drop_index(op.f("ix_access_event_order_id"), table_name="access_event", schema="countersign")
    op.drop_index(
        op.f("ix_access_event_delivery_id"), table_name="access_event", schema="countersign"
    )
    op.drop_table("access_event", schema="countersign")
    op.drop_index(op.f("ix_payout_hold_until"), table_name="payout", schema="countersign")
    op.drop_table("payout", schema="countersign")
    op.drop_index(op.f("ix_delivery_order_id"), table_name="delivery", schema="countersign")
    op.drop_table("delivery", schema="countersign")
    op.drop_index(
        "uq_case_open_order",
        table_name="case",
        schema="countersign",
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.drop_index(op.f("ix_case_order_id"), table_name="case", schema="countersign")
    op.drop_index(op.f("ix_case_creator_id"), table_name="case", schema="countersign")
    op.drop_table("case", schema="countersign")
    op.drop_index(op.f("ix_order_product_id"), table_name="order", schema="countersign")
    op.drop_index(op.f("ix_order_creator_id"), table_name="order", schema="countersign")
    op.drop_index(op.f("ix_order_buyer_email_hash"), table_name="order", schema="countersign")
    op.drop_table("order", schema="countersign")
    op.drop_index(
        op.f("ix_product_version_product_id"), table_name="product_version", schema="countersign"
    )
    op.drop_table("product_version", schema="countersign")
    op.drop_index(op.f("ix_product_creator_id"), table_name="product", schema="countersign")
    op.drop_table("product", schema="countersign")
    op.drop_index(op.f("ix_ledger_entry_order_id"), table_name="ledger_entry", schema="countersign")
    op.drop_index(op.f("ix_ledger_entry_case_id"), table_name="ledger_entry", schema="countersign")
    op.drop_table("ledger_entry", schema="countersign")
    op.drop_table("ledger_checkpoint", schema="countersign")
    op.drop_table("ledger_chain", schema="countersign")
    op.drop_table("webhook_event", schema="countersign")
    op.drop_index(op.f("ix_trace_span_trace_id"), table_name="trace_span", schema="countersign")
    op.drop_table("trace_span", schema="countersign")
    op.drop_index(
        "ix_outbox_ready",
        table_name="outbox",
        schema="countersign",
        postgresql_where=sa.text("done_at IS NULL AND failed_at IS NULL"),
    )
    op.drop_table("outbox", schema="countersign")
    op.drop_table("idempotency_record", schema="countersign")
    op.drop_table("daily_counter", schema="countersign")
    op.drop_table("creator", schema="countersign")
    op.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
