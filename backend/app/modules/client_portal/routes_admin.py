"""
/api/portal-admin/*  -- «مدیریت پرتال مشتریان» inside the staff panel (myportal.polychemmb.com).

Staff authentication (`require_authenticated`) + the independent `portal.*` permissions, checked in every
handler (`need`). Customers, orders and tickets are the same rows the customer portal reads; nothing is
duplicated -- the company itself is the existing customer bank (`customers`, modules/customers).
"""
from datetime import date, datetime

from flask import Blueprint, g, request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_

from app.core.auth.decorators import require_authenticated
from app.extensions import db
from app.modules.client_portal import auth, files, pricing
from app.modules.client_portal.common import can, customer_name, jdt, need, person_name
from app.modules.client_portal.models import (
    ORDER_STATUSES, TICKET_STATUSES, PortalAccount, PortalActivityLog, PortalCustomerPrice, PortalOrder,
    PortalOrderFile, PortalPackagingType, PortalPaymentTerm, PortalPriceCategory, PortalProduct, PortalSetting,
    PortalTicket, PortalTicketFile, PortalTicketMessage, PortalWeightBracket,
)
from app.modules.client_portal.routes_client import ACTION_LABELS, order_dict, ticket_dict
from app.modules.customers.models import Customer
from app.utils.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.utils.pagination import paginate_query, parse_pagination
from app.utils.responses import success_response

bp = Blueprint("portal_admin", __name__, url_prefix="/api/portal-admin")
MIN_PASSWORD = 8


def _body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _meta(page, per_page, total) -> dict:
    return {"page": page, "per_page": per_page, "total": total}


# ── schemas ──────────────────────────────────────────────────────────
class AccountCreate(BaseModel):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9_.\-]+$")
    password: str = Field(min_length=MIN_PASSWORD, max_length=200)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=190)
    phone: str | None = Field(default=None, max_length=30)
    access_level: str = "ORDERER"
    must_change_password: bool = False  # the customer UI has no forced-change screen yet

    @field_validator("access_level")
    @classmethod
    def _level(cls, v):
        if v not in auth.LEVELS:
            raise ValueError("Unknown access level.")
        return v


class AccountUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=60, pattern=r"^[A-Za-z0-9_.\-]+$")
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=190)
    phone: str | None = Field(default=None, max_length=30)
    access_level: str | None = None
    is_active: bool | None = None

    @field_validator("access_level")
    @classmethod
    def _level(cls, v):
        if v is not None and v not in auth.LEVELS:
            raise ValueError("Unknown access level.")
        return v


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=200)
    must_change_password: bool = False


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    parent_id: int | None = None
    display_order: int = 0
    is_active: bool = True


class BracketIn(BaseModel):
    min_weight: int = Field(ge=0)
    price_per_kg: float = Field(ge=0)


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    product_code: str | None = Field(default=None, max_length=60)
    category_id: int
    subcategory_id: int | None = None
    free_shipping_threshold: int = Field(default=30000, ge=0)
    description: str | None = None
    is_active: bool = True
    brackets: list[BracketIn] | None = None  # None = leave the brackets alone (update)


class PackagingIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    extra_cost: float = 0
    cost_type: str = Field(default="fixed", pattern="^(fixed|percent)$")
    is_active: bool = True


class PaymentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    adjustment: float = 0
    adjustment_type: str = Field(default="percent", pattern="^(fixed|percent)$")
    is_active: bool = True


class SettingsIn(BaseModel):
    delivery_cost_customer: float | None = Field(default=None, ge=0)
    delivery_method: str | None = Field(default=None, pattern="^(factory|customer)$")


class SpecialPrice(BaseModel):
    bracket_id: int
    price_per_kg: float | None = Field(default=None, ge=0)  # None = remove the special price


class OrderUpdate(BaseModel):
    status: str | None = None
    staff_note: str | None = None
    driver_name: str | None = Field(default=None, max_length=120)
    driver_phone: str | None = Field(default=None, max_length=30)
    vehicle_plate: str | None = Field(default=None, max_length=30)
    vehicle_type: str | None = Field(default=None, max_length=60)
    estimated_delivery_date: date | None = None
    driver_notes: str | None = None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in ORDER_STATUSES:
            raise ValueError("Unknown status.")
        return v


class TicketReply(BaseModel):
    message: str = Field(min_length=1, max_length=10_000)


