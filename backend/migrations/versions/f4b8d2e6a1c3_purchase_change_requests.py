"""purchase requests: «درخواست تغییر اطلاعات» (change requests with their outcome)

Revision ID: f4b8d2e6a1c3
Revises: f3a7b9c1d4e6
Create Date: 2026-12-01 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "f4b8d2e6a1c3"
down_revision = "f3a7b9c1d4e6"
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


def upgrade():
    op.create_table(
        "purchase_change_requests",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("request_id", BIG, sa.ForeignKey("purchase_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="PENDING"),
        sa.Column("reason", sa.String(length=1000), nullable=False),
        sa.Column("requested_by_user_id", BIG, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requested_by_name", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_by_user_id", BIG, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_by_name", sa.String(length=200), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("decision_note", sa.String(length=1000), nullable=True),
    )
    op.create_index("ix_purchase_change_requests_request", "purchase_change_requests", ["request_id", "created_at"])


def downgrade():
    op.drop_index("ix_purchase_change_requests_request", table_name="purchase_change_requests")
    op.drop_table("purchase_change_requests")
