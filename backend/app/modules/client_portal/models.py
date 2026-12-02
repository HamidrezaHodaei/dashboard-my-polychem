"""
Customer-portal module (portal.polychemmb.com) -- «مدیریت پرتال مشتریان».

Design rules (see CLIENT_PORTAL.md):
* The customer bank (`customers`, modules/customers) stays the ONLY place company data lives.
  A portal login is a row in `portal_accounts` that points at `customers.id`; nothing about the
  company is copied here.
* Staff (`users`) and customer (`portal_accounts`) authentication are separate: different table,
  different JWT `type` claim (`customer_access`), different decorator.
* Prices / orders / tickets are the data staff manage from the internal panel; they are linked to
  the customer bank by `customer_id` and every customer-facing query is filtered by it.
"""
from datetime import datetime

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import ActiveFlagMixin, BigIntUnsigned, SoftDeleteMixin, TimestampMixin
from app.extensions import db


# ── accounts ─────────────────────────────────────────────────────────
class PortalAccount(TimestampMixin, SoftDeleteMixin, ActiveFlagMixin, db.Model):
    """A customer-side login. Many accounts may belong to one customer-bank company."""

    __tablename__ = "portal_accounts"
    __table_args__ = (
        UniqueConstraint("username", name="uq_portal_accounts_username"),
        Index("ix_portal_accounts_customer", "customer_id"),
    )

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    username: Mapped[str] = mapped_column(String(60), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(190), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    profile_image: Mapped[str | None] = mapped_column(String(255), nullable=True)  # stored file name

    # سطح دسترسی: VIEWER (prices only) < ORDERER (+orders, tickets) < MANAGER (+manage the company's own users)
    access_level: Mapped[str] = mapped_column(String(12), nullable=False, default="ORDERER", server_default="ORDERER")
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_login_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_by_user_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    customer = relationship("Customer", lazy="joined")


class PortalRefreshToken(TimestampMixin, db.Model):
    """Opaque refresh token (only its SHA-256 is stored), rotated on every use."""

    __tablename__ = "portal_refresh_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_portal_refresh_tokens_hash"),)

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    account_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PortalActivityLog(db.Model):
    """Login / logout / profile / order / ticket events of customer accounts."""

    __tablename__ = "portal_activity_logs"
    __table_args__ = (
        Index("ix_portal_activity_customer_time", "customer_id", "created_at"),
        Index("ix_portal_activity_account_time", "account_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("customers.id", ondelete="CASCADE"), nullable=True
    )
    account_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_accounts.id", ondelete="SET NULL"), nullable=True
    )
    username: Mapped[str | None] = mapped_column(String(60), nullable=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)  # LOGIN, LOGIN_FAILED, LOGOUT, ORDER_CREATE ...
    detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


# ── price list (managed by staff, shown to customers) ───────────────
class PortalPriceCategory(TimestampMixin, ActiveFlagMixin, db.Model):
    __tablename__ = "portal_price_categories"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_price_categories.id", ondelete="CASCADE"), nullable=True
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class PortalProduct(TimestampMixin, ActiveFlagMixin, db.Model):
    __tablename__ = "portal_products"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    product_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    category_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_price_categories.id", ondelete="RESTRICT"), nullable=False
    )
    subcategory_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_price_categories.id", ondelete="SET NULL"), nullable=True
    )
    free_shipping_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=30000, server_default="30000")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    brackets = relationship(
        "PortalWeightBracket", lazy="select", cascade="all, delete-orphan", order_by="PortalWeightBracket.min_weight"
    )


class PortalWeightBracket(TimestampMixin, db.Model):
    __tablename__ = "portal_weight_brackets"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    min_weight: Mapped[int] = mapped_column(Integer, nullable=False)
    price_per_kg: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)


class PortalCustomerPrice(TimestampMixin, db.Model):
    """قیمت ویژه: a per-customer price/kg for one weight bracket (overrides the list price for that company only)."""

    __tablename__ = "portal_customer_prices"
    __table_args__ = (
        UniqueConstraint("customer_id", "bracket_id", name="uq_portal_customer_prices"),
        Index("ix_portal_customer_prices_customer", "customer_id"),
    )

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    bracket_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_weight_brackets.id", ondelete="CASCADE"), nullable=False
    )
    price_per_kg: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)


class PortalPackagingType(TimestampMixin, ActiveFlagMixin, db.Model):
    __tablename__ = "portal_packaging_types"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    extra_cost: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0, server_default="0")
    cost_type: Mapped[str] = mapped_column(String(10), nullable=False, default="fixed", server_default="fixed")  # fixed|percent