class TicketStatus(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in TICKET_STATUSES:
            raise ValueError("Unknown status.")
        return v


# ── serializers ──────────────────────────────────────────────────────
def _account(a: PortalAccount) -> dict:
    return {
        "id": a.id, "customer_id": a.customer_id, "company_name": customer_name(a.customer),
        "username": a.username, "first_name": a.first_name, "last_name": a.last_name,
        "full_name": person_name(a.first_name, a.last_name), "email": a.email, "phone": a.phone,
        "access_level": a.access_level, "access_level_label": auth.LEVEL_LABELS.get(a.access_level),
        "abilities": sorted(auth.abilities(a)), "is_active": a.is_active, "must_change_password": a.must_change_password,
        "last_login_at": a.last_login_at.isoformat() + "Z" if a.last_login_at else None,
        "last_login_jalali": jdt(a.last_login_at), "last_login_ip": a.last_login_ip,
        "locked": bool(a.locked_until and a.locked_until > datetime.utcnow()),
        "created_at": a.created_at.isoformat() + "Z" if a.created_at else None,
    }


def _log(r: PortalActivityLog) -> dict:
    return {"id": r.id, "account_id": r.account_id, "username": r.username, "action": r.action,
            "label": ACTION_LABELS.get(r.action, r.action), "detail": r.detail, "success": r.success,
            "ip_address": r.ip_address, "time": jdt(r.created_at)}


def _customer_or_404(customer_id: int) -> Customer:
    c = db.session.get(Customer, customer_id)
    if c is None or c.deleted_at is not None:
        raise NotFoundError("Customer not found.")
    return c


def _account_or_404(account_id: int) -> PortalAccount:
    a = db.session.get(PortalAccount, account_id)
    if a is None or a.deleted_at is not None:
        raise NotFoundError("Account not found.")
    return a


def _username_taken(username: str, exclude_id: int | None = None) -> bool:
    q = db.session.query(PortalAccount.id).filter(
        func.lower(PortalAccount.username) == username.lower(), PortalAccount.deleted_at.is_(None))
    if exclude_id:
        q = q.filter(PortalAccount.id != exclude_id)
    return q.first() is not None


# ── customers (read from the customer bank) ─────────────────────────
@bp.get("/stats")
@require_authenticated
def stats():
    need(g.current_user, "portal.customer.read")
    live = PortalAccount.deleted_at.is_(None)
    since = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    data = {
        "accounts": db.session.query(func.count(PortalAccount.id)).filter(live).scalar(),
        "active_accounts": db.session.query(func.count(PortalAccount.id)).filter(live, PortalAccount.is_active.is_(True)).scalar(),
        "customers_with_account": db.session.query(func.count(func.distinct(PortalAccount.customer_id))).filter(live).scalar(),
        "logins_today": db.session.query(func.count(PortalActivityLog.id)).filter(
            PortalActivityLog.action == "LOGIN", PortalActivityLog.created_at >= since).scalar(),
        "open_orders": db.session.query(func.count(PortalOrder.id)).filter(
            PortalOrder.deleted_at.is_(None), PortalOrder.status.notin_(("delivered", "cancelled"))).scalar(),
        "open_tickets": db.session.query(func.count(PortalTicket.id)).filter(
            PortalTicket.deleted_at.is_(None), PortalTicket.status != "closed").scalar(),
    }
    return success_response(data=data)


@bp.get("/customers")
@require_authenticated
def list_customers():
    need(g.current_user, "portal.customer.read")
    page, per_page = parse_pagination(request.args)
    q = db.session.query(Customer).filter(Customer.deleted_at.is_(None))
    term = (request.args.get("q") or "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter(or_(Customer.company_name.like(like), Customer.brand_name.like(like), Customer.first_name.like(like),
                         Customer.last_name.like(like), Customer.company_national_id.like(like),
                         Customer.national_id.like(like)))
    has = request.args.get("has_account")
    sub = db.session.query(PortalAccount.customer_id).filter(PortalAccount.deleted_at.is_(None))
    if has in ("true", "1"):
        q = q.filter(Customer.id.in_(sub))
    elif has in ("false", "0"):
        q = q.filter(Customer.id.notin_(sub))
    rows, total = paginate_query(q.order_by(Customer.id.desc()), page, per_page)
    ids = [c.id for c in rows]
    agg = {}
    if ids:
        for cid, cnt, act, last in db.session.query(
                PortalAccount.customer_id, func.count(PortalAccount.id),
                func.sum(db.case((PortalAccount.is_active.is_(True), 1), else_=0)), func.max(PortalAccount.last_login_at)
        ).filter(PortalAccount.customer_id.in_(ids), PortalAccount.deleted_at.is_(None)).group_by(PortalAccount.customer_id):
            agg[cid] = (cnt, int(act or 0), last)
    data = []
    for c in rows:
        cnt, act, last = agg.get(c.id, (0, 0, None))
        data.append({"id": c.id, "name": customer_name(c), "customer_type": c.customer_type.value if c.customer_type else None,
                     "national_id": c.company_national_id or c.national_id, "is_active": c.is_active,
                     "accounts_count": cnt, "active_accounts": act, "last_login_jalali": jdt(last)})
    return success_response(data=data, meta=_meta(page, per_page, total))


