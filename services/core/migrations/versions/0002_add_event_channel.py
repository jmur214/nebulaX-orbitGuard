"""Add events.channel (evidence vs. ground_truth).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02

Splits the event bus into two streams (see docs/VISION.md):
  - evidence:     what defenders can observe
  - ground_truth: what the adversary actually did (director/scoring only)

Existing rows default to "evidence". Rows from red.* modules written before
this migration were red's self-reports; they are moved to ground_truth so they
can no longer be read by defenders.
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.add_column(
            sa.Column("channel", sa.String(), nullable=False,
                      server_default="evidence")
        )
        batch.create_index("ix_events_channel", ["channel"])
    op.execute(
        "UPDATE events SET channel = 'ground_truth' WHERE origin_module LIKE 'red.%'"
    )


def downgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.drop_index("ix_events_channel")
        batch.drop_column("channel")
