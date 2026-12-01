"""delivery countdown reminders: item due date / responsible / delivered qty / follow-up, config, send log

Revision ID: e2f6a8b0c3d5
Revises: d1e5f7a9b2c4
Create Date: 2026-11-27 00:10:00
"""
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "e2f6a8b0c3d5"
down_revision = "d1e5f7a9b2c4"
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


def upgrade():
    with op.batch_alter_table("purchase_items") as batch:
        batch.add_column(sa.Column("delivery_due_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("responsible_user_id", BIG, nullable=True))
        batch.add_column(sa.Column("delivered_quantity", sa.Numeric(18, 3), nullable=True))
        batch.add_column(sa.Column("last_followup_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("last_followup_note", sa.String(length=500), nullable=True))
        batch.create_foreign_key("fk_purchase_items_responsible", "users", ["responsible_user_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_purchase_items_due", ["delivery_due_date"])

    cfg = op.create_table(
        "purchase_reminder_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("offsets", sa.JSON(), nullable=False),
        sa.Column("overdue_every_days", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("run_hour", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("extra_user_ids", sa.JSON(), nullable=False),
        sa.Column("notify_managers", sa.Boolean(), nullable=False, server_default="1"),
    )
    op.bulk_insert(cfg, [{"id": 1, "enabled": True, "offsets": [10, 5, 3, 2, 1, 0], "overdue_every_days": 1,
                          "run_hour": 8, "extra_user_ids": [], "notify_managers": True}])

    op.create_table(
        "purchase_reminder_log",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("item_id", BIG, sa.ForeignKey("purchase_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage_key", sa.String(length=32), nullable=False),
        sa.Column("user_id", BIG, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("notification_id", BIG, nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("item_id", "stage_key", "user_id", name="uq_purchase_reminder_once"),
    )


def downgrade():
    op.drop_table("purchase_reminder_log")
    op.drop_table("purchase_reminder_config")
    with op.batch_alter_table("purchase_items") as batch:
        batch.drop_index("ix_purchase_items_due")
        batch.drop_constraint("fk_purchase_items_responsible", type_="foreignkey")
        for c in ("last_followup_note", "last_followup_at", "delivered_quantity", "responsible_user_id", "delivery_due_date"):
            batch.drop_column(c)
