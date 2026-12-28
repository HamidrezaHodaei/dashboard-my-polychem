"""delay tracking: finance stage clock, frozen delivery deadline, late-payment reasons

Only ADDS columns and one table. Existing items get their finance entry / exit moments from data already stored
(manager approval, or the event trail for receipt-first lines; finance hand-back time).

Revision ID: f4b8d2a6c1e9
Revises: e1a7c3f9b5d2
"""
import sqlalchemy as sa
from alembic import op

from app.core.base import BigIntUnsigned

revision = "f4b8d2a6c1e9"
down_revision = "e1a7c3f9b5d2"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("purchase_items") as b:
        b.add_column(sa.Column("finance_entered_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("finance_left_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("finance_prior_seconds", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("delivery_deadline_at", sa.DateTime(), nullable=True))
    op.create_table(
        "purchase_payment_delays",
        sa.Column("id", BigIntUnsigned, primary_key=True, autoincrement=True),
        sa.Column("request_id", BigIntUnsigned, sa.ForeignKey("purchase_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", BigIntUnsigned, nullable=False),
        sa.Column("transaction_id", BigIntUnsigned, nullable=True),
        sa.Column("deadline_date", sa.Date(), nullable=False),
        sa.Column("paid_date", sa.Date(), nullable=False),
        sa.Column("delay_days", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(800), nullable=False),
        sa.Column("user_id", BigIntUnsigned, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_name", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_purchase_payment_delays_request", "purchase_payment_delays", ["request_id", "item_id"])

    # backfill: finance-first lines entered finance when the manager approved them
    op.execute("UPDATE purchase_items SET finance_entered_at = approved_at WHERE receipt_first = 0 AND approved_at IS NOT NULL "
               "AND item_status IN ('IN_FINANCE', 'PAID', 'SHIPPING', 'DELIVERED')")
    # receipt-first lines entered when the receipt arrived (recorded in the trail)
    op.execute("UPDATE purchase_items SET finance_entered_at = (SELECT MAX(e.created_at) FROM purchase_events e "
               "WHERE e.item_id = purchase_items.id AND e.to_status = 'IN_FINANCE') "
               "WHERE receipt_first = 1 AND item_status IN ('IN_FINANCE', 'DELIVERED')")
    op.execute("UPDATE purchase_items SET finance_left_at = paid_at "
               "WHERE finance_entered_at IS NOT NULL AND item_status <> 'IN_FINANCE'")


def downgrade():
    op.drop_table("purchase_payment_delays")
    with op.batch_alter_table("purchase_items") as b:
        for col in ("delivery_deadline_at", "finance_prior_seconds", "finance_left_at", "finance_entered_at"):
            b.drop_column(col)
