"""official inquiry report: version snapshots

Revision ID: f3a7b9c1d4e6
Revises: e2f6a8b0c3d5
Create Date: 2026-11-27 00:20:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "f3a7b9c1d4e6"
down_revision = "e2f6a8b0c3d5"
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


def upgrade():
    op.create_table(
        "purchase_inquiry_report_versions",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("request_id", BIG, sa.ForeignKey("purchase_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("data_hash", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("created_by_name", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("request_id", "version", name="uq_purchase_inquiry_report_version"),
    )


def downgrade():
    op.drop_table("purchase_inquiry_report_versions")