@bp.get("/customers/<int:customer_id>")
@require_authenticated
def customer_detail(customer_id: int):
    need(g.current_user, "portal.customer.read")
    c = _customer_or_404(customer_id)
    accounts = []
    if can(g.current_user, "portal.account.read"):
        accounts = [_account(a) for a in db.session.query(PortalAccount).filter_by(customer_id=c.id).filter(
            PortalAccount.deleted_at.is_(None)).order_by(PortalAccount.id).all()]
    orders = db.session.query(func.count(PortalOrder.id)).filter_by(customer_id=c.id).filter(PortalOrder.deleted_at.is_(None)).scalar()
    tickets = db.session.query(func.count(PortalTicket.id)).filter_by(customer_id=c.id).filter(PortalTicket.deleted_at.is_(None)).scalar()
    return success_response(data={
        "id": c.id, "name": customer_name(c), "customer_type": c.customer_type.value if c.customer_type else None,
        "national_id": c.company_national_id or c.national_id, "economic_id": c.economic_id,
        "phone": c.company_phone, "address": c.head_office_address, "is_active": c.is_active,
        "accounts": accounts, "orders_count": orders, "tickets_count": tickets,
    })


# ── accounts ─────────────────────────────────────────────────────────
@bp.get("/accounts")
@require_authenticated
def list_accounts():
    need(g.current_user, "portal.account.read")
    page, per_page = parse_pagination(request.args)
    q = db.session.query(PortalAccount).filter(PortalAccount.deleted_at.is_(None))
    if request.args.get("customer_id", type=int):
        q = q.filter_by(customer_id=request.args.get("customer_id", type=int))
    term = (request.args.get("q") or "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter(or_(PortalAccount.username.like(like), PortalAccount.first_name.like(like),
                         PortalAccount.last_name.like(like), PortalAccount.email.like(like)))
    rows, total = paginate_query(q.order_by(PortalAccount.id.desc()), page, per_page)
    return success_response(data=[_account(a) for a in rows], meta=_meta(page, per_page, total))


@bp.post("/customers/<int:customer_id>/accounts")
@require_authenticated
def create_account(customer_id: int):
    need(g.current_user, "portal.account.create")
    c = _customer_or_404(customer_id)
    p = AccountCreate.model_validate(_body())
    if _username_taken(p.username):
        raise ConflictError("This username is already taken.")
    a = PortalAccount(customer_id=c.id, username=p.username.strip().lower(), password_hash="x",
                      first_name=p.first_name, last_name=p.last_name, email=(p.email or None), phone=p.phone,
                      access_level=p.access_level, created_by_user_id=g.current_user.id)
    db.session.add(a)
    db.session.flush()
    auth.set_password(a, p.password, must_change=p.must_change_password)
    db.session.commit()
    return success_response(data=_account(a), status_code=201)


@bp.put("/accounts/<int:account_id>")
@require_authenticated
def update_account(account_id: int):
    need(g.current_user, "portal.account.update")
    a = _account_or_404(account_id)
    p = AccountUpdate.model_validate(_body())
    changes = p.model_dump(exclude_unset=True)
    if "username" in changes and changes["username"]:
        new = changes["username"].strip().lower()
        if _username_taken(new, a.id):
            raise ConflictError("This username is already taken.")
        changes["username"] = new
    for key, value in changes.items():
        setattr(a, key, value if value != "" else None)
    if changes.get("is_active") is False or "access_level" in changes:
        auth.revoke_all(a.id)  # a disabled / downgraded account must sign in again
    db.session.commit()
    return success_response(data=_account(a))