class PortalPaymentTerm(TimestampMixin, ActiveFlagMixin, db.Model):
    __tablename__ = "portal_payment_terms"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    adjustment: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0, server_default="0")
    adjustment_type: Mapped[str] = mapped_column(String(10), nullable=False, default="percent", server_default="percent")


class PortalSetting(TimestampMixin, db.Model):
    """Key/value settings of the portal (e.g. delivery_cost_customer)."""

    __tablename__ = "portal_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str | None] = mapped_column(String(255), nullable=True)


# ── orders ───────────────────────────────────────────────────────────
ORDER_STATUSES = (
    "awaiting_proforma",           # پیش‌فاکتور (staff prepares it)
    "awaiting_proforma_approval",  # تایید (customer uploads the signed copy)
    "awaiting_bill_issue",         # حواله
    "awaiting_loading",            # بارگیری
    "loading_complete",            # بارگیری شده
    "delivered",                   # تحویل
    "cancelled",                   # لغو
)


class PortalOrder(TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "portal_orders"
    __table_args__ = (
        UniqueConstraint("order_number", name="uq_portal_orders_number"),
        Index("ix_portal_orders_customer_status", "customer_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    order_number: Mapped[str] = mapped_column(String(30), nullable=False)
    customer_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_accounts.id", ondelete="SET NULL"), nullable=True
    )
    product_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_products.id", ondelete="SET NULL"), nullable=True
    )
    # snapshots: a later price-list edit must never rewrite an order that already exists
    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    packaging_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payment_term_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_method: Mapped[str] = mapped_column(String(12), nullable=False, default="factory", server_default="factory")
    weight_kg: Mapped[int] = mapped_column(Integer, nullable=False)
    price_per_kg: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    total_price: Mapped[float] = mapped_column(Numeric(20, 2), nullable=False, default=0)
    price_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="awaiting_proforma", server_default="awaiting_proforma")
    customer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    staff_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # driver / vehicle (filled by staff when loading is arranged)
    driver_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    driver_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    vehicle_plate: Mapped[str | None] = mapped_column(String(30), nullable=True)
    vehicle_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    estimated_delivery_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    driver_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    status_changed_by_user_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    customer = relationship("Customer", lazy="joined")
    account = relationship("PortalAccount", lazy="select", foreign_keys=[account_id])
    files = relationship("PortalOrderFile", lazy="select", cascade="all, delete-orphan", order_by="PortalOrderFile.id")


class PortalOrderFile(TimestampMixin, db.Model):
    __tablename__ = "portal_order_files"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    order_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_type: Mapped[str] = mapped_column(String(24), nullable=False)  # proforma_admin | proforma_signed
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(80), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uploaded_by_account_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_accounts.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by_user_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


# ── tickets ──────────────────────────────────────────────────────────
# the vocabulary the customer UI already knows: open / inprogress (customer wrote last) / awaiting (staff answered,
# waiting for the customer) / resolved / closed
TICKET_STATUSES = ("open", "inprogress", "awaiting", "resolved", "closed")


class PortalTicket(TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "portal_tickets"
    __table_args__ = (
        UniqueConstraint("ticket_number", name="uq_portal_tickets_number"),
        Index("ix_portal_tickets_customer_status", "customer_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    ticket_number: Mapped[str] = mapped_column(String(30), nullable=False)
    customer_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_accounts.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False, default="other", server_default="other")
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default="medium", server_default="medium")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open", server_default="open")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    customer = relationship("Customer", lazy="joined")
    account = relationship("PortalAccount", lazy="select", foreign_keys=[account_id])
    messages = relationship(
        "PortalTicketMessage", lazy="select", cascade="all, delete-orphan", order_by="PortalTicketMessage.id"
    )
    files = relationship("PortalTicketFile", lazy="select", cascade="all, delete-orphan", order_by="PortalTicketFile.id")


class PortalTicketMessage(db.Model):
    __tablename__ = "portal_ticket_messages"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_tickets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_type: Mapped[str] = mapped_column(String(10), nullable=False)  # client | admin (staff)
    sender_account_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_accounts.id", ondelete="SET NULL"), nullable=True
    )
    sender_user_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sender_name: Mapped[str | None] = mapped_column(String(200), nullable=True)  # fixed at insert time
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class PortalTicketFile(TimestampMixin, db.Model):
    __tablename__ = "portal_ticket_files"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("portal_tickets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(80), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
