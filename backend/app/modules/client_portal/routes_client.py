"""
/api/client/*  -- the customer portal (portal.polychemmb.com).

Response shapes are the ones the portal UI has always read (`success` + top-level keys, see common.ok).
Isolation rule: EVERY query below filters by `g.portal_customer_id` (taken from the authenticated
account row). A row id from the URL is only ever looked up together with that customer id, so another
company's order / ticket / file answers 404 exactly like a row that does not exist.
"""
from datetime import datetime

from flask import Blueprint, current_app, g, request
from pydantic import BaseModel, Field, field_validator

from app.extensions import db
from app.modules.client_portal import auth, files, pricing
from app.modules.client_portal.common import customer_name, jdt, ok, person_name
from app.modules.client_portal.models import (
    ORDER_STATUSES, PortalAccount, PortalActivityLog, PortalOrder, PortalOrderFile, PortalTicket,
    PortalTicketFile, PortalTicketMessage,
)
from app.utils.exceptions import ConflictError, InvalidInputError, NotFoundError

bp = Blueprint("client_portal", __name__, url_prefix="/api/client")

MIN_PASSWORD = 8
ACTION_LABELS = {
    "LOGIN": "ورود به حساب", "LOGIN_FAILED": "تلاش ناموفق برای ورود", "LOGOUT": "خروج از حساب",
    "PROFILE_UPDATE": "ویرایش پروفایل", "PASSWORD_CHANGE": "تغییر رمز عبور", "USERNAME_CHANGE": "تغییر نام کاربری",
    "AVATAR_UPDATE": "تغییر تصویر پروفایل", "ORDER_CREATE": "ثبت سفارش", "ORDER_PROFORMA_SIGNED": "بارگذاری پیش‌فاکتور امضاشده",
    "TICKET_CREATE": "ثبت تیکت", "TICKET_REPLY": "پاسخ به تیکت",
}


def _body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


# ── schemas ──────────────────────────────────────────────────────────
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class ProfileIn(BaseModel):
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=190)
    phone: str | None = Field(default=None, max_length=30)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = (v or "").strip()
        if v and ("@" not in v or " " in v):
            raise ValueError("Email is not valid.")
        return v or None


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=200)


class UsernameIn(BaseModel):
    new_username: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9_.\-]+$")


class CalcIn(BaseModel):
    product_id: int
    weight_kg: int = Field(gt=0, le=100_000_000)
    packaging_id: int
    payment_term_id: int
    delivery_method: str = "factory"


class OrderIn(CalcIn):
    customer_note: str | None = Field(default=None, max_length=2000)
    # the browser also sends names and its own computed amounts: accepted and IGNORED -- the server
    # recomputes everything from the price list.


class TicketIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = "other"
    priority: str = "medium"
    message: str = Field(min_length=1, max_length=10_000)

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v not in ("financial", "technical", "billing", "order", "product", "other"):
            raise ValueError("Unknown category.")
        return v

    @field_validator("priority")
    @classmethod
    def _prio(cls, v):
        if v not in ("low", "medium", "high", "critical"):
            raise ValueError("Unknown priority.")
        return v


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=10_000)


# ── serializers ──────────────────────────────────────────────────────
def account_dict(account: PortalAccount) -> dict:
    c = account.customer
    return {
        "id": account.id, "customer_id": account.customer_id, "username": account.username,
        "first_name": account.first_name, "last_name": account.last_name,
        "email": account.email, "phone": account.phone, "profile_image": account.profile_image,
        "company_name": customer_name(c),
        "address": c.head_office_address, "economic_code": c.economic_id,
        "office_address": c.head_office_address, "office_postal_code": c.head_office_postal_code,
        "office_phone": c.company_phone, "office_email": None,
        "factory_address": c.factory_address, "factory_postal_code": c.factory_postal_code,
        "factory_phone": None, "factory_email": None,
        "access_level": account.access_level, "abilities": sorted(auth.abilities(account)),
        "must_change_password": account.must_change_password,
    }