@bp.post("/accounts/<int:account_id>/reset-password")
@require_authenticated
def reset_password(account_id: int):
    need(g.current_user, "portal.account.update")
    a = _account_or_404(account_id)
    p = PasswordReset.model_validate(_body())
    auth.set_password(a, p.new_password, must_change=p.must_change_password)
    db.session.commit()
    return success_response(data=_account(a))


@bp.post("/accounts/<int:account_id>/unlock")
@require_authenticated
def unlock_account(account_id: int):
    need(g.current_user, "portal.account.update")
    a = _account_or_404(account_id)
    a.locked_until = None
    a.failed_login_count = 0
    db.session.commit()
    return success_response(data=_account(a))


@bp.delete("/accounts/<int:account_id>")
@require_authenticated
def delete_account(account_id: int):
    need(g.current_user, "portal.account.delete")
    a = _account_or_404(account_id)
    a.deleted_at = datetime.utcnow()
    a.is_active = False
    auth.revoke_all(a.id)
    db.session.commit()
    return success_response(data={"id": a.id})


@bp.get("/activity")
@require_authenticated
def activity():
    need(g.current_user, "portal.account.read")
    page, per_page = parse_pagination(request.args)
    q = db.session.query(PortalActivityLog)
    if request.args.get("customer_id", type=int):
        q = q.filter_by(customer_id=request.args.get("customer_id", type=int))
    if request.args.get("account_id", type=int):
        q = q.filter_by(account_id=request.args.get("account_id", type=int))
    rows, total = paginate_query(q.order_by(PortalActivityLog.id.desc()), page, per_page)
    return success_response(data=[_log(r) for r in rows], meta=_meta(page, per_page, total))


# ── price list ───────────────────────────────────────────────────────
def _product(p: PortalProduct) -> dict:
    return {"id": p.id, "name": p.name, "product_code": p.product_code, "category_id": p.category_id,
            "subcategory_id": p.subcategory_id, "free_shipping_threshold": p.free_shipping_threshold,
            "description": p.description, "is_active": p.is_active,
            "brackets": [{"id": b.id, "min_weight": b.min_weight, "price_per_kg": float(b.price_per_kg)} for b in p.brackets]}


def _simple(row, *fields) -> dict:
    return {f: (float(getattr(row, f)) if hasattr(getattr(row, f), "as_tuple") else getattr(row, f)) for f in ("id", *fields)}


def _get_or_404(model, row_id: int, label: str):
    row = db.session.get(model, row_id)
    if row is None:
        raise NotFoundError(f"{label} not found.")
    return row


def _set_brackets(product: PortalProduct, brackets: list[BracketIn]) -> None:
    if len({b.min_weight for b in brackets}) != len(brackets):
        raise InvalidInputError("Two brackets have the same minimum weight.", "brackets")
    keep = {b.min_weight: b for b in brackets}
    for existing in list(product.brackets):
        if existing.min_weight in keep:  # keep the row id so customer special prices stay attached
            existing.price_per_kg = keep.pop(existing.min_weight).price_per_kg
        else:
            product.brackets.remove(existing)
    for b in keep.values():
        product.brackets.append(PortalWeightBracket(min_weight=b.min_weight, price_per_kg=b.price_per_kg))


@bp.get("/price/overview")
@require_authenticated
def price_overview():
    need(g.current_user, "portal.price.read")
    return success_response(data={
        "categories": [_simple(c, "name", "parent_id", "display_order", "is_active")
                       for c in db.session.query(PortalPriceCategory).order_by(PortalPriceCategory.display_order, PortalPriceCategory.name)],
        "products": [_product(p) for p in db.session.query(PortalProduct).order_by(PortalProduct.name)],
        "packaging": [_simple(r, "name", "extra_cost", "cost_type", "is_active") for r in db.session.query(PortalPackagingType).order_by(PortalPackagingType.name)],
        "payment_terms": [_simple(r, "name", "adjustment", "adjustment_type", "is_active") for r in db.session.query(PortalPaymentTerm).order_by(PortalPaymentTerm.name)],
        "settings": {"delivery_cost_customer": float(pricing.delivery_cost()),
                     "delivery_method": pricing.get_setting("delivery_method", "factory")},
    })


