"""purchase VAT (official purchases + configurable rate) and staged delivery history

Revision ID: c9d3e5f7a1b2
Revises: 4711ae75b57c, 78431cf2955c
Create Date: 2026-12-13 12:00:00

MySQL has no transactional DDL, so a run that stops halfway leaves the earlier changes in place while the revision
stays unapplied. Every step is therefore skipped when it already exists, and `flask db upgrade` can simply be re-run.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "c9d3e5f7a1b2"
# dev and production each generated their own (empty) merge of the same two branches; this revision joins them,
# so one set of files gives a single head on both servers
down_revision = ("4711ae75b57c", "78431cf2955c")
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


def _file_id_type():
    """A foreign key needs the SAME character set and collation as `purchase_files.id`. That table inherited the
    database default, which differs between servers, so read it instead of assuming one."""
    bind = op.get_bind()
    if bind.dialect.name not in ("mysql", "mariadb"):
        return sa.String(length=36)
    charset, collation = bind.execute(sa.text(
        "SELECT CHARACTER_SET_NAME, COLLATION_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'purchase_files' AND COLUMN_NAME = 'id'")).one()
    return mysql.VARCHAR(36, charset=charset, collation=collation)


def _fk(target: str, ondelete: str) -> list:
    """The foreign key to `target`, or nothing when the server can not form it: MySQL / MariaDB refuse a key that
    points at a MyISAM table (errno 150). Such a database enforces no foreign keys on those tables anyway."""
    bind = op.get_bind()
    if bind.dialect.name in ("mysql", "mariadb"):
        engine = bind.execute(sa.text(
            "SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"),
            {"t": target.split(".")[0]}).scalar()
        if (engine or "").lower() != "innodb":
            return []
    return [sa.ForeignKey(target, ondelete=ondelete)]


def upgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())

    if "vat_rate" not in {c["name"] for c in insp.get_columns("purchase_item_quotes")}:
        op.add_column("purchase_item_quotes", sa.Column("vat_rate", sa.Numeric(5, 2), nullable=True))

    if "purchase_settings" not in tables:
        op.create_table(
            "purchase_settings",
            sa.Column("key", sa.String(length=50), primary_key=True),
            sa.Column("value", sa.String(length=100), nullable=False),
            sa.Column("updated_by_name", sa.String(length=200), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
            mysql_engine="InnoDB", mysql_charset="utf8mb4",
        )

    if "purchase_item_deliveries" not in tables:
        op.create_table(
            "purchase_item_deliveries",
            sa.Column("id", BIG, primary_key=True, autoincrement=True),
            sa.Column("item_id", BIG, *_fk("purchase_items.id", "CASCADE"), nullable=False),
            sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
            sa.Column("delivery_date", sa.Date(), nullable=False),
            sa.Column("note", sa.String(length=500), nullable=True),
            sa.Column("file_id", _file_id_type(), *_fk("purchase_files.id", "SET NULL"), nullable=True),
            sa.Column("recorded_by_name", sa.String(length=200), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            # the index is part of CREATE TABLE, so it can never be missing while the table exists
            sa.Index("ix_purchase_item_deliveries_item", "item_id"),
            mysql_engine="InnoDB", mysql_charset="utf8mb4",
        )


def downgrade():
    op.drop_table("purchase_item_deliveries")
    op.drop_table("purchase_settings")
    op.drop_column("purchase_item_quotes", "vat_rate")