def order_dict(o: PortalOrder, detail: bool = False) -> dict:
    data = {
        "id": o.id, "order_number": o.order_number, "status": o.status, "product_name": o.product_name,
        "packaging_name": o.packaging_name, "weight_kg": o.weight_kg, "total_price": float(o.total_price or 0),
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }
    if detail:
        data.update({
            "payment_term_name": o.payment_term_name, "delivery_method": o.delivery_method,
            "price_per_kg": float(o.price_per_kg or 0), "price_breakdown": o.price_breakdown,
            "customer_note": o.customer_note,
            "driver_info": {
                "driver_name": o.driver_name, "driver_phone": o.driver_phone, "vehicle_plate": o.vehicle_plate,
                "vehicle_type": o.vehicle_type, "notes": o.driver_notes,
                "estimated_delivery_date": o.estimated_delivery_date.isoformat() if o.estimated_delivery_date else None,
            } if any((o.driver_name, o.driver_phone, o.vehicle_plate, o.vehicle_type, o.estimated_delivery_date)) else None,
            "files": [file_dict(f) for f in o.files],
        })
    return data


def file_dict(f: PortalOrderFile) -> dict:
    return {"id": f.id, "file_type": f.file_type, "original_name": f.original_name, "file_name": f.original_name,
            "file_size": f.size_bytes, "created_at": f.created_at.isoformat() if f.created_at else None}


def ticket_dict(t: PortalTicket, detail: bool = False) -> dict:
    data = {
        "id": t.id, "ticket_number": t.ticket_number, "title": t.title, "category": t.category,
        "priority": t.priority, "status": t.status, "message_count": len(t.messages),
        "message": t.messages[0].message if t.messages else "",
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }
    if detail:
        data["messages"] = [{
            "id": m.id, "sender_type": m.sender_type, "sender_name": m.sender_name, "message": m.message,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        } for m in t.messages]
        data["files"] = [{"id": f.id, "original_name": f.original_name, "size": f.size_bytes} for f in t.files]
    return data


def _order_or_404(order_id: int) -> PortalOrder:
    order = db.session.query(PortalOrder).filter_by(
        id=order_id, customer_id=g.portal_customer_id).filter(PortalOrder.deleted_at.is_(None)).first()
    if order is None:
        raise NotFoundError("Order not found.")
    return order


def _ticket_or_404(ticket_id: int) -> PortalTicket:
    ticket = db.session.query(PortalTicket).filter_by(
        id=ticket_id, customer_id=g.portal_customer_id).filter(PortalTicket.deleted_at.is_(None)).first()
    if ticket is None:
        raise NotFoundError("Ticket not found.")
    return ticket


# ── authentication ───────────────────────────────────────────────────
def _limit_login():
    import limits
    from limits.storage import MemoryStorage
    from limits.strategies import FixedWindowRateLimiter
    if not current_app.config.get("RATELIMIT_ENABLED", True):
        return True
    if "portal_login_limiter" not in current_app.extensions:
        current_app.extensions["portal_login_limiter"] = FixedWindowRateLimiter(MemoryStorage())
    item = limits.parse(current_app.config.get("LOGIN_RATE_LIMIT", "10 per minute"))
    return current_app.extensions["portal_login_limiter"].hit(item, "portal-login", request.remote_addr or "unknown")


@bp.post("/login")
def login():
    if not _limit_login():
        from app.utils.responses import error_response
        return error_response("RATE_LIMITED", "Too many login attempts. Try again later.", 429)
    payload = LoginIn.model_validate(_body())
    account, access, refresh = auth.login(payload.username, payload.password)
    user = account_dict(account)
    return ok(access_token=access, refresh_token=refresh, user=user)


@bp.post("/refresh")
def refresh():
    token = _body().get("refresh_token")
    account, access, new_refresh = auth.refresh(token if isinstance(token, str) else None)
    return ok(access_token=access, refresh_token=new_refresh)


@bp.post("/logout")
@auth.require_customer
def logout():
    token = _body().get("refresh_token")
    auth.logout(g.portal_account, token if isinstance(token, str) else None)
    return ok(message="Logged out.")


# ── profile ──────────────────────────────────────────────────────────
@bp.get("/profile")
@auth.require_customer
def get_profile():
    return ok(user=account_dict(g.portal_account))


