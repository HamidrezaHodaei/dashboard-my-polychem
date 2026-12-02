"""customer portal (portal.polychemmb.com): accounts, price list, orders, tickets + portal.* permissions

Company data is NOT duplicated: `portal_accounts.customer_id` points at the existing customer bank
(`customers`). Permissions portal.{customer,account,price,order,ticket}.{create,read,update,delete}
are created and granted to the `admin` role (GLOBAL); everybody else gets them from the permission matrix.

Revision ID: a1c4e7b2d9f3
Revises: f3a7b9c1d4e6
Create Date: 2026-12-02 10:00:00
"""
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "a1c4e7b2d9f3"
down_revision = "f3a7b9c1d4e6"
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")
RESOURCES = ("customer", "account", "price", "order", "ticket")
ACTIONS = ("create", "read", "update", "delete")


def _ts():
    return [sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now())]


def _fk(col, target, ondelete, nullable=True):
    return sa.Column(col, BIG, sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def upgrade():
    op.create_table(
        "portal_accounts",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("customer_id", "customers.id", "RESTRICT", nullable=False),
        sa.Column("username", sa.String(60), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("first_name", sa.String(100)), sa.Column("last_name", sa.String(100)),
        sa.Column("email", sa.String(190)), sa.Column("phone", sa.String(30)),
        sa.Column("profile_image", sa.String(255)),
        sa.Column("access_level", sa.String(12), nullable=False, server_default="ORDERER"),
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_login_at", sa.DateTime()), sa.Column("last_login_ip", sa.String(64)),
        sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime()),
        _fk("created_by_user_id", "users.id", "SET NULL"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("deleted_at", sa.DateTime()),
        *_ts(),
        sa.UniqueConstraint("username", name="uq_portal_accounts_username"),
    )
    op.create_index("ix_portal_accounts_customer", "portal_accounts", ["customer_id"])

    op.create_table(
        "portal_refresh_tokens",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("account_id", "portal_accounts.id", "CASCADE", nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False), sa.Column("revoked_at", sa.DateTime()),
        *_ts(),
        sa.UniqueConstraint("token_hash", name="uq_portal_refresh_tokens_hash"),
    )
    op.create_index("ix_portal_refresh_tokens_account_id", "portal_refresh_tokens", ["account_id"])

    op.create_table(
        "portal_activity_logs",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("customer_id", "customers.id", "CASCADE"),
        _fk("account_id", "portal_accounts.id", "SET NULL"),
        sa.Column("username", sa.String(60)),
        sa.Column("action", sa.String(40), nullable=False), sa.Column("detail", sa.String(255)),
        sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("ip_address", sa.String(64)), sa.Column("user_agent", sa.String(255)),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_portal_activity_customer_time", "portal_activity_logs", ["customer_id", "created_at"])
    op.create_index("ix_portal_activity_account_time", "portal_activity_logs", ["account_id", "created_at"])

    # ── price list ──
    op.create_table(
        "portal_price_categories",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(120), nullable=False),
        _fk("parent_id", "portal_price_categories.id", "CASCADE"),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        *_ts(),
    )
    op.create_table(
        "portal_products",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(160), nullable=False), sa.Column("product_code", sa.String(60)),
        _fk("category_id", "portal_price_categories.id", "RESTRICT", nullable=False),
        _fk("subcategory_id", "portal_price_categories.id", "SET NULL"),
        sa.Column("free_shipping_threshold", sa.Integer(), nullable=False, server_default="30000"),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        *_ts(),
    )
    op.create_table(
        "portal_weight_brackets",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("product_id", "portal_products.id", "CASCADE", nullable=False),
        sa.Column("min_weight", sa.Integer(), nullable=False),
        sa.Column("price_per_kg", sa.Numeric(18, 2), nullable=False),
        *_ts(),
    )
    op.create_index("ix_portal_weight_brackets_product_id", "portal_weight_brackets", ["product_id"])
    op.create_table(
        "portal_customer_prices",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("customer_id", "customers.id", "CASCADE", nullable=False),
        _fk("bracket_id", "portal_weight_brackets.id", "CASCADE", nullable=False),
        sa.Column("price_per_kg", sa.Numeric(18, 2), nullable=False),
        *_ts(),
        sa.UniqueConstraint("customer_id", "bracket_id", name="uq_portal_customer_prices"),
    )
    op.create_index("ix_portal_customer_prices_customer", "portal_customer_prices", ["customer_id"])
    op.create_table(
        "portal_packaging_types",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("extra_cost", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("cost_type", sa.String(10), nullable=False, server_default="fixed"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        *_ts(),
    )
    op.create_table(
        "portal_payment_terms",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("adjustment", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("adjustment_type", sa.String(10), nullable=False, server_default="percent"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        *_ts(),
    )
    op.create_table(
        "portal_settings",
        sa.Column("key", sa.String(60), primary_key=True), sa.Column("value", sa.String(255)), *_ts(),
    )

    # ── orders ──
    op.create_table(
        "portal_orders",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("order_number", sa.String(30), nullable=False),
        _fk("customer_id", "customers.id", "RESTRICT", nullable=False),
        _fk("account_id", "portal_accounts.id", "SET NULL"),
        _fk("product_id", "portal_products.id", "SET NULL"),
        sa.Column("product_name", sa.String(160), nullable=False),
        sa.Column("packaging_name", sa.String(120)), sa.Column("payment_term_name", sa.String(120)),
        sa.Column("delivery_method", sa.String(12), nullable=False, server_default="factory"),
        sa.Column("weight_kg", sa.Integer(), nullable=False),
        sa.Column("price_per_kg", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("total_price", sa.Numeric(20, 2), nullable=False, server_default="0"),
        sa.Column("price_breakdown", sa.JSON()),
        sa.Column("status", sa.String(32), nullable=False, server_default="awaiting_proforma"),
        sa.Column("customer_note", sa.Text()), sa.Column("staff_note", sa.Text()),
        sa.Column("driver_name", sa.String(120)), sa.Column("driver_phone", sa.String(30)),
        sa.Column("vehicle_plate", sa.String(30)), sa.Column("vehicle_type", sa.String(60)),
        sa.Column("estimated_delivery_date", sa.Date()), sa.Column("driver_notes", sa.Text()),
        _fk("status_changed_by_user_id", "users.id", "SET NULL"),
        sa.Column("deleted_at", sa.DateTime()),
        *_ts(),
        sa.UniqueConstraint("order_number", name="uq_portal_orders_number"),
    )
    op.create_index("ix_portal_orders_customer_status", "portal_orders", ["customer_id", "status"])
    op.create_table(
        "portal_order_files",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("order_id", "portal_orders.id", "CASCADE", nullable=False),
        sa.Column("file_type", sa.String(24), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False), sa.Column("stored_name", sa.String(80), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        _fk("uploaded_by_account_id", "portal_accounts.id", "SET NULL"),
        _fk("uploaded_by_user_id", "users.id", "SET NULL"),
        *_ts(),
    )
    op.create_index("ix_portal_order_files_order_id", "portal_order_files", ["order_id"])

    # ── tickets ──
    op.create_table(
        "portal_tickets",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        sa.Column("ticket_number", sa.String(30), nullable=False),
        _fk("customer_id", "customers.id", "RESTRICT", nullable=False),
        _fk("account_id", "portal_accounts.id", "SET NULL"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(20), nullable=False, server_default="other"),
        sa.Column("priority", sa.String(10), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("closed_at", sa.DateTime()), sa.Column("deleted_at", sa.DateTime()),
        *_ts(),
        sa.UniqueConstraint("ticket_number", name="uq_portal_tickets_number"),
    )
    op.create_index("ix_portal_tickets_customer_status", "portal_tickets", ["customer_id", "status"])
    op.create_table(
        "portal_ticket_messages",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("ticket_id", "portal_tickets.id", "CASCADE", nullable=False),
        sa.Column("sender_type", sa.String(10), nullable=False),
        _fk("sender_account_id", "portal_accounts.id", "SET NULL"),
        _fk("sender_user_id", "users.id", "SET NULL"),
        sa.Column("sender_name", sa.String(200)), sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_portal_ticket_messages_ticket_id", "portal_ticket_messages", ["ticket_id"])
    op.create_table(
        "portal_ticket_files",
        sa.Column("id", BIG, primary_key=True, autoincrement=True),
        _fk("ticket_id", "portal_tickets.id", "CASCADE", nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False), sa.Column("stored_name", sa.String(80), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        *_ts(),
    )
    op.create_index("ix_portal_ticket_files_ticket_id", "portal_ticket_files", ["ticket_id"])

    _seed_permissions()


def _seed_permissions():
    bind = op.get_bind()
    now = datetime.utcnow()
    permissions = sa.table("permissions", sa.column("id", sa.BigInteger), sa.column("key", sa.String),
                           sa.column("module", sa.String), sa.column("resource", sa.String), sa.column("action", sa.String),
                           sa.column("is_delegable", sa.Boolean), sa.column("description", sa.String),
                           sa.column("created_at", sa.DateTime), sa.column("updated_at", sa.DateTime))
    roles = sa.table("roles", sa.column("id", sa.BigInteger), sa.column("name", sa.String))
    scopes = sa.table("role_permission_scopes", sa.column("id", sa.BigInteger), sa.column("role_id", sa.BigInteger),
                      sa.column("permission_id", sa.BigInteger), sa.column("scope_type", sa.String),
                      sa.column("scope_id", sa.BigInteger), sa.column("is_active", sa.Boolean),
                      sa.column("granted_by_user_id", sa.BigInteger), sa.column("created_at", sa.DateTime),
                      sa.column("updated_at", sa.DateTime))
    admin_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == "admin")).scalar()
    for resource in RESOURCES:
        for action in ACTIONS:
            key = f"portal.{resource}.{action}"
            perm_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.key == key)).scalar()
            if perm_id is None:
                bind.execute(permissions.insert().values(
                    key=key, module="portal", resource=resource, action=action, is_delegable=False,
                    description=f"{action.capitalize()} customer portal {resource} records.",
                    created_at=now, updated_at=now))
                perm_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.key == key)).scalar()
            if admin_id is None:
                continue
            grant = bind.execute(sa.select(scopes.c.id).where(
                scopes.c.role_id == admin_id, scopes.c.permission_id == perm_id, scopes.c.scope_type == "GLOBAL")).first()
            if grant is None:
                bind.execute(scopes.insert().values(
                    role_id=admin_id, permission_id=perm_id, scope_type="GLOBAL", scope_id=None, is_active=True,
                    granted_by_user_id=None, created_at=now, updated_at=now))
            else:
                bind.execute(scopes.update().where(scopes.c.id == grant[0]).values(is_active=True))


def downgrade():
    # Permission rows are intentionally kept (same policy as the other seed migrations).
    for table in ("portal_ticket_files", "portal_ticket_messages", "portal_tickets", "portal_order_files",
                  "portal_orders", "portal_settings", "portal_payment_terms", "portal_packaging_types",
                  "portal_customer_prices", "portal_weight_brackets", "portal_products", "portal_price_categories",
                  "portal_activity_logs", "portal_refresh_tokens", "portal_accounts"):
        op.drop_table(table)