@bp.post("/price/categories")
@require_authenticated
def create_category():
    need(g.current_user, "portal.price.create")
    p = CategoryIn.model_validate(_body())
    if p.parent_id is not None:
        _get_or_404(PortalPriceCategory, p.parent_id, "Parent category")
    row = PortalPriceCategory(**p.model_dump())
    db.session.add(row)
    db.session.commit()
    return success_response(data=_simple(row, "name", "parent_id", "display_order", "is_active"), status_code=201)


@bp.put("/price/categories/<int:row_id>")
@require_authenticated
def update_category(row_id: int):
    need(g.current_user, "portal.price.update")
    row = _get_or_404(PortalPriceCategory, row_id, "Category")
    p = CategoryIn.model_validate({**_simple(row, "name", "parent_id", "display_order", "is_active"), **_body()})
    if p.parent_id == row.id:
        raise InvalidInputError("A category cannot be its own parent.", "parent_id")
    for k, v in p.model_dump().items():
        setattr(row, k, v)
    db.session.commit()
    return success_response(data=_simple(row, "name", "parent_id", "display_order", "is_active"))


@bp.delete("/price/categories/<int:row_id>")
@require_authenticated
def delete_category(row_id: int):
    need(g.current_user, "portal.price.delete")
    row = _get_or_404(PortalPriceCategory, row_id, "Category")
    if db.session.query(PortalProduct.id).filter(or_(PortalProduct.category_id == row.id, PortalProduct.subcategory_id == row.id)).first():
        raise ConflictError("This category still has products. Move or remove them first.")
    db.session.query(PortalPriceCategory).filter_by(parent_id=row.id).update({"parent_id": None})
    db.session.delete(row)
    db.session.commit()
    return success_response(data={"id": row_id})


@bp.post("/price/products")
@require_authenticated
def create_product():
    need(g.current_user, "portal.price.create")
    p = ProductIn.model_validate(_body())
    _get_or_404(PortalPriceCategory, p.category_id, "Category")
    row = PortalProduct(**p.model_dump(exclude={"brackets"}))
    db.session.add(row)
    db.session.flush()
    _set_brackets(row, p.brackets or [])
    db.session.commit()
    return success_response(data=_product(row), status_code=201)


@bp.put("/price/products/<int:row_id>")
@require_authenticated
def update_product(row_id: int):
    need(g.current_user, "portal.price.update")
    row = _get_or_404(PortalProduct, row_id, "Product")
    current = _product(row)
    current.pop("brackets")
    p = ProductIn.model_validate({**current, **_body()})
    for k, v in p.model_dump(exclude={"brackets"}).items():
        setattr(row, k, v)
    if p.brackets is not None:
        _set_brackets(row, p.brackets)
    db.session.commit()
    return success_response(data=_product(row))


@bp.delete("/price/products/<int:row_id>")
@require_authenticated
def delete_product(row_id: int):
    need(g.current_user, "portal.price.delete")
    row = _get_or_404(PortalProduct, row_id, "Product")
    row.is_active = False  # orders keep a snapshot, but a retired product must never be orderable again
    db.session.commit()
    return success_response(data={"id": row_id})


def _crud(model, schema, url: str, label: str, fields: tuple[str, ...]):
    def create():
        need(g.current_user, "portal.price.create")
        p = schema.model_validate(_body())
        row = model(**p.model_dump())
        db.session.add(row)
        db.session.commit()
        return success_response(data=_simple(row, *fields), status_code=201)

    def update(row_id: int):
        need(g.current_user, "portal.price.update")
        row = _get_or_404(model, row_id, label)
        p = schema.model_validate({**_simple(row, *fields), **_body()})
        for k, v in p.model_dump().items():
            setattr(row, k, v)
        db.session.commit()
        return success_response(data=_simple(row, *fields))

    def delete(row_id: int):
        need(g.current_user, "portal.price.delete")
        row = _get_or_404(model, row_id, label)
        row.is_active = False
        db.session.commit()
        return success_response(data={"id": row_id})

    name = url.replace("-", "_")
    bp.add_url_rule(f"/price/{url}", f"create_{name}", require_authenticated(create), methods=["POST"])
    bp.add_url_rule(f"/price/{url}/<int:row_id>", f"update_{name}", require_authenticated(update), methods=["PUT"])
    bp.add_url_rule(f"/price/{url}/<int:row_id>", f"delete_{name}", require_authenticated(delete), methods=["DELETE"])


_crud(PortalPackagingType, PackagingIn, "packaging", "Packaging", ("name", "extra_cost", "cost_type", "is_active"))
_crud(PortalPaymentTerm, PaymentIn, "payment-terms", "Payment term", ("name", "adjustment", "adjustment_type", "is_active"))