# profile-screen field -> value currently held by the customer bank (company data is staff-managed)
def _company_values(account: PortalAccount) -> dict:
    c = account.customer
    return {
        "company_name": customer_name(c), "address": c.head_office_address, "economic_code": c.economic_id,
        "office_address": c.head_office_address, "office_postal_code": c.head_office_postal_code,
        "office_phone": c.company_phone, "office_email": None,
        "factory_address": c.factory_address, "factory_postal_code": c.factory_postal_code,
        "factory_phone": None, "factory_email": None,
    }


@bp.put("/profile")
@auth.require_customer
def update_profile():
    raw = _body()
    account = g.portal_account
    # Company data (name, addresses, economic code, ...) belongs to the customer bank and is edited by Polychem
    # staff only. The profile screen sends those fields back as well, so an UNCHANGED value is fine; a changed
    # one is refused with a clear message instead of being silently dropped.
    for key, current in _company_values(account).items():
        if key in raw and (str(raw[key] or "").strip() != str(current or "").strip()):
            raise InvalidInputError("اطلاعات شرکت فقط توسط پشتیبانی پلیکم قابل تغییر است. لطفاً از بخش تیکت درخواست خود را ثبت کنید.", key)
    payload = ProfileIn.model_validate({k: raw.get(k) for k in ("first_name", "last_name", "email", "phone") if k in raw})
    for key in payload.model_fields_set:
        setattr(account, key, getattr(payload, key))
    auth.log_activity(account, "PROFILE_UPDATE")
    db.session.commit()
    return ok(message="Profile updated.", user=account_dict(account))


@bp.post("/change-password")
@auth.require_customer
def change_password():
    payload = PasswordIn.model_validate(_body())
    account = g.portal_account
    if not auth.verify_password(payload.current_password, account.password_hash):
        raise InvalidInputError("The current password is not correct.", "current_password")
    auth.set_password(account, payload.new_password)
    auth.log_activity(account, "PASSWORD_CHANGE")
    db.session.commit()
    return ok(message="Password changed. Please sign in again.")


@bp.post("/change-username")
@auth.require_customer
def change_username():
    payload = UsernameIn.model_validate(_body())
    account = g.portal_account
    new = payload.new_username.strip().lower()
    clash = db.session.query(PortalAccount.id).filter(
        db.func.lower(PortalAccount.username) == new, PortalAccount.id != account.id,
        PortalAccount.deleted_at.is_(None)).first()
    if clash:
        raise ConflictError("This username is already taken.")
    account.username = new
    auth.log_activity(account, "USERNAME_CHANGE")
    db.session.commit()
    return ok(message="Username changed.", username=new)


@bp.post("/upload-profile-image")
@auth.require_customer
def upload_profile_image():
    stored, _name, _size = files.save_upload(request.files.get("profile_image") or request.files.get("file"),
                                             files.IMAGES, max_mb=5)
    account = g.portal_account
    old = account.profile_image
    account.profile_image = stored
    auth.log_activity(account, "AVATAR_UPDATE")
    db.session.commit()
    files.delete_stored(old)
    return ok(profile_image=stored, filepath=stored)


@bp.get("/activity-logs")
@auth.require_customer
def activity_logs():
    limit = min(max(request.args.get("limit", 10, type=int) or 10, 1), 100)
    rows = db.session.query(PortalActivityLog).filter_by(account_id=g.portal_account.id).order_by(
        PortalActivityLog.id.desc()).limit(limit).all()
    logs = [{"action": ACTION_LABELS.get(r.action, r.action), "time": jdt(r.created_at), "success": r.success,
             "status": "موفق" if r.success else "ناموفق", "ip_address": r.ip_address} for r in rows]
    return ok(logs=logs)


# ── price list ───────────────────────────────────────────────────────
@bp.get("/pricing/categories-tree")
@auth.require_customer(ability="prices")
def categories_tree():
    return ok(categories=pricing.category_tree())


@bp.get("/pricing/packaging-options")
@auth.require_customer(ability="prices")
def packaging_options():
    return ok(packaging=pricing.packaging_options())


@bp.get("/pricing/payment-options")
@auth.require_customer(ability="prices")
def payment_options():
    return ok(payment_terms=pricing.payment_options())


@bp.get("/pricing/delivery-options")
@auth.require_customer(ability="prices")
def delivery_options():
    return ok(options=pricing.delivery_options())


