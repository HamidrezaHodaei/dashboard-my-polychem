"""local purchases: receipt before finance; staged purchase of one request line

Only ADDS columns with safe defaults: existing rows keep the previous order (finance first) and are not split.
The new item status AWAITING_RECEIPT needs no schema change (non-native enum, VARCHAR(20)).

Revision ID: e1a7c3f9b5d2
Revises: c9d3e5f7a1b2
"""
import sqlalchemy as sa
from alembic import op

from app.core.base import BigIntUnsigned

revision = "e1a7c3f9b5d2"
down_revision = "c9d3e5f7a1b2"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("purchase_items") as b:
        b.add_column(sa.Column("receipt_first", sa.Boolean(), nullable=False, server_default="0"))
        b.add_column(sa.Column("split_group_id", BigIntUnsigned, nullable=True))
        b.add_column(sa.Column("stage_no", sa.Integer(), nullable=True))
        b.add_column(sa.Column("stage_open", sa.Boolean(), nullable=False, server_default="0"))
        b.add_column(sa.Column("stage_returned", sa.Boolean(), nullable=False, server_default="0"))


def downgrade():
    # lines waiting for their receipt go back to the previous order
    op.execute("UPDATE purchase_items SET item_status = 'IN_FINANCE' WHERE item_status = 'AWAITING_RECEIPT'")
    with op.batch_alter_table("purchase_items") as b:
        for col in ("stage_returned", "stage_open", "stage_no", "split_group_id", "receipt_first"):
            b.drop_column(col)