@bp.put("/price/settings")
@require_authenticated
def update_settings():
    need(g.current_user, "portal.price.update")
    p = SettingsIn.model_validate(_body())
    for key, value in p.model_dump(exclude_none=True).items():
        row = db.session.get(PortalSetting, key) or PortalSetting(key=key)
        row.value = str(value)
        db.session.add(row)
    db.session.commit()
    return success_response(data={"delivery_cost_customer": float(pricing.delivery_cost()),
                                  "delivery_method": pricing.get_setting("delivery_method", "factory")})


@bp.get("/price/customers/<int:customer_id>")
@require_authenticated
def special_prices(customer_id: int):
    need(g.current_user, "portal.price.read")
    _customer_or_404(customer_id)
    rows = db.session.query(PortalCustomerPrice).filter_by(customer_id=customer_id).all()
    return success_response(data=[{"bracket_id": r.bracket_id, "price_per_kg": float(r.price_per_kg)} for r in rows])


@bp.put("/price/customers/<int:customer_id>")
@require_authenticated
def set_special_prices(customer_id: int):
    need(g.current_user, "portal.price.update")
    _customer_or_404(customer_id)
    items = [SpecialPrice.model_validate(i) for i in (_body().get("prices") or [])]
    for item in items:
        _get_or_404(PortalWeightBracket, item.bracket_id, "Bracket")
        row = db.session.query(PortalCustomerPrice).filter_by(customer_id=customer_id, bracket_id=item.bracket_id).first()
        if item.price_per_kg is None:
            if row is not None:
                db.session.delete(row)
        elif row is None:
            db.session.add(PortalCustomerPrice(customer_id=customer_id, bracket_id=item.bracket_id, price_per_kg=item.price_per_kg))
        else:
            row.price_per_kg = item.price_per_kg
    db.session.commit()
    return special_prices(customer_id)


# ── orders ───────────────────────────────────────────────────────────
def _order_admin(o: PortalOrder) -> dict:
    data = order_dict(o, detail=True)
    data.update({"customer_id": o.customer_id, "company_name": customer_name(o.customer),
                 "account_username": o.account.username if o.account else None, "staff_note": o.staff_note,
                 "created_jalali": jdt(o.created_at)})
    return data


def _admin_order_or_404(order_id: int) -> PortalOrder:
    o = db.session.get(PortalOrder, order_id)
    if o is None or o.deleted_at is not None:
        raise NotFoundError("Order not found.")
    return o


@bp.get("/orders")
@require_authenticated
def admin_orders():
    need(g.current_user, "portal.order.read")
    page, per_page = parse_pagination(request.args)
    q = db.session.query(PortalOrder).filter(PortalOrder.deleted_at.is_(None))
    if request.args.get("status") in ORDER_STATUSES:
        q = q.filter_by(status=request.args["status"])
    if request.args.get("customer_id", type=int):
        q = q.filter_by(customer_id=request.args.get("customer_id", type=int))
    term = (request.args.get("q") or "").strip()
    if term:
        q = q.filter(or_(PortalOrder.order_number.like(f"%{term}%"), PortalOrder.product_name.like(f"%{term}%")))
    rows, total = paginate_query(q.order_by(PortalOrder.id.desc()), page, per_page)
    data = []
    for o in rows:
        d = order_dict(o)
        d.update({"customer_id": o.customer_id, "company_name": customer_name(o.customer), "created_jalali": jdt(o.created_at)})
        data.append(d)
    return success_response(data=data, meta=_meta(page, per_page, total))


@bp.get("/orders/<int:order_id>")
@require_authenticated
def admin_order(order_id: int):
    need(g.current_user, "portal.order.read")
    return success_response(data=_order_admin(_admin_order_or_404(order_id)))


@bp.put("/orders/<int:order_id>")
@require_authenticated
def admin_order_update(order_id: int):
    need(g.current_user, "portal.order.update")
    o = _admin_order_or_404(order_id)
    p = OrderUpdate.model_validate(_body())
    for key, value in p.model_dump(exclude_unset=True).items():
        setattr(o, key, value)
    if "status" in p.model_fields_set:
        o.status_changed_by_user_id = g.current_user.id
    db.session.commit()
    return success_response(data=_order_admin(o))