@bp.get("/pricing/products/<int:product_id>/weight-options")
@auth.require_customer(ability="prices")
def weight_options(product_id: int):
    return ok(**pricing.weight_options(product_id, g.portal_customer_id))


@bp.post("/pricing/calculate")
@auth.require_customer(ability="prices")
def calculate():
    p = CalcIn.model_validate(_body())
    r = pricing.calculate(g.portal_customer_id, p.product_id, p.weight_kg, p.packaging_id, p.payment_term_id,
                          p.delivery_method)
    return ok(price={k: r[k] for k in ("base_price", "packaging_cost", "delivery_cost", "payment_adjustment",
                                       "total_price", "price_per_kg", "has_special_price", "free_shipping")})


# ── orders ───────────────────────────────────────────────────────────
@bp.post("/orders/create")
@auth.require_customer(ability="orders")
def create_order():
    p = OrderIn.model_validate(_body())
    r = pricing.calculate(g.portal_customer_id, p.product_id, p.weight_kg, p.packaging_id, p.payment_term_id,
                          p.delivery_method)
    order = PortalOrder(
        order_number="TMP", customer_id=g.portal_customer_id, account_id=g.portal_account.id,
        product_id=r["product"].id, product_name=r["product"].name, packaging_name=r["packaging"].name,
        payment_term_name=r["payment"].name, delivery_method=p.delivery_method, weight_kg=p.weight_kg,
        price_per_kg=r["price_per_kg"], total_price=r["total_price"], customer_note=p.customer_note,
        price_breakdown={k: r[k] for k in ("base_price", "packaging_cost", "delivery_cost", "payment_adjustment",
                                           "total_price", "has_special_price", "free_shipping")},
    )
    db.session.add(order)
    db.session.flush()
    order.order_number = f"ORD-{datetime.utcnow():%y%m}-{order.id:05d}"
    auth.log_activity(g.portal_account, "ORDER_CREATE", detail=order.order_number)
    db.session.commit()
    return ok(201, data=order_dict(order, detail=True))


@bp.get("/orders/list")
@auth.require_customer(ability="orders")
def list_orders():
    q = db.session.query(PortalOrder).filter_by(customer_id=g.portal_customer_id).filter(PortalOrder.deleted_at.is_(None))
    status = request.args.get("status")
    if status and status != "all":
        if status not in ORDER_STATUSES:
            raise InvalidInputError("Unknown status.", "status")
        q = q.filter_by(status=status)
    return ok(data=[order_dict(o) for o in q.order_by(PortalOrder.id.desc()).limit(500).all()])


@bp.get("/orders/recent")
@auth.require_customer(ability="orders")
def recent_orders():
    limit = min(max(request.args.get("limit", 3, type=int) or 3, 1), 20)
    rows = db.session.query(PortalOrder).filter_by(customer_id=g.portal_customer_id).filter(
        PortalOrder.deleted_at.is_(None)).order_by(PortalOrder.id.desc()).limit(limit).all()
    return ok(data=[order_dict(o) for o in rows])


@bp.get("/orders/<int:order_id>")
@auth.require_customer(ability="orders")
def order_detail(order_id: int):
    return ok(data=order_dict(_order_or_404(order_id), detail=True))


@bp.post("/orders/<int:order_id>/upload-signed-proforma")
@auth.require_customer(ability="orders")
def upload_signed_proforma(order_id: int):
    order = _order_or_404(order_id)
    if order.status != "awaiting_proforma_approval":
        raise ConflictError("A signed proforma can only be uploaded while the order awaits proforma approval.")
    stored, name, size = files.save_upload(request.files.get("file"), files.DOCS)
    db.session.add(PortalOrderFile(order_id=order.id, file_type="proforma_signed", original_name=name,
                                   stored_name=stored, size_bytes=size, uploaded_by_account_id=g.portal_account.id))
    order.status = "awaiting_bill_issue"
    auth.log_activity(g.portal_account, "ORDER_PROFORMA_SIGNED", detail=order.order_number)
    db.session.commit()
    return ok(message="Signed proforma uploaded.", data=order_dict(order, detail=True))


