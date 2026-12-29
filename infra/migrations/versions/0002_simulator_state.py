"""Keep the Razorpay simulator's state, so a restart does not forget simulated payments."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulator_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        schema="countersign",
    )
    op.execute("ALTER TABLE countersign.simulator_state ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("simulator_state", schema="countersign")