@bp.post("/orders/<int:order_id>/proforma")
@require_authenticated
def admin_upload_proforma(order_id: int):
    need(g.current_user, "portal.order.update")
    o = _admin_order_or_404(order_id)
    stored, name, size = files.save_upload(request.files.get("file"), files.DOCS)
    db.session.add(PortalOrderFile(order_id=o.id, file_type="proforma_admin", original_name=name, stored_name=stored,
                                   size_bytes=size, uploaded_by_user_id=g.current_user.id))
    if o.status == "awaiting_proforma":  # the customer is now asked to sign it
        o.status = "awaiting_proforma_approval"
        o.status_changed_by_user_id = g.current_user.id
    db.session.commit()
    return success_response(data=_order_admin(o), status_code=201)


@bp.get("/orders/files/<int:file_id>")
@require_authenticated
def admin_order_file(file_id: int):
    need(g.current_user, "portal.order.read")
    row = _get_or_404(PortalOrderFile, file_id, "File")
    return files.send_stored(row.stored_name, row.original_name)


# ── tickets ──────────────────────────────────────────────────────────
def _ticket_admin(t: PortalTicket) -> dict:
    data = ticket_dict(t, detail=True)
    data.update({"customer_id": t.customer_id, "company_name": customer_name(t.customer),
                 "account_username": t.account.username if t.account else None, "created_jalali": jdt(t.created_at)})
    for m, raw in zip(data["messages"], t.messages):
        m["time"] = jdt(raw.created_at)
    return data


def _admin_ticket_or_404(ticket_id: int) -> PortalTicket:
    t = db.session.get(PortalTicket, ticket_id)
    if t is None or t.deleted_at is not None:
        raise NotFoundError("Ticket not found.")
    return t


@bp.get("/tickets")
@require_authenticated
def admin_tickets():
    need(g.current_user, "portal.ticket.read")
    page, per_page = parse_pagination(request.args)
    q = db.session.query(PortalTicket).filter(PortalTicket.deleted_at.is_(None))
    if request.args.get("status") in TICKET_STATUSES:
        q = q.filter_by(status=request.args["status"])
    if request.args.get("customer_id", type=int):
        q = q.filter_by(customer_id=request.args.get("customer_id", type=int))
    term = (request.args.get("q") or "").strip()
    if term:
        q = q.filter(or_(PortalTicket.ticket_number.like(f"%{term}%"), PortalTicket.title.like(f"%{term}%")))
    rows, total = paginate_query(q.order_by(PortalTicket.id.desc()), page, per_page)
    data = []
    for t in rows:
        d = ticket_dict(t)
        d.update({"customer_id": t.customer_id, "company_name": customer_name(t.customer), "created_jalali": jdt(t.created_at)})
        data.append(d)
    return success_response(data=data, meta=_meta(page, per_page, total))


@bp.get("/tickets/<int:ticket_id>")
@require_authenticated
def admin_ticket(ticket_id: int):
    need(g.current_user, "portal.ticket.read")
    return success_response(data=_ticket_admin(_admin_ticket_or_404(ticket_id)))


@bp.post("/tickets/<int:ticket_id>/messages")
@require_authenticated
def admin_ticket_reply(ticket_id: int):
    need(g.current_user, "portal.ticket.update")
    t = _admin_ticket_or_404(ticket_id)
    p = TicketReply.model_validate(_body())
    u = g.current_user
    db.session.add(PortalTicketMessage(
        ticket_id=t.id, sender_type="admin", sender_user_id=u.id,
        sender_name=getattr(u, "full_name", None) or getattr(u, "email", None) or "پشتیبانی پلیکم", message=p.message.strip()))
    t.status = "awaiting"
    db.session.commit()
    return success_response(data=_ticket_admin(t), status_code=201)


@bp.put("/tickets/<int:ticket_id>")
@require_authenticated
def admin_ticket_status(ticket_id: int):
    need(g.current_user, "portal.ticket.update")
    t = _admin_ticket_or_404(ticket_id)
    p = TicketStatus.model_validate(_body())
    t.status = p.status
    t.closed_at = datetime.utcnow() if p.status == "closed" else None
    db.session.commit()
    return success_response(data=_ticket_admin(t))


@bp.get("/tickets/files/<int:file_id>")
@require_authenticated
def admin_ticket_file(file_id: int):
    need(g.current_user, "portal.ticket.read")
    row = _get_or_404(PortalTicketFile, file_id, "File")
    return files.send_stored(row.stored_name, row.original_name)