@bp.get("/orders/download/<int:file_id>")
@auth.require_customer(ability="orders")
def download_order_file(file_id: int):
    row = db.session.query(PortalOrderFile).join(PortalOrder, PortalOrder.id == PortalOrderFile.order_id).filter(
        PortalOrderFile.id == file_id, PortalOrder.customer_id == g.portal_customer_id,
        PortalOrder.deleted_at.is_(None)).first()
    if row is None:
        raise NotFoundError("File not found.")
    return files.send_stored(row.stored_name, row.original_name)


# ── tickets ──────────────────────────────────────────────────────────
@bp.get("/tickets")
@auth.require_customer(ability="tickets")
def list_tickets():
    limit = min(max(request.args.get("limit", 100, type=int) or 100, 1), 200)
    rows = db.session.query(PortalTicket).filter_by(customer_id=g.portal_customer_id).filter(
        PortalTicket.deleted_at.is_(None)).order_by(PortalTicket.id.desc()).limit(limit).all()
    return ok(tickets=[ticket_dict(t) for t in rows])


@bp.post("/tickets")
@auth.require_customer(ability="tickets")
def create_ticket():
    p = TicketIn.model_validate(_body())
    account = g.portal_account
    ticket = PortalTicket(ticket_number="TMP", customer_id=g.portal_customer_id, account_id=account.id,
                          title=p.title.strip(), category=p.category, priority=p.priority, status="open")
    db.session.add(ticket)
    db.session.flush()
    ticket.ticket_number = f"TKT-{datetime.utcnow():%y%m}-{ticket.id:05d}"
    db.session.add(PortalTicketMessage(
        ticket_id=ticket.id, sender_type="client", sender_account_id=account.id,
        sender_name=person_name(account.first_name, account.last_name) or account.username, message=p.message.strip()))
    auth.log_activity(account, "TICKET_CREATE", detail=ticket.ticket_number)
    db.session.commit()
    return ok(201, ticket=ticket_dict(ticket, detail=True))


@bp.get("/tickets/<int:ticket_id>")
@auth.require_customer(ability="tickets")
def ticket_detail(ticket_id: int):
    return ok(ticket=ticket_dict(_ticket_or_404(ticket_id), detail=True))


@bp.post("/tickets/<int:ticket_id>/messages")
@auth.require_customer(ability="tickets")
def ticket_reply(ticket_id: int):
    ticket = _ticket_or_404(ticket_id)
    if ticket.status in ("closed", "resolved"):
        raise ConflictError("This ticket is closed.")
    p = MessageIn.model_validate(_body())
    account = g.portal_account
    db.session.add(PortalTicketMessage(
        ticket_id=ticket.id, sender_type="client", sender_account_id=account.id,
        sender_name=person_name(account.first_name, account.last_name) or account.username, message=p.message.strip()))
    ticket.status = "inprogress"
    auth.log_activity(account, "TICKET_REPLY", detail=ticket.ticket_number)
    db.session.commit()
    return ok(201, message="Message sent.")


@bp.post("/tickets/<int:ticket_id>/files")
@auth.require_customer(ability="tickets")
def ticket_upload(ticket_id: int):
    ticket = _ticket_or_404(ticket_id)
    stored, name, size = files.save_upload(request.files.get("file"), files.TICKET_TYPES)
    db.session.add(PortalTicketFile(ticket_id=ticket.id, original_name=name, stored_name=stored, size_bytes=size))
    db.session.commit()
    return ok(201, message="File uploaded.")


@bp.get("/tickets/files/<int:file_id>")
@auth.require_customer(ability="tickets")
def ticket_download(file_id: int):
    row = db.session.query(PortalTicketFile).join(PortalTicket, PortalTicket.id == PortalTicketFile.ticket_id).filter(
        PortalTicketFile.id == file_id, PortalTicket.customer_id == g.portal_customer_id,
        PortalTicket.deleted_at.is_(None)).first()
    if row is None:
        raise NotFoundError("File not found.")
    return files.send_stored(row.stored_name, row.original_name)


# ── avatars (public, random file names, images only) ────────────────
public_bp = Blueprint("client_portal_public", __name__, url_prefix="/api/public")


@public_bp.get("/uploads/profiles/<path:name>")
def avatar(name: str):
    return files.send_image(name)
