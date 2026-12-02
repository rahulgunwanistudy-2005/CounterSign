"""Create the private Gate 0 outbox."""

import sqlalchemy as sa
from alembic import op

revision = "0001_outbox"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.schema.CreateSchema("countersign"))
    op.create_table(
        "outbox",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        schema="countersign",
    )
    op.execute("ALTER TABLE countersign.outbox ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("outbox", schema="countersign")
    op.execute(sa.schema.DropSchema("countersign"))
