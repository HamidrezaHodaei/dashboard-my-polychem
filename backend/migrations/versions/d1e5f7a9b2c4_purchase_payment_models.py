"""purchase payment models: quote payment plan (stages) + append-only item transactions

Revision ID: d1e5f7a9b2c4
Revises: c8d2e4f6a1b3
Create Date: 2026-11-27 00:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "d1e5f7a9b2c4"
down_revision = "c8d2e4f6a1b3"
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


def upgrade():
    with op.batch_alter_table("purchase_item_quotes") as batch:
        batch.add_column(sa.Column("payment_model", sa.String(length=12), nullable=True))

    op.create_table(
        "purchase_quote_stages",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("quote_id", BIG, sa.ForeignKey("purchase_item_quotes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("timing", sa.String(length=16), nullable=False, server_default="BEFORE_DELIVERY"),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_purchase_quote_stages_quote", "purchase_quote_stages", ["quote_id"])

    op.create_table(
        "purchase_item_transactions",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("item_id", BIG, sa.ForeignKey("purchase_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage_id", BIG, sa.ForeignKey("purchase_quote_stages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("paid_date", sa.Date(), nullable=True),
        sa.Column("payment_ref", sa.String(length=100), nullable=True),
        sa.Column("receipt_file_id", sa.String(length=36), sa.ForeignKey("purchase_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cheque_no", sa.String(length=50), nullable=True),
        sa.Column("cheque_issue_date", sa.Date(), nullable=True),
        sa.Column("cheque_due_date", sa.Date(), nullable=True),
        sa.Column("cheque_bank", sa.String(length=150), nullable=True),
        sa.Column("cheque_payee", sa.String(length=200), nullable=True),
        sa.Column("cheque_file_id", sa.String(length=36), sa.ForeignKey("purchase_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cheque_status", sa.String(length=10), nullable=True),
        sa.Column("cheque_status_at", sa.DateTime(), nullable=True),
        sa.Column("note", sa.String(length=1000), nullable=True),
        sa.Column("recorded_by_name", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_purchase_item_tx_item", "purchase_item_transactions", ["item_id"])


def downgrade():
    op.drop_index("ix_purchase_item_tx_item", table_name="purchase_item_transactions")
    op.drop_table("purchase_item_transactions")
    op.drop_index("ix_purchase_quote_stages_quote", table_name="purchase_quote_stages")
    op.drop_table("purchase_quote_stages")
    with op.batch_alter_table("purchase_item_quotes") as batch:
        batch.drop_column("payment_model")
