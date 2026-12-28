"""
Item-based purchase flow (flow_version = 2) -- warehouse -> procurement -> manager -> finance -> delivery.

Every goods line (`purchase_items`) carries its OWN status, supply place, quotations, manager decision, payment
and warehouse receipt; the request only groups them under one typed number and its status is DERIVED from them.

Who may do what (each check is `procurement.purchase.<action>`, GLOBAL, enforced here -- never only in the UI):
    warehouse  register a request, edit it after «استرداد جهت اصلاح», see every status, mark an item delivered,
               upload its receipt (no prices are shown to a user who only has this permission)
    procure    procurement cartable: request status, local / non-local, quotations, shipping, delivery, cancel an item
    manager    approve (choosing one quotation) or return each item
    finance    record the cash / cheque payment of each approved item, then hand the request back to procurement
    settings   requesting-unit / request-type lists and the allowed delivery time per priority
    read       view everything, KPIs, exports (no changes)

Item status:   PENDING -> INQUIRY -> AWAITING_APPROVAL -> IN_FINANCE -> PAID -> SHIPPING -> DELIVERED   (CANCELLED)
               a manager «return» sends an item AWAITING_APPROVAL -> INQUIRY
Local «receipt first»: AWAITING_APPROVAL -> AWAITING_RECEIPT -> (delivered + receipt) IN_FINANCE -> (paid) DELIVERED
Staged purchase:       one requested line is split into rows (split_group_id); each row runs the flow on its own
Request status (stored in purchase_requests.status):
    UNDER_REVIEW (set when registered) ⇄ SOURCING, RETURNED, VOID                          -- set by procurement
    REFERRED_FINANCE / FOLLOW_UP / PARTIAL_DELIVERY / COMPLETED                              -- computed from the items
Nothing recorded in an earlier stage is overwritten or deleted without the permission of that stage; every change
is written to `purchase_events` (user + time + item) and the important ones to the shared audit log.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import event, exists, func, select
from sqlalchemy.orm import selectinload

from app.core.audit_logs.services import write_audit_log
from app.core.users.models import User
from app.extensions import db
from app.modules.purchases import labels as L
from app.modules.purchases import notifications as purchase_notifications
from app.modules.purchases import services as S
from app.modules.purchases.flow_schemas import (
    ChangeDecisionIn, ChequeStatusIn, DeliveryIn, FinanceReturnIn, FlowItemIn, FlowRequestIn, ItemStatusIn, ManagerDecisionIn, OptionIn, PaymentIn,
    QuoteIn, SlaIn, StageIn, TransactionIn,
)
from app.modules.purchases.models import (
    ChequeStatus, ItemStatus, PayMethod, PurchaseChangeRequest, PayModel, PurchaseEvent, PurchaseFile, PurchaseItem, PurchaseItemPayment,
    PurchaseItemDelivery, PurchaseItemQuote, PurchasePaymentDelay, PurchaseSetting, PurchaseItemTransaction, PurchaseQuoteStage, StageTiming,
    PurchaseOption, PurchasePriority, PurchaseProduct, PurchaseRequest, PurchaseSla, PurchaseStatus, PurchaseSubject,
    ReviewStatus, SupplyPlace,
)
from app.modules.suppliers.models import Supplier
from app.utils.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.utils.jalali import format_jalali, tehran_today, to_tehran

from app.modules.purchases import finance as FIN
from app.modules.purchases import inquiry_report
from app.modules.purchases import reminders

IS = ItemStatus
PS = PurchaseStatus
MANUAL_STATUSES = (PS.UNDER_REVIEW, PS.SOURCING, PS.RETURNED, PS.VOID)
CLOSED_FLOW = (PS.COMPLETED, PS.VOID)
FINANCE_VISIBLE = (IS.IN_FINANCE, IS.PAID, IS.SHIPPING, IS.DELIVERED)
PROGRESSED = (IS.AWAITING_RECEIPT, *FINANCE_VISIBLE)                   # past the manager: procurement alone can no longer undo
QUOTE_EDITABLE = (IS.INQUIRY,)
DEFAULT_SLA = {"NORMAL": (14, "DAYS"), "URGENT": (7, "DAYS"), "EMERGENCY": (2, "DAYS")}
KINDS = {"UNIT": "واحد متقاضی", "REQUEST_TYPE": "نوع درخواست"}


# ── permissions / small helpers ──────────────────────────────────────
def _mine(actor: User) -> dict:
    return {a: S.can(actor, a) for a in ("read", "warehouse", "procure", "manager", "finance", "settings")}


def can_delete(actor: User) -> bool:
    """Admin, or anyone holding `procurement.purchase.delete`."""
    return S.can_delete_requests(actor)


def _money_visible(actor: User, item: PurchaseItem) -> bool:
    """Warehouse-only users never see prices; finance sees them for items that reached it."""
    m = _mine(actor)
    if m["read"] or m["procure"] or m["manager"]:
        return True
    return m["finance"] and item.item_status in FINANCE_VISIBLE


def _now() -> datetime:
    return S._now()


def _hours(delta: timedelta) -> float:
    return round(delta.total_seconds() / 3600, 1)


def _stamp(dt):
    if dt is None:
        return None
    local = to_tehran(dt)
    return f"{format_jalali(local.date())} {local:%H:%M}"


def _d(value):
    return value.isoformat() if value else None


def _j(value):
    return format_jalali(value) if value else None


def _ev(req: PurchaseRequest, actor: User, *, item: PurchaseItem | None = None, kind: str = "STATUS",
        from_status=None, to_status=None, note: str | None = None) -> None:
    db.session.add(PurchaseEvent(
        request_id=req.id, kind=kind, item_id=item.id if item is not None else None,
        from_status=getattr(from_status, "value", from_status), to_status=getattr(to_status, "value", to_status),
        note=note, user_id=actor.id, user_name=(actor.full_name or "")[:200] or None, created_at=_now()))
    # who needs to hear about this step (bell + push); see purchases/notifications.py
    purchase_notifications.on_event(req, actor, item=item, kind=kind, from_status=from_status, to_status=to_status, note=note)


def _audit(actor: User, req: PurchaseRequest, action: str, meta: dict | None, ip: str | None) -> None:
    S._audit(actor, req, action, meta, ip)


def _claim_file(actor: User, req: PurchaseRequest, file_id: str | None, field: str, label: str) -> PurchaseFile | None:
    """An uploaded file may be attached once, by the person who uploaded it (or to the same request)."""
    if not file_id:
        return None
    row = db.session.get(PurchaseFile, file_id)
    ok = row is not None and (row.request_id == req.id or (row.request_id is None and row.uploaded_by_user_id == actor.id))
    S._need(ok, f"فایل «{label}» معتبر نیست؛ آن را دوباره بارگذاری کنید.", field)
    row.request_id = req.id
    return row


# ── allowed delivery time (SLA) ──────────────────────────────────────
def sla_map() -> dict[str, tuple[int, str]]:
    out = dict(DEFAULT_SLA)
    for r in db.session.scalars(select(PurchaseSla)):
        out[r.priority] = (r.amount, r.unit)
    return out


def _delta(amount: int, unit: str) -> timedelta:
    return timedelta(hours=amount) if unit == "HOURS" else timedelta(days=amount)


def timing(req: PurchaseRequest, item: PurchaseItem, sla: dict, now: datetime) -> dict | None:
    """Base = the registration moment of the request, allowed time = the one of the ITEM's priority."""
    if item.item_status == IS.CANCELLED:
        return None
    base = req.submitted_at or req.created_at
    pr = (item.priority or PurchasePriority.NORMAL).value
    amount, unit = sla.get(pr, DEFAULT_SLA[pr])
    # once delivered the deadline it was judged against stays
    deadline = (item.delivery_deadline_at if item.delivered_at else None) or base + _delta(amount, unit)
    done = item.delivered_at
    end = done or now
    out = {"deadline": _stamp(deadline), "deadline_iso": deadline.isoformat(), "allowed": amount, "allowed_unit": unit,
           "elapsed_hours": _hours(end - base), "delivered": done is not None,
           "remaining_hours": None, "delay_hours": 0.0, "on_time": None, "overdue": False}
    if done is not None:
        out["on_time"] = done <= deadline
        out["delay_hours"] = _hours(max(done - deadline, timedelta(0)))
    else:
        out["remaining_hours"] = _hours(deadline - now)
        out["overdue"] = deadline < now
        out["delay_hours"] = _hours(max(now - deadline, timedelta(0)))
    return out


# ── delays (تأخیر مالی / تأخیر کلی) ───────────────────────────────────
@event.listens_for(PurchaseItem.item_status, "set", active_history=True)
def _finance_clock(item, value, old, _initiator):
    """Every way into and out of «در امور مالی» (approval, receipt upload, order switch, payment, cancel) passes here."""
    if value == IS.IN_FINANCE and old != IS.IN_FINANCE:
        if item.finance_entered_at and item.finance_left_at:          # an earlier visit: keep its duration
            spent = (item.finance_left_at - item.finance_entered_at).total_seconds()
            item.finance_prior_seconds = (item.finance_prior_seconds or 0) + max(int(spent), 0)
        item.finance_entered_at, item.finance_left_at = _naive(_now()), None
    elif old == IS.IN_FINANCE and value != IS.IN_FINANCE and item.finance_entered_at:
        item.finance_left_at = _naive(_now())


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def finance_delay(item: PurchaseItem, t: dict | None, now: datetime) -> dict | None:
    """Time spent in the finance stage, and how much of it lies after the delivery deadline."""
    if item.finance_entered_at is None:
        return None
    entered = item.finance_entered_at
    end = item.finance_left_at or _naive(now)
    spent = (item.finance_prior_seconds or 0) + max((end - entered).total_seconds(), 0)
    late = 0.0
    if t:
        deadline = _naive(datetime.fromisoformat(t["deadline_iso"]))
        late = max((end - max(entered, deadline)).total_seconds(), 0)
    return {"entered_at": _stamp(entered), "left_at": _stamp(item.finance_left_at),
            "active": item.item_status == IS.IN_FINANCE and item.finance_left_at is None,
            "elapsed_hours": round(spent / 3600, 1), "after_deadline_hours": round(late / 3600, 1)}


def _deadline_date(req: PurchaseRequest, it: PurchaseItem):
    return reminders.due_date_for(req, it, sla_map())


def _paid_on(p):
    """The real payment date: the day of the cash payment / the day the cheque was issued."""
    return p.paid_date or p.cheque_issue_date


def _require_reason(deadline, paid_on, reason: str | None) -> None:
    S._need(deadline is None or paid_on <= deadline or len((reason or "").strip()) >= 3,
            f"پرداخت پس از موعد تحویل کالا ({_j(deadline)}) است؛ «علت تأخیر در پرداخت» را بنویسید.", "delay_reason")


def _record_delay(actor: User, req: PurchaseRequest, it: PurchaseItem, deadline, paid_on, reason: str, tx_id: int | None) -> None:
    if deadline is None or paid_on <= deadline:
        return
    days = (paid_on - deadline).days
    db.session.add(PurchasePaymentDelay(
        request_id=req.id, item_id=it.id, transaction_id=tx_id, deadline_date=deadline, paid_date=paid_on, delay_days=days,
        reason=reason.strip(), user_id=actor.id, user_name=(actor.full_name or "")[:200] or None, created_at=_now()))
    _ev(req, actor, item=it, kind="ITEM", note=f"علت تأخیر در پرداخت ({days} روز پس از موعد تحویل): {reason.strip()}")


def _unexplained_late_payments(req: PurchaseRequest, it: PurchaseItem, deadline) -> list[tuple]:
    """(paid_on, transaction_id) of counting late payments that have no reason yet."""
    if deadline is None:
        return []
    paid = [(_paid_on(x), x.id) for x in it.transactions
            if x.cheque_status not in (ChequeStatus.BOUNCED, ChequeStatus.CANCELLED)]
    if it.payment is not None:
        paid.append((_paid_on(it.payment), None))
    known = {r.transaction_id for r in db.session.query(PurchasePaymentDelay).filter_by(request_id=req.id, item_id=it.id)}
    return [(d, tx) for d, tx in paid if d is not None and d > deadline and tx not in known]


def payment_delays(req: PurchaseRequest, it: PurchaseItem) -> list[dict]:
    rows = (db.session.query(PurchasePaymentDelay).filter_by(request_id=req.id, item_id=it.id)
            .order_by(PurchasePaymentDelay.id).all())
    return [{"id": r.id, "reason": r.reason, "delay_days": r.delay_days, "paid_date_jalali": _j(r.paid_date),
             "deadline_jalali": _j(r.deadline_date), "recorded_by_name": r.user_name, "recorded_at": _stamp(r.created_at)}
            for r in rows]


def delay_summary(items: list[dict]) -> dict:
    """The two independent indicators of a whole request (worst line of each)."""
    live = [i for i in items if i["status"] != IS.CANCELLED.value]
    fin = [i["finance_delay"] for i in live if i["finance_delay"]]
    pool = [f for f in fin if f["active"]] or fin
    return {
        "finance": None if not pool else {
            "active": any(f["active"] for f in pool),
            "elapsed_hours": max(f["elapsed_hours"] for f in pool),
            "after_deadline_hours": max(f["after_deadline_hours"] for f in pool)},
        "overall_hours": max((i["timing"]["delay_hours"] for i in live if i["timing"]), default=0),
    }


# ── VAT (ارزش افزوده) ───────────────────────────────────────────────
DEFAULT_VAT = Decimal(10)


def vat_rate() -> Decimal:
    row = db.session.get(PurchaseSetting, "vat_rate")
    return Decimal(row.value) if row is not None else DEFAULT_VAT


def save_vat_rate(actor: User, rate: Decimal, ip: str | None) -> float:
    """Applies to quotations saved from now on; earlier ones keep the rate they were saved with."""
    S.require(actor, "settings")
    before = vat_rate()
    row = db.session.get(PurchaseSetting, "vat_rate")
    if row is None:
        row = PurchaseSetting(key="vat_rate", value=str(rate))
        db.session.add(row)
    row.value, row.updated_by_name = str(rate), (actor.full_name or "")[:200] or None
    write_audit_log(user_id=actor.id, action="update_vat_rate", module=S.MODULE, entity_type="purchase_setting", entity_id=0,
                    metadata={"before": float(before), "after": float(rate)}, ip_address=ip)
    db.session.commit()
    return float(rate)


# ── loading ──────────────────────────────────────────────────────────
def _stmt():
    return select(PurchaseRequest).where(PurchaseRequest.deleted_at.is_(None), PurchaseRequest.flow_version == 2)


def _load(request_id: int) -> PurchaseRequest:
    req = db.session.scalars(
        _stmt().where(PurchaseRequest.id == request_id).options(
            selectinload(PurchaseRequest.items).selectinload(PurchaseItem.quotes).selectinload(PurchaseItemQuote.file),
            selectinload(PurchaseRequest.items).selectinload(PurchaseItem.quotes).selectinload(PurchaseItemQuote.stages),
            selectinload(PurchaseRequest.items).selectinload(PurchaseItem.transactions),
            selectinload(PurchaseRequest.items).selectinload(PurchaseItem.deliveries).selectinload(PurchaseItemDelivery.file),
            selectinload(PurchaseRequest.items).selectinload(PurchaseItem.payment),
            selectinload(PurchaseRequest.items).selectinload(PurchaseItem.receipt_file),
        )).first()
    if req is None:
        raise NotFoundError("درخواست خرید پیدا نشد.")
    return req


def _item(req: PurchaseRequest, item_id: int) -> PurchaseItem:
    for it in req.items:
        if it.id == item_id:
            return it
    raise NotFoundError("کالا در این درخواست پیدا نشد.")


def get_request(actor: User, request_id: int) -> PurchaseRequest:
    S.require_any(actor, S.READERS)
    req = _load(request_id)
    m = _mine(actor)
    if m["finance"] and not (m["read"] or m["warehouse"] or m["procure"] or m["manager"]):
        # finance only works on requests that reached it
        if not any(i.item_status in FINANCE_VISIBLE for i in req.items):
            raise NotFoundError("درخواست خرید پیدا نشد.")
    return req


# ── status derivation ────────────────────────────────────────────────
def derive_status(req: PurchaseRequest) -> PurchaseStatus:
    """The request status as computed from its items (only applied once a request left the manual stages)."""
    active = [i for i in req.items if i.item_status != IS.CANCELLED]
    if not active:
        return PS.VOID
    st = [i.item_status for i in active]
    if all(s == IS.DELIVERED for s in st):
        return PS.COMPLETED
    if any(s == IS.IN_FINANCE for s in st):
        return PS.REFERRED_FINANCE
    if any(s == IS.DELIVERED for s in st) or any((i.delivered_quantity or 0) > 0 for i in active):
        return PS.PARTIAL_DELIVERY
    if any(s in (IS.AWAITING_RECEIPT, IS.PAID, IS.SHIPPING) for s in st):
        return PS.FOLLOW_UP
    return PS.SOURCING


def recompute(req: PurchaseRequest, actor: User, ip: str | None) -> None:
    if req.status in (PS.UNDER_REVIEW, PS.RETURNED, PS.VOID, PS.COMPLETED):
        if not (req.status == PS.UNDER_REVIEW and any(i.item_status in PROGRESSED for i in req.items)):
            return
    new = derive_status(req)
    if new == req.status:
        return
    old = req.status
    req.status = new
    if new == PS.COMPLETED:
        req.completed_at = _now()
    _ev(req, actor, from_status=old, to_status=new, note="محاسبهٔ خودکار از وضعیت اقلام")
    _audit(actor, req, "status_change", {"from": old.value, "to": new.value, "auto": True}, ip)


# ── pick lists ───────────────────────────────────────────────────────
def option_labels(kind: str, *, only_active: bool = True) -> list[str]:
    stmt = select(PurchaseOption.label).where(PurchaseOption.kind == kind)
    if only_active:
        stmt = stmt.where(PurchaseOption.is_active.is_(True))
    return list(db.session.scalars(stmt.order_by(PurchaseOption.sort_order, PurchaseOption.label)))


def meta(actor: User) -> dict:
    S.require_any(actor, S.READERS)
    sla = sla_map()
    return {
        "units": option_labels("UNIT"), "request_types": option_labels("REQUEST_TYPE"),
        "categories": [{"id": c.id, "name": c.name} for c in S.main_categories()],
        "request_statuses": [{"value": k, "label": v} for k, v in L.FLOW_STATUS.items()],
        "item_statuses": [{"value": k, "label": v} for k, v in L.ITEM_STATUS.items()],
        "priorities": [{"value": k, "label": v} for k, v in L.FLOW_PRIORITY.items()],
        "supply_places": [{"value": k, "label": v} for k, v in L.SUPPLY_PLACE.items()],
        "subjects": [{"value": k, "label": v} for k, v in L.SUBJECT.items()],
        "pay_methods": [{"value": k, "label": v} for k, v in L.PAY_METHOD.items()],
        "sla": [{"priority": k, "label": L.FLOW_PRIORITY[k], "amount": a, "unit": u} for k, (a, u) in sla.items()],
        "my_permissions": {**_mine(actor), "manage_catalog": S.can(actor, "manage_catalog"), "delete": can_delete(actor)},
        "today": tehran_today().isoformat(),
        "vat_rate": float(vat_rate()),
        "currency": "IRR",
    }


def list_options(actor: User, kind: str | None) -> list[dict]:
    S.require_any(actor, ("settings",))
    stmt = select(PurchaseOption)
    if kind:
        stmt = stmt.where(PurchaseOption.kind == kind)
    rows = db.session.scalars(stmt.order_by(PurchaseOption.kind, PurchaseOption.sort_order, PurchaseOption.label)).all()
    used_units = dict(db.session.execute(select(PurchaseRequest.requester_unit, func.count()).where(
        PurchaseRequest.flow_version == 2).group_by(PurchaseRequest.requester_unit)).all())
    used_types = dict(db.session.execute(select(PurchaseItem.request_type, func.count()).where(
        PurchaseItem.request_type.is_not(None)).group_by(PurchaseItem.request_type)).all())
    return [{"id": r.id, "kind": r.kind, "label": r.label, "sort_order": r.sort_order, "is_active": r.is_active,
             "used_count": (used_units if r.kind == "UNIT" else used_types).get(r.label, 0)} for r in rows]


def _option_dict(r: PurchaseOption) -> dict:
    return {"id": r.id, "kind": r.kind, "label": r.label, "sort_order": r.sort_order, "is_active": r.is_active}


def create_option(actor: User, body: OptionIn, ip: str | None) -> dict:
    S.require(actor, "settings")
    S._need(body.kind in KINDS, "نوع فهرست معتبر نیست.", "kind")
    label = " ".join((body.label or "").split())
    S._need(label, "عنوان را وارد کنید.", "label")
    if db.session.scalar(select(PurchaseOption.id).where(PurchaseOption.kind == body.kind,
                                                         func.lower(PurchaseOption.label) == label.lower())):
        raise InvalidInputError("این گزینه قبلاً در فهرست وجود دارد.", "label")
    order = (db.session.scalar(select(func.max(PurchaseOption.sort_order)).where(PurchaseOption.kind == body.kind)) or 0) + 1
    row = PurchaseOption(kind=body.kind, label=label, sort_order=body.sort_order if body.sort_order is not None else order,
                         is_active=True if body.is_active is None else body.is_active)
    db.session.add(row)
    db.session.flush()
    write_audit_log(user_id=actor.id, action="create", module=S.MODULE, entity_type="purchase_option", entity_id=row.id,
                    metadata={"kind": row.kind, "label": label}, ip_address=ip)
    db.session.commit()
    return _option_dict(row)


def update_option(actor: User, option_id: int, body: OptionIn, ip: str | None) -> dict:
    S.require(actor, "settings")
    row = db.session.get(PurchaseOption, option_id)
    if row is None:
        raise NotFoundError("گزینه پیدا نشد.")
    before = _option_dict(row)
    data = body.model_dump(exclude_unset=True, exclude={"kind"})
    if "label" in data:
        label = " ".join((data["label"] or "").split())
        S._need(label, "عنوان را وارد کنید.", "label")
        clash = db.session.scalar(select(PurchaseOption.id).where(
            PurchaseOption.kind == row.kind, func.lower(PurchaseOption.label) == label.lower(), PurchaseOption.id != row.id))
        if clash:
            raise InvalidInputError("این گزینه قبلاً در فهرست وجود دارد.", "label")
        row.label = label   # old requests keep the text they were registered with
    if data.get("sort_order") is not None:
        row.sort_order = data["sort_order"]
    if data.get("is_active") is not None:
        row.is_active = data["is_active"]
    write_audit_log(user_id=actor.id, action="update", module=S.MODULE, entity_type="purchase_option", entity_id=row.id,
                    metadata={"before": before, "after": _option_dict(row)}, ip_address=ip)
    db.session.commit()
    return _option_dict(row)


def delete_option(actor: User, option_id: int, ip: str | None) -> None:
    S.require(actor, "settings")
    row = db.session.get(PurchaseOption, option_id)
    if row is None:
        raise NotFoundError("گزینه پیدا نشد.")
    used = (db.session.scalar(select(func.count()).select_from(PurchaseRequest).where(
        PurchaseRequest.flow_version == 2, PurchaseRequest.requester_unit == row.label)) if row.kind == "UNIT" else
        db.session.scalar(select(func.count()).select_from(PurchaseItem).where(PurchaseItem.request_type == row.label)))
    if used:
        raise ConflictError("این گزینه در درخواست‌ها استفاده شده است؛ به‌جای حذف، آن را غیرفعال کنید.")
    write_audit_log(user_id=actor.id, action="delete", module=S.MODULE, entity_type="purchase_option", entity_id=row.id,
                    metadata=_option_dict(row), ip_address=ip)
    db.session.delete(row)
    db.session.commit()


def save_sla(actor: User, body: SlaIn, ip: str | None) -> list[dict]:
    S.require(actor, "settings")
    seen = set()
    for r in body.rows:
        S._need(r.priority.value not in seen, "هر اولویت فقط یک بار قابل تنظیم است.", "rows")
        seen.add(r.priority.value)
        if r.unit == "HOURS":
            S._need(r.amount <= 24 * 365, "حداکثر زمان مجاز یک سال است.", "rows")
    existing = {r.priority: r for r in db.session.scalars(select(PurchaseSla))}
    before = {k: [v.amount, v.unit] for k, v in existing.items()}
    for r in body.rows:
        row = existing.get(r.priority.value)
        if row is None:
            row = PurchaseSla(priority=r.priority.value, amount=r.amount, unit=r.unit)
            db.session.add(row)
        else:
            row.amount, row.unit = r.amount, r.unit
        row.updated_by_name = (actor.full_name or "")[:200] or None
    write_audit_log(user_id=actor.id, action="update_sla", module=S.MODULE, entity_type="purchase_sla", entity_id=0,
                    metadata={"before": before, "after": {r.priority.value: [r.amount, r.unit] for r in body.rows}}, ip_address=ip)
    db.session.commit()
    return [{"priority": k, "label": L.FLOW_PRIORITY[k], "amount": a, "unit": u} for k, (a, u) in sla_map().items()]


# ── register / edit a request (warehouse) ────────────────────────────
def _check_unit(value: str | None) -> str:
    unit = " ".join((value or "").split())
    S._need(unit, "واحد متقاضی را انتخاب کنید.", "requester_unit")
    S._need(unit in option_labels("UNIT"), "واحد متقاضی باید از فهرست انتخاب شود.", "requester_unit")
    return unit


def _item_values(d: FlowItemIn, idx: int, old: PurchaseItem | None) -> dict:
    """Validated column values of one line. Name / group / unit come from the catalog product."""
    f = f"items.{idx}"
    product = None
    if d.product_id is not None:
        product = db.session.get(PurchaseProduct, d.product_id)
        S._need(product is not None and (product.is_active or (old is not None and old.product_id == product.id)),
                "کالا را از فهرست کالاها انتخاب کنید.", f"{f}.product_id")
    elif old is not None and old.product_id is not None:
        product = db.session.get(PurchaseProduct, old.product_id)
    S._need(product is not None or old is not None, "کالا را از فهرست کالاها انتخاب کنید.", f"{f}.product_id")

    cats = {c.id: c.name for c in S.main_categories()}
    # an unchanged line keeps what was recorded: the catalog product may have lost its group / unit since, or the
    # group may have been deactivated, and the edit form does not send them back
    same = old if old is not None and d.product_id in (None, old.product_id) else None
    category_name = None
    if product is not None and product.category_id in cats:
        category_id = product.category_id
    else:
        category_id = d.category_id
        if same is not None and category_id in (None, same.category_id) and same.category_id is not None:
            category_id, category_name = same.category_id, same.category_name
    category_name = cats.get(category_id) or category_name
    label = product.name if product is not None else old.name
    S._need(category_name, f"گروه کالایی «{label}» (کالای ردیف {idx + 1}) را انتخاب کنید.", f"{f}.category_id")

    unit = (product.unit if product is not None and product.unit else None) or " ".join((d.unit or "").split()) \
        or (same.unit if same is not None else None)
    S._need(unit, "واحد اندازه‌گیری را وارد کنید.", f"{f}.unit")
    S._need(len(unit) <= 40, "واحد اندازه‌گیری حداکثر ۴۰ نویسه است.", f"{f}.unit")

    S._need(d.quantity is not None, "مقدار درخواستی را وارد کنید.", f"{f}.quantity")
    S._need(d.current_stock is not None, "موجودی فعلی انبار را وارد کنید.", f"{f}.current_stock")
    types = option_labels("REQUEST_TYPE")
    S._need(d.request_type and (d.request_type in types or (old is not None and old.request_type == d.request_type)),
            "نوع درخواست را از فهرست انتخاب کنید.", f"{f}.request_type")
    S._need(d.purchase_subject is not None, "موضوع خرید را (دارایی یا عمومی) انتخاب کنید.", f"{f}.purchase_subject")
    S._need(d.priority is not None, "اولویت خرید را انتخاب کنید.", f"{f}.priority")
    return {
        "product": product, "category_id": category_id, "category_name": category_name, "unit": unit,
        "quantity": d.quantity, "current_stock": d.current_stock, "reorder_point": d.reorder_point,
        "request_type": d.request_type, "purchase_subject": PurchaseSubject(d.purchase_subject), "priority": d.priority,
    }


def _apply_item(item: PurchaseItem, v: dict) -> None:
    p = v["product"]
    if p is not None:
        item.product_id, item.product_code, item.name = p.id, p.code, p.name
    item.category_id, item.category_name, item.unit = v["category_id"], v["category_name"], v["unit"]
    item.quantity, item.current_stock, item.reorder_point = v["quantity"], v["current_stock"], v["reorder_point"]
    item.request_type, item.purchase_subject, item.priority = v["request_type"], v["purchase_subject"], v["priority"]


def _check_head(body: FlowRequestIn) -> tuple[str, str, date]:
    unit = _check_unit(body.requester_unit)
    S._need(body.requester_name, "نام درخواست‌کننده را وارد کنید.", "requester_name")
    need = S._date(body.required_date, "required_date", label="تاریخ نیاز")
    S._need(need is not None, "تاریخ نیاز را وارد کنید.", "required_date")
    S._need(need >= tehran_today(), "تاریخ نیاز نمی‌تواند پیش از امروز باشد.", "required_date")
    return unit, body.requester_name, need


def _check_request_date(body: FlowRequestIn, need: date) -> date:
    """«تاریخ درخواست»: typed by the warehouse (the paper request may be older than its entry into the system).
    Defaults to today; never in the future, never after the needed date, and not older than a year. It is a
    business date only -- the SLA clock and `created_at` keep using the real registration time."""
    d = S._date(body.request_date, "request_date", label="تاریخ درخواست") or tehran_today()
    S._need(d <= tehran_today(), "تاریخ درخواست نمی‌تواند در آینده باشد.", "request_date")
    S._need(d <= need, "تاریخ درخواست نمی‌تواند بعد از تاریخ نیاز باشد.", "request_date")
    S._need((tehran_today() - d).days <= 365, "تاریخ درخواست بیش از یک سال قبل است؛ تاریخ را بررسی کنید.", "request_date")
    return d


def create_request(actor: User, body: FlowRequestIn, ip: str | None = None) -> PurchaseRequest:
    S.require(actor, "warehouse")
    no = S._clean_request_no(body.request_no)
    S._check_request_no_free(no, None)
    unit, name, need = _check_head(body)
    req_date = _check_request_date(body, need)
    S._need(body.items, "حداقل یک کالا به درخواست اضافه کنید.", "items")
    values = [_item_values(d, i, None) for i, d in enumerate(body.items)]
    now = _now()
    req = PurchaseRequest(
        request_no=no, status=PS.UNDER_REVIEW, flow_version=2, request_date=req_date, submitted_at=now,
        requester_unit=unit, requester_name=name, required_date=need, current_step=1,
        review_status=ReviewStatus.PENDING_REVIEW, created_by_user_id=actor.id, updated_by_user_id=actor.id)
    db.session.add(req)
    db.session.flush()
    for pos, v in enumerate(values, start=1):
        item = PurchaseItem(request_id=req.id, position=pos, item_status=IS.PENDING)
        _apply_item(item, v)
        db.session.add(item)
    db.session.flush()
    _ev(req, actor, to_status=PS.UNDER_REVIEW, note="ثبت نهایی درخواست و ارجاع به کارتابل تدارکات")
    _audit(actor, req, "create", {"unit": unit, "items": len(values)}, ip)
    db.session.commit()
    return _load(req.id)


def delete_request(actor: User, request_id: int, ip: str | None = None) -> None:
    """Soft-delete a flow request (any status). Admin or `procurement.purchase.delete` only; audited."""
    if not can_delete(actor):
        raise S.PermissionDeniedError("permission_denied", "Missing permission 'procurement.purchase.delete' for this action.")
    req = _load(request_id)
    req.deleted_at = _now()
    _audit(actor, req, "delete", {"status": req.status.value, "flow": 2}, ip)
    db.session.commit()


def update_request(actor: User, request_id: int, body: FlowRequestIn, ip: str | None = None) -> PurchaseRequest:
    """Only after procurement sent the request back («استرداد جهت اصلاح»); saving hands it back for review."""
    S.require(actor, "warehouse")
    req = _load(request_id)
    if req.status != PS.RETURNED:
        raise ConflictError("درخواست فقط پس از «استرداد جهت اصلاح» قابل ویرایش است.")
    if body.request_no is not None and " ".join(body.request_no.split()) != req.request_no:
        no = S._clean_request_no(body.request_no)
        S._check_request_no_free(no, req.id)
        req.request_no = no
    unit, name, need = _check_head(body)
    S._need(body.items, "حداقل یک کالا به درخواست اضافه کنید.", "items")
    existing = {i.id: i for i in req.items}
    keep = {d.id for d in body.items if d.id is not None}
    for iid, it in existing.items():
        if iid in keep:
            continue
        if it.quotes or it.item_status not in (IS.PENDING, IS.INQUIRY):
            raise ConflictError(f"کالای «{it.name}» دارای استعلام یا سابقهٔ بعدی است و حذف نمی‌شود.")
        db.session.delete(it)
    pos = 0
    for idx, d in enumerate(body.items):
        old = existing.get(d.id) if d.id is not None else None
        S._need(d.id is None or old is not None, "کالا در این درخواست پیدا نشد.", f"items.{idx}.id")
        if old is not None and (old.item_status == IS.CANCELLED or old.item_status in PROGRESSED):
            pos += 1          # a cancelled line (or one past the manager) is kept exactly as recorded
            old.position = pos
            continue
        if old is not None and old.quotes and d.product_id not in (None, old.product_id):
            raise ConflictError(f"کالای «{old.name}» استعلام دارد؛ نام کالا قابل تغییر نیست.")
        if old is not None and old.split_group_id and d.product_id not in (None, old.product_id):
            raise ConflictError(f"کالای «{old.name}» خرید مرحله‌ای دارد؛ نام کالا قابل تغییر نیست.")
        v = _item_values(d, idx, old)
        pos += 1
        if old is None:
            item = PurchaseItem(request_id=req.id, position=pos, item_status=IS.PENDING)
            db.session.add(item)
        else:
            item = old
            item.position = pos
            if item.item_status == IS.AWAITING_APPROVAL:   # data changed under the manager's eyes: decide again
                item.item_status = IS.INQUIRY
        _apply_item(item, v)
    req.requester_unit, req.requester_name, req.required_date = unit, name, need
    req.request_date = _check_request_date(body, need)
    req.updated_by_user_id = actor.id
    req.status_note = None
    req.status = PS.UNDER_REVIEW
    db.session.flush()
    _ev(req, actor, from_status=PS.RETURNED, to_status=PS.UNDER_REVIEW, note="اصلاح و ارسال مجدد توسط انبار")
    _audit(actor, req, "resubmit", {"items": len(body.items)}, ip)
    db.session.commit()
    return _load(req.id)


# ── procurement: request status, supply place ────────────────────────
def set_status(actor: User, request_id: int, status: str, note: str | None, ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    target = PS(status)
    if req.status in CLOSED_FLOW:
        raise ConflictError("این درخواست بسته شده است.")
    if any(i.item_status in PROGRESSED for i in req.items):
        raise ConflictError("پس از ارجاع کالاها به مالی، وضعیت کلی خودکار محاسبه می‌شود؛ برای هر کالا جداگانه اقدام کنید.")
    if target == req.status:
        return req
    if target in (PS.RETURNED, PS.VOID):
        S._need(note and note.strip(), "دلیل را بنویسید.", "note")
    old = req.status
    req.status = target
    req.status_note = note if target in (PS.RETURNED, PS.VOID) else None
    req.updated_by_user_id = actor.id
    if target == PS.SOURCING:
        for it in req.items:
            if it.item_status == IS.PENDING:
                it.item_status = IS.INQUIRY
                _ev(req, actor, item=it, kind="ITEM", from_status=IS.PENDING, to_status=IS.INQUIRY)
    elif target == PS.VOID:
        for it in req.items:
            if it.item_status != IS.CANCELLED:
                prev = it.item_status
                it.item_status, it.status_note = IS.CANCELLED, note
                _ev(req, actor, item=it, kind="ITEM", from_status=prev, to_status=IS.CANCELLED, note=note)
    _ev(req, actor, from_status=old, to_status=target, note=note)
    _audit(actor, req, "status_change", {"from": old.value, "to": target.value, "note": note}, ip)
    db.session.commit()
    return _load(req.id)


def _can_reorder(req: PurchaseRequest, it: PurchaseItem) -> bool:
    """May the order «receipt <-> finance» of this line still be changed?"""
    if it.item_status in (IS.PENDING, IS.INQUIRY, IS.AWAITING_APPROVAL):
        return True
    if it.item_status == IS.IN_FINANCE:                        # waiting for finance, nothing paid or delivered yet
        return it.delivered_at is None and not FIN.has_money(it) and not (it.delivered_quantity or 0)
    return it.item_status == IS.AWAITING_RECEIPT and not (it.delivered_quantity or 0)


def set_supply_place(actor: User, request_id: int, item_id: int, place: str, ip: str | None,
                     receipt_first: bool | None = None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    it = _item(req, item_id)
    if it.item_status in (IS.DELIVERED, IS.CANCELLED) or req.status in CLOSED_FLOW:
        raise ConflictError("برای این کالا دیگر نمی‌توان محل تامین را تغییر داد.")
    old = it.supply_place.value if it.supply_place else None
    first = place == "LOCAL" and (it.receipt_first if receipt_first is None else receipt_first)
    if first != it.receipt_first:
        if not _can_reorder(req, it):
            raise ConflictError("برای این کالا پرداخت یا تحویل ثبت شده است و ترتیب مراحل قابل تغییر نیست.")
        prev = it.item_status
        it.receipt_first = first
        if first and prev == IS.IN_FINANCE:
            it.item_status = IS.AWAITING_RECEIPT
        elif not first and prev == IS.AWAITING_RECEIPT:
            it.item_status = IS.IN_FINANCE
        _ev(req, actor, item=it, kind="ITEM",
            from_status=prev if prev != it.item_status else None,
            to_status=it.item_status if prev != it.item_status else None,
            note="ترتیب مراحل: رسید انبار ← امور مالی" if first else "ترتیب مراحل: امور مالی ← رسید انبار")
        _audit(actor, req, "flow_order", {"item_id": it.id, "receipt_first": first}, ip)
    it.supply_place = SupplyPlace(place)
    if old != place:
        _ev(req, actor, item=it, kind="ITEM", note=f"محل تامین: {L.SUPPLY_PLACE[place]}")
        _audit(actor, req, "supply_place", {"item_id": it.id, "from": old, "to": place}, ip)
    recompute(req, actor, ip)
    db.session.commit()
    return _load(req.id)


# ── staged purchase (خرید مرحله‌ای) ─────────────────────────────────────
STAGEABLE = (IS.PENDING, IS.INQUIRY)


def _group(req: PurchaseRequest, it: PurchaseItem) -> list[PurchaseItem]:
    if not it.split_group_id:
        return [it]
    return [x for x in req.items if x.split_group_id == it.split_group_id]


def _open_remainder(req: PurchaseRequest, it: PurchaseItem) -> PurchaseItem | None:
    """The not-yet-allocated row of the same line (other than `it`)."""
    return next((x for x in _group(req, it) if x is not it and x.stage_open and x.item_status in STAGEABLE), None)


def _rescale_quotes(it: PurchaseItem) -> None:
    """The quantity of a line changed: keep every quotation's payment plan adding up to its new total
    (same proportions; the last stage absorbs rounding)."""
    for q in it.quotes:
        if not q.stages:
            continue
        total = FIN.quote_amounts(q, it.quantity)[2]
        before = sum(S._dec(s.amount) for s in q.stages)
        left = total
        for n, st in enumerate(q.stages, 1):
            amount = left if n == len(q.stages) else (S._dec(st.amount) * total / before).quantize(Decimal(1))
            st.amount = amount
            left -= amount


def _add_remainder(req: PurchaseRequest, src: PurchaseItem, quantity, status: ItemStatus) -> PurchaseItem:
    copied = ("category_id", "category_name", "product_id", "product_code", "name", "specs", "brand_model", "unit",
              "current_stock", "reorder_point", "request_type", "purchase_subject", "priority", "supply_place",
              "receipt_first", "responsible_user_id", "split_group_id")
    row = PurchaseItem(**{k: getattr(src, k) for k in copied}, quantity=quantity, item_status=status, stage_open=True,
                       stage_returned=False, stage_no=max((x.stage_no or 1) for x in _group(req, src)) + 1,
                       position=max(x.position for x in req.items) + 1)
    req.items.append(row)
    return row


def set_stage_quantity(actor: User, request_id: int, item_id: int, quantity, ip: str | None) -> PurchaseRequest:
    """«حجم خرید در این مرحله»: this row buys `quantity`; whatever is left of the line waits in its own row."""
    S.require(actor, "procure")
    req = _load(request_id)
    db.session.refresh(req, with_for_update=True)   # two users splitting at once cannot exceed the request
    it = _item(req, item_id)
    db.session.refresh(it, with_for_update=True)
    if req.status in CLOSED_FLOW or req.status == PS.RETURNED:
        raise ConflictError("این درخواست در وضعیتی است که حجم خرید آن قابل تغییر نیست.")
    if it.item_status not in STAGEABLE:
        raise ConflictError("حجم خرید هر مرحله فقط پیش از ارسال برای مدیر قابل تعیین است.")
    qty = S._dec(quantity)
    rest = _open_remainder(req, it)
    available = S._dec(it.quantity) + (S._dec(rest.quantity) if rest is not None else 0)
    S._need(qty is not None and qty > 0, "حجم خرید این مرحله را وارد کنید.", "quantity")
    S._need(qty <= available, f"حجم این مرحله از مقدار باقی‌ماندهٔ درخواست ({S.num(available)} {it.unit}) بیشتر است.", "quantity")
    if qty == S._dec(it.quantity):
        return req
    remainder = available - qty
    if not it.split_group_id:
        it.split_group_id, it.stage_no = it.id, 1
    it.quantity, it.stage_open = qty, False
    _rescale_quotes(it)
    if rest is None:
        if remainder > 0:
            _add_remainder(req, it, remainder, it.item_status)
    elif remainder > 0:
        rest.quantity = remainder
        _rescale_quotes(rest)
    else:
        if rest.quotes:
            raise ConflictError("برای مقدار باقی‌مانده استعلام ثبت شده است؛ ابتدا آن استعلام را حذف کنید.")
        req.items.remove(rest)
    db.session.flush()
    _ev(req, actor, item=it, kind="ITEM",
        note=f"خرید مرحله‌ای — حجم مرحلهٔ {it.stage_no}: {S.num(qty)} {it.unit}، باقی‌مانده: {S.num(remainder)} {it.unit}")
    _audit(actor, req, "stage_quantity", {"item_id": it.id, "quantity": S.num(qty), "remainder": S.num(remainder)}, ip)
    inquiry_report.snapshot(req, actor, "تغییر حجم خرید مرحله")
    db.session.commit()
    return _load(req.id)


def _return_to_remainder(req: PurchaseRequest, it: PurchaseItem, previous: ItemStatus) -> None:
    """A cancelled stage gives its quantity back to the line, so it can be bought in a later stage."""
    if not it.split_group_id or it.stage_open:      # cancelling the remainder itself = «do not buy the rest»
        return
    rest = _open_remainder(req, it)
    if rest is None:
        _add_remainder(req, it, it.quantity, IS.PENDING if previous == IS.PENDING else IS.INQUIRY)
    else:
        rest.quantity = S._dec(rest.quantity) + S._dec(it.quantity)
        _rescale_quotes(rest)
    it.stage_returned = True
    db.session.flush()


def stage_info(req: PurchaseRequest, it: PurchaseItem) -> dict | None:
    if not it.split_group_id:
        return None
    rows = _group(req, it)

    def total(sel):
        return sum((S._dec(x.quantity) for x in rows if sel(x)), Decimal(0))

    requested = total(lambda x: not x.stage_returned)
    bought = total(lambda x: x.item_status in PROGRESSED)
    dropped = total(lambda x: x.item_status == IS.CANCELLED and not x.stage_returned)
    return {
        "group_id": it.split_group_id, "stage_no": it.stage_no, "is_remainder": it.stage_open,
        "requested_quantity": S.num(requested),
        "purchased_before": S.num(total(lambda x: (x.stage_no or 0) < (it.stage_no or 0) and x.item_status in PROGRESSED)),
        "purchased_total": S.num(bought),
        "remaining_quantity": S.num(requested - bought - dropped),
    }


# ── procurement: quotations of ONE item ──────────────────────────────
def _editable_quotes(req: PurchaseRequest, it: PurchaseItem) -> None:
    if req.status in CLOSED_FLOW or req.status in (PS.RETURNED,):
        raise ConflictError("این درخواست در وضعیتی است که استعلام آن قابل ثبت نیست.")
    if it.item_status not in QUOTE_EDITABLE:
        raise ConflictError("استعلام فقط در مرحلهٔ «در حال استعلام و تامین» ثبت یا ویرایش می‌شود؛ پس از ارسال برای مدیر قفل است.")


def _plan_from_body(it: PurchaseItem, body: QuoteIn, rate: Decimal | None):
    """Validate the payment model + stages of a quotation. Old clients that only send `payment_method` keep
    working: it maps to FULL_CASH / CHEQUE with no saved stages (the plan is derived from the method)."""
    if body.payment_model is None:
        return (PayModel.FULL_CASH if body.payment_method == "CASH" else PayModel.CHEQUE), []
    model = PayModel(body.payment_model)
    total = FIN.quote_amounts(PurchaseItemQuote(unit_price=body.unit_price, vat_rate=rate), it.quantity)[2]
    stages = list(body.stages or [])
    if model == PayModel.FULL_CASH:
        stages = [StageIn(kind="CASH", timing="BEFORE_DELIVERY", amount=total)]
    elif model == PayModel.CHEQUE and not stages:
        stages = [StageIn(kind="CHEQUE", timing="BEFORE_DELIVERY", amount=total)]
    else:
        S._need(stages, "مراحل پرداخت را مشخص کنید.", "stages")
    if model == PayModel.STAGED:
        S._need(len(stages) >= 2, "در پرداخت مرحله‌ای حداقل دو مرحله تعریف کنید (مثلاً پیش‌پرداخت و تسویه).", "stages")
    if model == PayModel.CASH_CHEQUE:
        S._need({s.kind for s in stages} == {"CASH", "CHEQUE"}, "برای پرداخت نقدی و چکی، هم مرحلهٔ نقدی و هم مرحلهٔ چکی لازم است.", "stages")
    if model == PayModel.CHEQUE:
        S._need(all(s.kind == "CHEQUE" for s in stages), "در پرداخت چکی همهٔ مراحل باید چکی باشند.", "stages")
    if model == PayModel.FULL_CASH:
        S._need(all(s.kind == "CASH" for s in stages), "در پرداخت کامل نقدی همهٔ مراحل باید نقدی باشند.", "stages")
    S._need(sum(S._dec(s.amount) for s in stages) == total,
            f"جمع مبلغ مراحل ({S.num(sum(S._dec(s.amount) for s in stages)):,}) باید با مبلغ کل کالا ({S.num(total):,} ریال) برابر باشد.", "stages")
    return model, stages


def model_method(model: PayModel, stages, body: QuoteIn) -> PayMethod:
    """The single legacy `payment_method` column: the first stage's kind (so old reports keep a value)."""
    if body.payment_model is None:
        return PayMethod(body.payment_method)
    return PayMethod(stages[0].kind)


def save_quote(actor: User, request_id: int, item_id: int, body: QuoteIn, ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    it = _item(req, item_id)
    _editable_quotes(req, it)
    supplier = None
    if body.supplier_id is not None:
        supplier = db.session.get(Supplier, body.supplier_id)
        S._need(supplier is not None and supplier.deleted_at is None and supplier.is_active,
                "تامین‌کنندهٔ انتخاب‌شده معتبر نیست.", "supplier_id")
    supplier_name = supplier.display_name if supplier is not None else " ".join((body.supplier_name or "").split())
    S._need(supplier_name, "نام تامین‌کننده را وارد یا انتخاب کنید.", "supplier_name")
    S._need(body.unit_price is not None and body.unit_price > 0, "قیمت پیشنهادی را (به ریال) وارد کنید.", "unit_price")
    S._need(body.payment_model is not None or body.payment_method is not None,
            "مدل پرداخت را مشخص کنید.", "payment_model")
    rate = vat_rate() if body.is_official else None
    model, stages = _plan_from_body(it, body, rate)
    received = S._date(body.received_date, "received_date", label="تاریخ استعلام") or tehran_today()
    f = _claim_file(actor, req, body.file_id, "file_id", "پیوست استعلام")
    if body.id is not None:
        q = next((x for x in it.quotes if x.id == body.id), None)
        S._need(q is not None, "استعلام پیدا نشد.", "id")
        before = {"supplier": q.supplier_name, "unit_price": S.num(q.unit_price)}
    else:
        q = PurchaseItemQuote(item_id=it.id, position=len(it.quotes) + 1,
                              created_by_name=(actor.full_name or "")[:200] or None)
        it.quotes.append(q)
        before = None
    q.supplier_id, q.supplier_name, q.unit_price = (supplier.id if supplier else None), supplier_name, body.unit_price
    q.received_date, q.validity_days, q.delivery_days = received, body.validity_days, body.delivery_days
    q.payment_method, q.payment_terms, q.note = model_method(model, stages, body), body.payment_terms, body.note
    q.payment_model = model
    q.vat_rate = rate
    q.stages.clear()
    for pos, st in enumerate(stages, 1):
        q.stages.append(PurchaseQuoteStage(position=pos, kind=PayMethod(st.kind), timing=StageTiming(st.timing),
                                           amount=st.amount, due_date=S._date(st.due_date, "stages", label="تاریخ مرحلهٔ پرداخت"),
                                           note=st.note))
    if f is not None:
        q.file_id = f.id
    db.session.flush()
    _ev(req, actor, item=it, kind="ITEM", note=f"{'ویرایش' if before else 'ثبت'} استعلام «{supplier_name}»")
    _audit(actor, req, "quote_update" if before else "quote_create",
           {"item_id": it.id, "supplier": supplier_name, "unit_price": S.num(body.unit_price), "before": before}, ip)
    inquiry_report.snapshot(req, actor, "ویرایش استعلام" if before else "ثبت استعلام")
    db.session.commit()
    return _load(req.id)


def delete_quote(actor: User, request_id: int, item_id: int, quote_id: int, ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    it = _item(req, item_id)
    _editable_quotes(req, it)
    q = next((x for x in it.quotes if x.id == quote_id), None)
    if q is None:
        raise NotFoundError("استعلام پیدا نشد.")
    _ev(req, actor, item=it, kind="ITEM", note=f"حذف استعلام «{q.supplier_name}»")
    _audit(actor, req, "quote_delete", {"item_id": it.id, "supplier": q.supplier_name, "unit_price": S.num(q.unit_price)}, ip)
    it.quotes.remove(q)
    db.session.flush()
    inquiry_report.snapshot(req, actor, "حذف استعلام")
    db.session.commit()
    return _load(req.id)


def submit_to_manager(actor: User, request_id: int, item_ids: list[int], ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    if req.status in CLOSED_FLOW or req.status == PS.RETURNED:
        raise ConflictError("این درخواست در وضعیتی است که قابل ارسال برای مدیر نیست.")
    for iid in dict.fromkeys(item_ids):
        it = _item(req, iid)
        S._need(it.item_status == IS.INQUIRY, f"کالای «{it.name}» در مرحلهٔ استعلام نیست.", "item_ids")
        S._need(it.quotes, f"برای کالای «{it.name}» هنوز استعلامی ثبت نشده است.", "item_ids")
        S._need(it.supply_place is not None, f"محل تامین (محلی / غیرمحلی) کالای «{it.name}» را مشخص کنید.", "item_ids")
        it.item_status, it.stage_open = IS.AWAITING_APPROVAL, False
        if it.responsible_user_id is None:   # the procurement officer who prepared it follows it up until reassigned
            it.responsible_user_id = actor.id
        _ev(req, actor, item=it, kind="ITEM", from_status=IS.INQUIRY, to_status=IS.AWAITING_APPROVAL, note="ارسال برای تایید مدیر")
        _audit(actor, req, "item_status", {"item_id": it.id, "to": IS.AWAITING_APPROVAL.value}, ip)
    recompute(req, actor, ip)
    db.session.commit()
    return _load(req.id)


# ── manager ──────────────────────────────────────────────────────────
def manager_decide(actor: User, request_id: int, item_id: int, body: ManagerDecisionIn, ip: str | None) -> PurchaseRequest:
    S.require(actor, "manager")
    req = _load(request_id)
    it = _item(req, item_id)
    if it.item_status != IS.AWAITING_APPROVAL:
        raise ConflictError("این کالا در انتظار تایید مدیر نیست.")
    who = (actor.full_name or "")[:200] or None
    if body.action == "RETURN":
        S._need(body.note and body.note.strip(), "دلیل بازگشت به تدارکات را بنویسید.", "note")
        it.item_status, it.manager_note, it.status_note, it.selected_quote_id = IS.INQUIRY, body.note, body.note, None
        _ev(req, actor, item=it, kind="ITEM", from_status=IS.AWAITING_APPROVAL, to_status=IS.INQUIRY,
            note=f"بازگشت از مدیر: {body.note}")
        _audit(actor, req, "manager_return", {"item_id": it.id, "note": body.note}, ip)
    else:
        q = next((x for x in it.quotes if x.id == body.quote_id), None)
        S._need(q is not None, "یکی از استعلام‌های همین کالا را برای تایید انتخاب کنید.", "quote_id")
        lowest = min(FIN.gross_unit(x) for x in it.quotes)
        if FIN.gross_unit(q) > lowest:
            S._need(body.note and body.note.strip(), "گزینهٔ انتخاب‌شده ارزان‌ترین نیست؛ دلیل انتخاب را بنویسید.", "note")
        it.selected_quote_id, it.manager_note = q.id, body.note
        it.approved_at, it.approved_by_name, it.status_note = _now(), who, None
        it.receipt_first = it.receipt_first and it.supply_place == SupplyPlace.LOCAL
        it.item_status = IS.AWAITING_RECEIPT if it.receipt_first else IS.IN_FINANCE
        _ev(req, actor, item=it, kind="ITEM", from_status=IS.AWAITING_APPROVAL, to_status=it.item_status,
            note=f"تایید مدیر: {q.supplier_name}")
        _audit(actor, req, "manager_approve", {"item_id": it.id, "quote_id": q.id, "supplier": q.supplier_name,
                                               "unit_price": S.num(q.unit_price), "note": body.note}, ip)
    recompute(req, actor, ip)
    inquiry_report.snapshot(req, actor, "تصمیم مدیر")
    db.session.commit()
    return _load(req.id)


# ── finance ──────────────────────────────────────────────────────────
def _selected_quote(it: PurchaseItem) -> PurchaseItemQuote | None:
    return next((q for q in it.quotes if q.id == it.selected_quote_id), None)


def record_payment(actor: User, request_id: int, item_id: int, body: PaymentIn, ip: str | None) -> PurchaseRequest:
    S.require(actor, "finance")
    req = _load(request_id)
    it = _item(req, item_id)
    if it.item_status != IS.IN_FINANCE:
        raise ConflictError("این کالا برای پرداخت به مالی ارجاع نشده است.")
    if it.payment is not None:
        raise ConflictError("پرداخت این کالا قبلاً ثبت شده و قابل بازنویسی نیست.")
    quote = _selected_quote(it)
    S._need(not FIN.has_persisted_plan(quote) and not it.transactions,
            "برای این کالا پرداخت مرحله‌ای تعریف شده است؛ پرداخت را از بخش تراکنش‌ها ثبت کنید.", "method")
    method = PayMethod(body.method) if body.method else (quote.payment_method if quote else None)
    S._need(method is not None, "روش پرداخت را مشخص کنید.", "method")
    expected = None if quote is None else FIN.quote_amounts(quote, it.quantity)[2]
    pay = PurchaseItemPayment(item_id=it.id, quote_id=quote.id if quote else None, method=method,
                              recorded_by_name=(actor.full_name or "")[:200] or None, note=body.note)
    if method == PayMethod.CASH:
        pay.paid_date = S._date(body.paid_date, "paid_date", label="تاریخ پرداخت")
        S._need(pay.paid_date is not None, "تاریخ پرداخت را وارد کنید.", "paid_date")
        S._need(body.payment_ref, "شناسه پرداخت را وارد کنید.", "payment_ref")
        f = _claim_file(actor, req, body.receipt_file_id, "receipt_file_id", "رسید پرداخت")
        S._need(f is not None, "تصویر یا فایل رسید پرداخت را بارگذاری کنید.", "receipt_file_id")
        pay.payment_ref, pay.receipt_file_id = body.payment_ref, f.id
        pay.amount = body.amount if body.amount is not None else expected
    else:
        f = _claim_file(actor, req, body.cheque_file_id, "cheque_file_id", "تصویر چک")
        S._need(f is not None, "تصویر چک را بارگذاری کنید.", "cheque_file_id")
        S._need(body.cheque_no, "شمارهٔ چک را وارد کنید.", "cheque_no")
        S._need(body.cheque_amount is not None and body.cheque_amount > 0, "مبلغ چک را وارد کنید.", "cheque_amount")
        issue = S._date(body.cheque_issue_date, "cheque_issue_date", label="تاریخ صدور")
        due = S._date(body.cheque_due_date, "cheque_due_date", label="تاریخ سررسید")
        S._need(issue is not None, "تاریخ صدور چک را وارد کنید.", "cheque_issue_date")
        S._need(due is not None, "تاریخ سررسید چک را وارد کنید.", "cheque_due_date")
        S._need(due >= issue, "تاریخ سررسید نمی‌تواند پیش از تاریخ صدور باشد.", "cheque_due_date")
        pay.cheque_file_id, pay.cheque_no, pay.cheque_amount = f.id, body.cheque_no, body.cheque_amount
        pay.cheque_issue_date, pay.cheque_due_date = issue, due
        pay.cheque_bank, pay.cheque_payee = body.cheque_bank, body.cheque_payee
        pay.amount = body.cheque_amount
    deadline = _deadline_date(req, it)
    _require_reason(deadline, _paid_on(pay), body.delay_reason)
    it.payment = pay
    db.session.flush()
    _ev(req, actor, item=it, kind="ITEM", note=f"ثبت پرداخت {L.PAY_METHOD[method.value]}")
    _record_delay(actor, req, it, deadline, _paid_on(pay), body.delay_reason or "", None)
    _audit(actor, req, "payment_recorded", {"item_id": it.id, "method": method.value, "amount": S.num(pay.amount)}, ip)
    db.session.commit()
    return _load(req.id)


def record_transaction(actor: User, request_id: int, item_id: int, body: TransactionIn, ip: str | None) -> PurchaseRequest:
    """Finance records ONE money movement (cash payment or a cheque) against a stage of the item's payment plan."""
    S.require(actor, "finance")
    req = _load(request_id)
    it = _item(req, item_id)
    if it.item_status not in (IS.IN_FINANCE, IS.PAID, IS.SHIPPING, IS.DELIVERED):
        raise ConflictError("این کالا هنوز برای پرداخت به مالی ارجاع نشده است.")
    S._need(it.payment is None, "پرداخت این کالا با روش قدیم ثبت شده و قابل تکمیل نیست.", "stage_id")
    quote = _selected_quote(it)
    s = FIN.summary(it)
    S._need(quote is not None and s is not None, "برای این کالا استعلام انتخاب‌شده‌ای وجود ندارد.", "stage_id")
    persisted = FIN.has_persisted_plan(quote)
    if persisted:
        S._need(body.stage_id is not None, "مرحلهٔ پرداخت را انتخاب کنید.", "stage_id")
        stage = next((x for x in s["stages"] if x["id"] == body.stage_id), None)
    else:
        S._need(body.stage_id is None, "مرحلهٔ پرداخت نامعتبر است.", "stage_id")
        stage = s["stages"][0]
    S._need(stage is not None, "مرحلهٔ پرداخت پیدا نشد.", "stage_id")
    S._need(not stage["done"], "این مرحله قبلاً به‌طور کامل پرداخت شده است.", "stage_id")
    if stage["timing"] == StageTiming.AFTER_DELIVERY:
        S._need(it.delivered_at is not None, "مرحلهٔ «پس از تحویل» فقط بعد از تحویل کالا قابل پرداخت است.", "stage_id")
    method = PayMethod(body.method) if body.method else stage["kind"]
    S._need(method == stage["kind"], f"این مرحله باید به روش «{L.PAY_METHOD[stage['kind'].value]}» پرداخت شود.", "method")
    amount = S._dec(body.amount) if body.amount is not None else stage["remaining"]
    S._need(amount is not None and amount > 0, "مبلغ را وارد کنید.", "amount")
    S._need(amount <= stage["remaining"], f"مبلغ بیش از مانده‌ی این مرحله ({S.num(stage['remaining']):,} ریال) است.", "amount")

    tx = PurchaseItemTransaction(item_id=it.id, stage_id=stage["id"], method=method, amount=amount, note=body.note,
                                 recorded_by_name=(actor.full_name or "")[:200] or None)
    if method == PayMethod.CASH:
        tx.paid_date = S._date(body.paid_date, "paid_date", label="تاریخ پرداخت")
        S._need(tx.paid_date is not None, "تاریخ پرداخت را وارد کنید.", "paid_date")
        S._need(body.payment_ref, "شناسه پرداخت را وارد کنید.", "payment_ref")
        f = _claim_file(actor, req, body.receipt_file_id, "receipt_file_id", "رسید پرداخت")
        S._need(f is not None, "تصویر یا فایل رسید پرداخت را بارگذاری کنید.", "receipt_file_id")
        tx.payment_ref, tx.receipt_file_id = body.payment_ref, f.id
    else:
        f = _claim_file(actor, req, body.cheque_file_id, "cheque_file_id", "تصویر چک")
        S._need(f is not None, "تصویر چک را بارگذاری کنید.", "cheque_file_id")
        S._need(body.cheque_no, "شمارهٔ چک را وارد کنید.", "cheque_no")
        issue = S._date(body.cheque_issue_date, "cheque_issue_date", label="تاریخ صدور")
        due = S._date(body.cheque_due_date, "cheque_due_date", label="تاریخ سررسید")
        S._need(issue is not None and due is not None, "تاریخ صدور و سررسید چک را وارد کنید.", "cheque_due_date")
        S._need(due >= issue, "تاریخ سررسید نمی‌تواند پیش از تاریخ صدور باشد.", "cheque_due_date")
        tx.cheque_file_id, tx.cheque_no, tx.cheque_issue_date, tx.cheque_due_date = f.id, body.cheque_no, issue, due
        tx.cheque_bank, tx.cheque_payee = body.cheque_bank, body.cheque_payee
        tx.cheque_status, tx.cheque_status_at = ChequeStatus.ISSUED, _now()
    deadline = _deadline_date(req, it)
    _require_reason(deadline, _paid_on(tx), body.delay_reason)
    db.session.add(tx)
    db.session.flush()
    _ev(req, actor, item=it, kind="ITEM", note=f"ثبت پرداخت {L.PAY_METHOD[method.value]} به مبلغ {S.num(amount):,} ریال")
    _record_delay(actor, req, it, deadline, _paid_on(tx), body.delay_reason or "", tx.id)
    _audit(actor, req, "transaction_recorded", {"item_id": it.id, "tx_id": tx.id, "method": method.value,
                                               "amount": S.num(amount), "stage_id": stage["id"]}, ip)
    db.session.commit()
    return _load(req.id)


def set_cheque_status(actor: User, request_id: int, item_id: int, tx_id: int, body: ChequeStatusIn, ip: str | None) -> PurchaseRequest:
    """Follow a cheque to its end (cleared / bounced / cancelled). The only change allowed on a recorded movement."""
    S.require(actor, "finance")
    req = _load(request_id)
    it = _item(req, item_id)
    tx = next((t for t in it.transactions if t.id == tx_id), None)
    S._need(tx is not None and tx.method == PayMethod.CHEQUE, "چک پیدا نشد.", "id")
    S._need(tx.cheque_status == ChequeStatus.ISSUED, "وضعیت این چک قبلاً نهایی شده و قابل تغییر نیست.", "status")
    old = tx.cheque_status
    tx.cheque_status, tx.cheque_status_at = ChequeStatus(body.status), _now()
    if body.note:
        tx.note = ((tx.note + " | ") if tx.note else "") + body.note[:500]
    db.session.flush()
    _ev(req, actor, item=it, kind="ITEM", note=f"چک {tx.cheque_no}: {L.CHEQUE_STATUS[old.value]} ← {L.CHEQUE_STATUS[body.status]}")
    _audit(actor, req, "cheque_status", {"item_id": it.id, "tx_id": tx.id, "from": old.value, "to": body.status}, ip)
    db.session.commit()
    return _load(req.id)


def _finance_done(it: PurchaseItem) -> bool:
    """May finance hand this line back? A receipt-first line needs a real payment (its goods already arrived)."""
    if not FIN.pre_covered(it):
        return False
    return not it.receipt_first or FIN.has_money(it)


def finance_return(actor: User, request_id: int, body: FinanceReturnIn, ip: str | None) -> PurchaseRequest:
    """Finance hands the paid items back to procurement (they become «پرداخت‌شده»)."""
    S.require(actor, "finance")
    req = _load(request_id)
    pool = [i for i in req.items if i.item_status == IS.IN_FINANCE]
    if body.item_ids is not None:
        pool = [i for i in pool if i.id in set(body.item_ids)]
    S._need(pool, "کالایی برای ارجاع به تدارکات وجود ندارد.", "item_ids")
    unpaid = [i.name for i in pool if not _finance_done(i)]
    if body.item_ids is not None:
        S._need(not unpaid, "برای این کالاها پرداخت‌های پیش از تحویل هنوز کامل ثبت نشده است: " + "، ".join(unpaid), "item_ids")
    ready = [i for i in pool if _finance_done(i)]
    S._need(ready, "ابتدا اطلاعات پرداخت را ثبت کنید.", "item_ids")
    # payments made after the deadline without a reason (recorded before this rule): finance explains them now
    for it in ready:
        deadline = _deadline_date(req, it)
        for paid_on, tx_id in _unexplained_late_payments(req, it, deadline):
            _require_reason(deadline, paid_on, body.delay_reason)
            _record_delay(actor, req, it, deadline, paid_on, body.delay_reason, tx_id)
    now = _now()
    for it in ready:
        # receipt-first: the goods are already in the warehouse, so payment closes the line
        it.item_status, it.paid_at = (IS.DELIVERED if it.delivered_at is not None else IS.PAID), now
        _ev(req, actor, item=it, kind="ITEM", from_status=IS.IN_FINANCE, to_status=it.item_status,
            note="ثبت پرداخت پس از رسید انبار" if it.delivered_at is not None else "ارجاع به تدارکات پس از پرداخت")
        _audit(actor, req, "item_status", {"item_id": it.id, "to": it.item_status.value}, ip)
    recompute(req, actor, ip)
    db.session.commit()
    return _load(req.id)


# ── delivery follow-up (due date, responsible, follow-up notes, partial delivery) ────────────────────
FOLLOWABLE = (IS.AWAITING_RECEIPT, IS.IN_FINANCE, IS.PAID, IS.SHIPPING)
DELIVERABLE = (IS.AWAITING_RECEIPT, IS.PAID, IS.SHIPPING)


def set_delivery_due(actor: User, request_id: int, item_id: int, due: str | None, ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    it = _item(req, item_id)
    # موعد تحویل = the SLA deadline (registration + the priority's allowed time); یادآوری reads exactly that,
    # so there is no separately editable date. Change the item's priority or the SLA settings instead.
    raise ConflictError("موعد تحویل از مهلت مجاز اولویت کالا محاسبه می‌شود و جداگانه قابل تغییر نیست.")


def set_responsible(actor: User, request_id: int, item_id: int, user_id: int | None, ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    it = _item(req, item_id)
    target = None
    if user_id is not None:
        target = db.session.get(User, user_id)
        S._need(target is not None and target.is_active and target.deleted_at is None and S.can(target, "procure"),
                "مسئول پیگیری باید کاربر فعال تدارکات باشد.", "user_id")
    it.responsible_user_id = user_id
    _ev(req, actor, item=it, kind="ITEM", note=f"مسئول پیگیری: {target.full_name if target else 'بدون مسئول'}")
    _audit(actor, req, "responsible_changed", {"item_id": it.id, "user_id": user_id}, ip)
    db.session.commit()   # the new responsible gets the current reminder stage on the next run (they have no log rows)
    return _load(req.id)


def record_followup(actor: User, request_id: int, item_id: int, note: str | None, ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    it = _item(req, item_id)
    S._need(it.item_status in FOLLOWABLE, "پیگیری فقط برای کالای تاییدشده و تحویل‌نشده ثبت می‌شود.", "note")
    it.last_followup_at, it.last_followup_note = _now(), (note or "").strip()[:500] or None
    _ev(req, actor, item=it, kind="ITEM", note="ثبت پیگیری" + (f": {it.last_followup_note}" if it.last_followup_note else ""))
    db.session.commit()
    return _load(req.id)


def _add_delivery(actor: User, it: PurchaseItem, quantity, day: date | None = None, note: str | None = None,
                  file_id: str | None = None) -> None:
    it.deliveries.append(PurchaseItemDelivery(
        quantity=quantity, delivery_date=day or tehran_today(), note=note, file_id=file_id,
        recorded_by_name=(actor.full_name or "")[:200] or None, created_at=_now()))


def record_delivery(actor: User, request_id: int, item_id: int, body: DeliveryIn, ip: str | None) -> PurchaseRequest:
    """Staged delivery: every shipment is kept, quantities add up, and the item becomes DELIVERED only when the whole
    quantity has arrived. Until then it stays active and the reminder keeps running for the remaining quantity."""
    S.require_any(actor, ("warehouse", "procure"))
    req = _load(request_id)
    it = _item(req, item_id)
    # lock the row so two shipments recorded at the same moment can not exceed the requested quantity
    db.session.refresh(it, with_for_update=True)
    if req.status in CLOSED_FLOW:
        raise ConflictError("این درخواست بسته شده است.")
    S._need(it.item_status in DELIVERABLE and it.delivered_at is None,
            "این کالا در مرحلهٔ تحویل به انبار نیست.", "quantity")
    qty = S._dec(body.quantity)
    S._need(qty is not None and qty > 0, "مقدار تحویل‌شده را وارد کنید.", "quantity")
    total = (S._dec(it.delivered_quantity) or 0) + qty
    S._need(total <= S._dec(it.quantity), "جمع مقدار تحویل‌شده از مقدار درخواستی بیشتر می‌شود.", "quantity")
    day = S._date(body.delivery_date, "delivery_date", label="تاریخ تحویل") or tehran_today()
    S._need(day <= tehran_today(), "تاریخ تحویل نمی‌تواند در آینده باشد.", "delivery_date")
    f = _claim_file(actor, req, body.file_id, "file_id", "رسید انبار")
    _add_delivery(actor, it, qty, day, body.note, f.id if f else None)
    it.delivered_quantity = total
    if total >= S._dec(it.quantity):
        _ev(req, actor, item=it, kind="ITEM", note=f"آخرین محموله: {S.num(qty)} {it.unit}")
        return set_item_status(actor, request_id, item_id, ItemStatusIn(status="DELIVERED", file_id=body.file_id), ip)
    _ev(req, actor, item=it, kind="ITEM",
        note=f"تحویل مرحله‌ای: {S.num(qty)} {it.unit} (جمع {S.num(total)} از {S.num(it.quantity)})")
    _audit(actor, req, "partial_delivery", {"item_id": it.id, "quantity": S.num(qty), "delivered": S.num(total)}, ip)
    recompute(req, actor, ip)
    db.session.commit()
    return _load(req.id)


# ── procurement / warehouse: shipping and delivery ───────────────────
def set_item_status(actor: User, request_id: int, item_id: int, body: ItemStatusIn, ip: str | None) -> PurchaseRequest:
    req = _load(request_id)
    it = _item(req, item_id)
    target = IS(body.status)
    old = it.item_status
    S.require_any(actor, ("warehouse", "procure") if target == IS.DELIVERED else ("procure",))
    if req.status in CLOSED_FLOW:
        raise ConflictError("این درخواست بسته شده است.")
    if target == IS.SHIPPING:
        S._need(old == IS.PAID, "فقط کالای «پرداخت‌شده» به وضعیت «در حال حمل» می‌رود.", "status")
        it.shipped_at = _now()
    elif target == IS.DELIVERED:
        S._need(old in DELIVERABLE and it.delivered_at is None,
                "کالا باید ابتدا پرداخت شده باشد تا «تحویل داده‌شده» ثبت شود.", "status")
        if (t := timing(req, it, sla_map(), _now())):
            it.delivery_deadline_at = _naive(datetime.fromisoformat(t["deadline_iso"]))
        it.delivered_at, it.delivered_by_name = _now(), (actor.full_name or "")[:200] or None
        rest = S._dec(it.quantity) - (S._dec(it.delivered_quantity) or 0)
        if rest > 0:          # «تحویل کامل» records whatever had not arrived yet as the last shipment
            _add_delivery(actor, it, rest, file_id=body.file_id)
        it.delivered_quantity = it.quantity
        if body.file_id:
            _set_receipt(actor, req, it, body.file_id)
        if old == IS.AWAITING_RECEIPT:     # receipt first: finance comes next, once the warehouse receipt is there
            target = IS.IN_FINANCE if it.receipt_file_id else IS.AWAITING_RECEIPT
    elif target == IS.CANCELLED:
        S._need(old in (IS.PENDING, IS.INQUIRY, IS.AWAITING_APPROVAL, IS.AWAITING_RECEIPT, IS.IN_FINANCE)
                and not (it.delivered_quantity or 0),
                "کالایی که پرداخت و برگشت از مالی شده یا تحویل شده، قابل ابطال نیست.", "status")
        S._need(not FIN.has_money(it), "برای این کالا پرداخت ثبت شده و قابل ابطال نیست.", "status")
        S._need(body.note and body.note.strip(), "دلیل ابطال را بنویسید.", "note")
        it.status_note = body.note
    it.item_status = target
    if target == IS.CANCELLED:
        _return_to_remainder(req, it, old)
    _ev(req, actor, item=it, kind="ITEM", from_status=old, to_status=target,
        note=body.note or ("کالا رسید؛ در انتظار بارگذاری رسید انبار" if target == IS.AWAITING_RECEIPT else None))
    _audit(actor, req, "item_status", {"item_id": it.id, "from": old.value, "to": target.value, "note": body.note}, ip)
    recompute(req, actor, ip)
    db.session.commit()
    return _load(req.id)


def _set_receipt(actor: User, req: PurchaseRequest, it: PurchaseItem, file_id: str) -> None:
    if it.receipt_file_id:
        raise ConflictError("رسید انبار این کالا قبلاً ثبت شده و قابل بازنویسی نیست.")
    f = _claim_file(actor, req, file_id, "file_id", "رسید انبار")
    it.receipt_file_id, it.receipt_uploaded_at = f.id, _now()


def upload_receipt(actor: User, request_id: int, item_id: int, file_id: str, ip: str | None) -> PurchaseRequest:
    S.require_any(actor, ("warehouse", "procure"))
    req = _load(request_id)
    it = _item(req, item_id)
    arrived = it.item_status == IS.AWAITING_RECEIPT and it.delivered_at is not None
    S._need(arrived or it.item_status == IS.DELIVERED or (it.receipt_first and it.delivered_at is not None),
            "رسید انبار فقط برای کالای «تحویل داده‌شده» ثبت می‌شود.", "status")
    _set_receipt(actor, req, it, file_id)
    _ev(req, actor, item=it, kind="ITEM", note="بارگذاری رسید انبار")
    if arrived:
        it.item_status = IS.IN_FINANCE
        _ev(req, actor, item=it, kind="ITEM", from_status=IS.AWAITING_RECEIPT, to_status=IS.IN_FINANCE,
            note="رسید انبار ثبت شد؛ ارجاع به مالی")
        recompute(req, actor, ip)
    _audit(actor, req, "receipt_uploaded", {"item_id": it.id}, ip)
    db.session.commit()
    return _load(req.id)


# ── serialization ────────────────────────────────────────────────────
def _file(f):
    return {"id": f.id, "name": f.original_name, "size": f.size} if f is not None else None


def quote_dict(it: PurchaseItem, q: PurchaseItemQuote, lowest) -> dict:
    net, vat, total = FIN.quote_amounts(q, it.quantity)
    return {
        "id": q.id, "position": q.position, "supplier_id": q.supplier_id, "supplier_name": q.supplier_name,
        "unit_price": S.num(q.unit_price), "total_price": S.num(total),
        "is_official": q.vat_rate is not None, "vat_rate": None if q.vat_rate is None else float(q.vat_rate),
        "net_price": S.num(net), "vat_amount": S.num(vat),
        "received_date": _d(q.received_date), "received_date_jalali": _j(q.received_date),
        "validity_days": q.validity_days, "delivery_days": q.delivery_days,
        "payment_method": q.payment_method.value if q.payment_method else None,
        "payment_method_label": L.PAY_METHOD.get(q.payment_method.value) if q.payment_method else None,
        "payment_model": q.payment_model.value if q.payment_model else None,
        "payment_model_label": L.PAY_MODEL.get(q.payment_model.value) if q.payment_model else None,
        "stages": [{"id": s.id, "kind": s.kind.value, "kind_label": L.PAY_METHOD[s.kind.value],
                    "timing": s.timing.value, "timing_label": L.STAGE_TIMING[s.timing.value],
                    "amount": S.num(s.amount), "due_date": _d(s.due_date), "due_date_jalali": _j(s.due_date),
                    "note": s.note} for s in q.stages],
        "payment_terms": q.payment_terms, "note": q.note, "file": _file(q.file),
        "is_lowest": lowest is not None and FIN.gross_unit(q) == lowest, "is_selected": q.id == it.selected_quote_id,
    }


def tx_dict(t: PurchaseItemTransaction) -> dict:
    return {
        "id": t.id, "stage_id": t.stage_id, "method": t.method.value, "method_label": L.PAY_METHOD[t.method.value],
        "amount": S.num(t.amount), "counts": FIN.counts(t),
        "paid_date": _d(t.paid_date), "paid_date_jalali": _j(t.paid_date), "payment_ref": t.payment_ref,
        "receipt_file": _file(t.receipt_file), "cheque_file": _file(t.cheque_file), "cheque_no": t.cheque_no,
        "cheque_issue_date_jalali": _j(t.cheque_issue_date), "cheque_due_date": _d(t.cheque_due_date),
        "cheque_due_date_jalali": _j(t.cheque_due_date), "cheque_bank": t.cheque_bank, "cheque_payee": t.cheque_payee,
        "cheque_status": t.cheque_status.value if t.cheque_status else None,
        "cheque_status_label": L.CHEQUE_STATUS.get(t.cheque_status.value) if t.cheque_status else None,
        "cheque_status_at": _stamp(t.cheque_status_at),
        "note": t.note, "recorded_by_name": t.recorded_by_name, "recorded_at": _stamp(t.created_at),
    }


def _can_pay(it: PurchaseItem) -> bool:
    """Finance can record a movement: legacy single-payment items excepted, an open stage must exist and be due now
    (stages due BEFORE delivery from «در مالی» on; those due AFTER delivery only once the item is delivered)."""
    if it.payment is not None or it.item_status not in (IS.IN_FINANCE, IS.PAID, IS.SHIPPING, IS.DELIVERED):
        return False
    s = FIN.summary(it)
    if s is None:
        return False
    delivered = it.delivered_at is not None
    return any(not x["done"] and (x["timing"] == StageTiming.BEFORE_DELIVERY or delivered) for x in s["stages"])


def payment_dict(p: PurchaseItemPayment | None) -> dict | None:
    if p is None:
        return None
    return {
        "id": p.id, "method": p.method.value, "method_label": L.PAY_METHOD[p.method.value], "amount": S.num(p.amount),
        "paid_date": _d(p.paid_date), "paid_date_jalali": _j(p.paid_date), "payment_ref": p.payment_ref,
        "receipt_file": _file(p.receipt_file), "cheque_file": _file(p.cheque_file), "cheque_no": p.cheque_no,
        "cheque_amount": S.num(p.cheque_amount), "cheque_issue_date": _d(p.cheque_issue_date),
        "cheque_issue_date_jalali": _j(p.cheque_issue_date), "cheque_due_date": _d(p.cheque_due_date),
        "cheque_due_date_jalali": _j(p.cheque_due_date), "cheque_bank": p.cheque_bank, "cheque_payee": p.cheque_payee,
        "note": p.note, "recorded_by_name": p.recorded_by_name, "recorded_at": _stamp(p.created_at),
    }


def item_dict(actor: User, req: PurchaseRequest, it: PurchaseItem, sla: dict, now: datetime) -> dict:
    m = _mine(actor)
    money = _money_visible(actor, it)
    open_req = req.status not in CLOSED_FLOW and req.status != PS.RETURNED
    lowest = min((FIN.gross_unit(q) for q in it.quotes), default=None)
    sel = _selected_quote(it)
    t = timing(req, it, sla, now)
    out = {
        "id": it.id, "position": it.position, "product_id": it.product_id, "product_code": it.product_code,
        "name": it.name, "category_id": it.category_id, "category_name": it.category_name, "unit": it.unit,
        "quantity": S.num(it.quantity), "current_stock": S.num(it.current_stock), "reorder_point": S.num(it.reorder_point),
        "request_type": it.request_type,
        "purchase_subject": it.purchase_subject.value if it.purchase_subject else None,
        "purchase_subject_label": L.SUBJECT.get(it.purchase_subject.value) if it.purchase_subject else None,
        "priority": it.priority.value if it.priority else None,
        "priority_label": L.FLOW_PRIORITY.get(it.priority.value) if it.priority else None,
        "status": it.item_status.value, "status_label": L.ITEM_STATUS[it.item_status.value], "status_note": it.status_note,
        "supply_place": it.supply_place.value if it.supply_place else None,
        "supply_place_label": L.SUPPLY_PLACE.get(it.supply_place.value) if it.supply_place else None,
        "quotes_count": len(it.quotes),
        "receipt_first": it.receipt_first, "stage": stage_info(req, it),
        "finance_delay": finance_delay(it, timing(req, it, sla, now), now),
        "payment_delays": payment_delays(req, it) if (m["read"] or m["procure"] or m["manager"] or m["finance"]) else [],
        "return_needs_reason": bool(m["finance"] and it.item_status == IS.IN_FINANCE
                                    and _unexplained_late_payments(req, it, reminders.due_date_for(req, it, sla))),
        "stage_available": S.num(S._dec(it.quantity) + (S._dec(r.quantity) if (r := _open_remainder(req, it)) else 0)),
        "approved_at": _stamp(it.approved_at), "approved_by_name": it.approved_by_name, "manager_note": it.manager_note,
        "paid_at": _stamp(it.paid_at), "shipped_at": _stamp(it.shipped_at), "delivered_at": _stamp(it.delivered_at),
        "delivery_due_date": _d(reminders.due_date_for(req, it, sla)), "delivery_due_date_jalali": _j(reminders.due_date_for(req, it, sla)),
        "responsible_user_id": it.responsible_user_id,
        "delivered_quantity": S.num(it.delivered_quantity or 0), "remaining_quantity": reminders.remaining_qty(it),
        "last_followup_at": _stamp(it.last_followup_at), "last_followup_note": it.last_followup_note,
        "delivered_by_name": it.delivered_by_name,
        "deliveries": [{"id": d.id, "quantity": S.num(d.quantity), "date_jalali": _j(d.delivery_date), "note": d.note,
                        "file": _file(d.file), "recorded_by_name": d.recorded_by_name, "recorded_at": _stamp(d.created_at)}
                       for d in it.deliveries],
        "has_payment": FIN.has_money(it),
        "receipt": _file(it.receipt_file), "receipt_uploaded_at": _stamp(it.receipt_uploaded_at),
        "receipt_missing": it.delivered_at is not None and it.receipt_file_id is None,
        "timing": t,
        "can": {
            "set_supply_place": m["procure"] and it.item_status not in (IS.DELIVERED, IS.CANCELLED) and open_req,
            "set_flow_order": m["procure"] and open_req and _can_reorder(req, it),
            "set_stage": m["procure"] and it.item_status in STAGEABLE and open_req,
            "edit_quotes": m["procure"] and it.item_status in QUOTE_EDITABLE and open_req,
            "submit_to_manager": m["procure"] and it.item_status == IS.INQUIRY and open_req and bool(it.quotes),
            "decide": m["manager"] and it.item_status == IS.AWAITING_APPROVAL,
            "pay": m["finance"] and _can_pay(it),
            "cheque_status": m["finance"] and any(t.method == PayMethod.CHEQUE for t in it.transactions),
            "follow_up": m["procure"] and it.item_status in FOLLOWABLE,
            "ship": m["procure"] and it.item_status == IS.PAID,
            "deliver": (m["procure"] or m["warehouse"]) and it.item_status in DELIVERABLE and it.delivered_at is None,
            "partial_deliver": (m["procure"] or m["warehouse"]) and it.item_status in DELIVERABLE and it.delivered_at is None,
            "upload_receipt": (m["procure"] or m["warehouse"]) and it.delivered_at is not None and it.receipt_file_id is None
            and it.item_status != IS.CANCELLED,
            "cancel": m["procure"] and it.item_status in (IS.PENDING, IS.INQUIRY, IS.AWAITING_APPROVAL, IS.AWAITING_RECEIPT,
                                                          IS.IN_FINANCE)
            and not FIN.has_money(it) and not (it.delivered_quantity or 0) and req.status not in CLOSED_FLOW,
        },
    }
    if money:
        out["quotes"] = [quote_dict(it, q, lowest) for q in it.quotes]
        out["selected_quote_id"] = it.selected_quote_id
        out["selected_total"] = S.num(FIN.quote_amounts(sel, it.quantity)[2]) if sel else None
        out["payment_method"] = (sel.payment_method.value if sel and sel.payment_method else None)
        out["payment"] = payment_dict(it.payment)
        out["fin"] = FIN.out(FIN.summary(it)) if it.item_status not in (IS.PENDING, IS.INQUIRY, IS.AWAITING_APPROVAL, IS.CANCELLED) else None
        out["transactions"] = [tx_dict(t) for t in it.transactions]
    return out


def events_for(req: PurchaseRequest) -> list[dict]:
    names = {i.id: i.name for i in req.items}
    rows = db.session.scalars(select(PurchaseEvent).where(PurchaseEvent.request_id == req.id)
                              .order_by(PurchaseEvent.created_at, PurchaseEvent.id)).all()
    out = []
    for e in rows:
        labels = L.ITEM_STATUS if e.item_id else {**L.STATUS, **L.FLOW_STATUS}
        out.append({
            "id": e.id, "scope": "ITEM" if e.item_id else "REQUEST", "item_id": e.item_id,
            "item_name": names.get(e.item_id), "from_status": e.from_status, "to_status": e.to_status,
            "from_label": labels.get(e.from_status) if e.from_status else None,
            "to_label": labels.get(e.to_status) if e.to_status else None,
            "note": e.note, "user_name": e.user_name, "at": _stamp(e.created_at)})
    return out


def counts(req: PurchaseRequest) -> dict:
    c = {s.value: 0 for s in IS}
    for i in req.items:
        c[i.item_status.value] += 1
    return c


# ── «درخواست تغییر اطلاعات» (same idea as the supplier change request) ───────────────────────────
# The warehouse expert who registered a request can no longer edit it once it was submitted. They ask procurement
# (holders of `procure`) for a change; approving hands the request back through the EXISTING «استرداد جهت اصلاح»
# path (set_status RETURNED -> update_request), rejecting records the reason. The outcome stays visible to the expert.
CHANGE_LABELS = {"PENDING": "در انتظار بررسی تدارکات", "APPROVED": "تایید شد؛ درخواست برای اصلاح بازگردانده شد", "REJECTED": "رد شد"}


def _open_change(req: PurchaseRequest) -> PurchaseChangeRequest | None:
    return db.session.scalars(select(PurchaseChangeRequest).where(
        PurchaseChangeRequest.request_id == req.id, PurchaseChangeRequest.status == "PENDING")
        .order_by(PurchaseChangeRequest.id.desc())).first()


def can_request_change(actor: User, req: PurchaseRequest, pending: PurchaseChangeRequest | None = None, *, known: bool = False) -> bool:
    """The creator (a warehouse user), while the request is open, not already handed back, and no change is pending.
    `known=True` means `pending` was already looked up (saves a query per row in lists)."""
    if not (S.can(actor, "warehouse") and req.created_by_user_id == actor.id
            and req.status not in CLOSED_FLOW and req.status != PS.RETURNED):
        return False
    return (pending if known else _open_change(req)) is None


def request_change(actor: User, request_id: int, reason: str, ip: str | None) -> PurchaseRequest:
    req = get_request(actor, request_id)
    if not can_request_change(actor, req):
        raise S.PermissionDeniedError("permission_denied", "برای این درخواست نمی‌توانید درخواست تغییر اطلاعات ثبت کنید.")
    reason = " ".join((reason or "").split())
    S._need(len(reason) >= 3, "توضیح تغییرات موردنظر را بنویسید.", "reason")
    row = PurchaseChangeRequest(request_id=req.id, status="PENDING", reason=reason[:1000], requested_by_user_id=actor.id,
                                requested_by_name=(actor.full_name or "")[:200] or None, created_at=_now())
    db.session.add(row)
    _ev(req, actor, kind="CHANGE", note=f"درخواست تغییر اطلاعات: {reason}"[:1000])
    _audit(actor, req, "change_request", {"reason": reason}, ip)
    for uid in dict.fromkeys(purchase_notifications._holders("procure")):
        if uid != actor.id:
            purchase_notifications.notifications.notify(
                uid, "CHANGE_REQUEST", "درخواست تغییر اطلاعات درخواست خرید",
                f"{actor.full_name} برای درخواست خرید {req.request_no} درخواست تغییر اطلاعات ثبت کرد: {reason}",
                link=f"/procurement/purchases/flow/{req.id}")
    db.session.commit()
    return _load(req.id)


def decide_change(actor: User, request_id: int, body: ChangeDecisionIn, ip: str | None) -> PurchaseRequest:
    S.require(actor, "procure")
    req = _load(request_id)
    row = _open_change(req)
    if row is None:
        raise ConflictError("درخواست تغییر اطلاعاتِ در انتظار بررسی برای این درخواست وجود ندارد.")
    note = " ".join((body.note or "").split()) or None
    if body.action == "REJECT":
        S._need(note, "دلیل رد درخواست تغییر را بنویسید.", "note")
    else:
        # hand it back through the existing «استرداد جهت اصلاح» path (it raises its own Persian message when impossible,
        # e.g. after items were referred to finance -- then the manager rejects with an explanation instead)
        set_status(actor, req.id, PS.RETURNED.value, note or f"درخواست تغییر اطلاعات: {row.reason}", ip)
        req = _load(req.id)
        row = db.session.get(PurchaseChangeRequest, row.id)
    row.status = "APPROVED" if body.action == "APPROVE" else "REJECTED"
    row.decided_by_user_id, row.decided_by_name = actor.id, (actor.full_name or "")[:200] or None
    row.decided_at, row.decision_note = _now(), note
    label = "تایید شد" if body.action == "APPROVE" else "رد شد"
    _ev(req, actor, kind="CHANGE", note=(f"درخواست تغییر اطلاعات {label}" + (f": {note}" if note else ""))[:1000])
    _audit(actor, req, "change_request_decision", {"action": body.action, "note": note}, ip)
    if row.requested_by_user_id and row.requested_by_user_id != actor.id:
        purchase_notifications.notifications.notify(
            row.requested_by_user_id, "CHANGE_REQUEST_RESULT", f"درخواست تغییر اطلاعات شما {label}",
            f"درخواست خرید {req.request_no}" + (f" — توضیح تدارکات: {note}" if note else ""),
            link=f"/procurement/purchases/flow/{req.id}")
    db.session.commit()
    return _load(req.id)


def change_dict(r: PurchaseChangeRequest) -> dict:
    return {"id": r.id, "status": r.status, "status_label": CHANGE_LABELS.get(r.status, r.status), "reason": r.reason,
            "requested_by_name": r.requested_by_name, "requested_at": _stamp(r.created_at),
            "decided_by_name": r.decided_by_name, "decided_at": _stamp(r.decided_at), "decision_note": r.decision_note}


def change_requests_for(req: PurchaseRequest) -> list[dict]:
    rows = db.session.scalars(select(PurchaseChangeRequest).where(PurchaseChangeRequest.request_id == req.id)
                              .order_by(PurchaseChangeRequest.id.desc())).all()
    return [change_dict(r) for r in rows]


def request_dict(actor: User, req: PurchaseRequest, *, detail: bool = True) -> dict:
    sla, now = sla_map(), _now()
    m = _mine(actor)
    c = counts(req)
    active = [i for i in req.items if i.item_status != IS.CANCELLED]
    items = [item_dict(actor, req, i, sla, now) for i in req.items]
    finance_only = m["finance"] and not (m["read"] or m["warehouse"] or m["procure"] or m["manager"])
    if finance_only:
        items = [i for i in items if i["status"] in {s.value for s in FINANCE_VISIBLE}]
    pending = _open_change(req)
    data = {
        "id": req.id, "request_no": req.request_no, "status": req.status.value,
        "status_label": L.FLOW_STATUS.get(req.status.value, L.STATUS.get(req.status.value)), "status_note": req.status_note,
        "requester_unit": req.requester_unit, "requester_name": req.requester_name,
        "request_date": _d(req.request_date), "request_date_jalali": _j(req.request_date),
        "registered_at": _stamp(req.created_at),   # when it really entered the system (never edited)
        "required_date": _d(req.required_date), "required_date_jalali": _j(req.required_date),
        "submitted_at": _stamp(req.submitted_at), "creator_name": req.creator_name or req.creator_display,
        "items_count": len({i.split_group_id or i.id for i in active}), "counts": c, "delays": delay_summary(items),
        "awaiting_manager": c["AWAITING_APPROVAL"], "in_finance": c["IN_FINANCE"],
        "missing_receipts": sum(1 for i in req.items if i.item_status != IS.CANCELLED and i.delivered_at is not None
                                and i.receipt_file_id is None),
        "overdue_items": sum(1 for i in items if i["timing"] and i["timing"]["overdue"]),
        "items": items,
        "my_actions": {
            "can_edit": m["warehouse"] and req.status == PS.RETURNED,
            "can_set_status": m["procure"] and req.status not in CLOSED_FLOW
            and not any(i.item_status in PROGRESSED for i in req.items),
            "can_finance_return": m["finance"] and any(i.item_status == IS.IN_FINANCE and _finance_done(i) for i in req.items),
            **{k: v for k, v in m.items()},
            "can_delete": can_delete(actor),
            "can_request_change": can_request_change(actor, req, pending, known=True),
            "can_decide_change": m["procure"] and pending is not None,
        },
    }
    if not finance_only:   # the finance unit has nothing to do with change requests
        data["change_pending"] = change_dict(pending) if pending else None
    if detail:
        if not finance_only:
            data["change_requests"] = change_requests_for(req)
        data["events"] = events_for(req)
    return data


# ── lists ────────────────────────────────────────────────────────────
def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"


def list_requests(actor: User, args, page: int, per_page: int) -> tuple[list[dict], int]:
    S.require_any(actor, S.READERS)
    m = _mine(actor)
    finance_only = m["finance"] and not (m["read"] or m["warehouse"] or m["procure"] or m["manager"])
    stmt = _stmt()
    queue = args.get("queue")
    prog = list(FINANCE_VISIBLE)
    if queue == "manager":
        S.require(actor, "manager")
        stmt = stmt.where(exists().where(PurchaseItem.request_id == PurchaseRequest.id, PurchaseItem.item_status == IS.AWAITING_APPROVAL))
    elif queue == "finance":
        S.require(actor, "finance")
        stmt = stmt.where(exists().where(PurchaseItem.request_id == PurchaseRequest.id, PurchaseItem.item_status == IS.IN_FINANCE))
    elif queue == "finance_done":
        S.require(actor, "finance")
        stmt = stmt.where(exists().where(PurchaseItem.request_id == PurchaseRequest.id, PurchaseItem.item_status.in_([IS.PAID, IS.SHIPPING, IS.DELIVERED])))
    elif finance_only:
        stmt = stmt.where(exists().where(PurchaseItem.request_id == PurchaseRequest.id, PurchaseItem.item_status.in_(prog)))
    elif queue == "open":
        stmt = stmt.where(PurchaseRequest.status.not_in([PS.COMPLETED, PS.VOID]))
    if args.get("status"):
        stmt = stmt.where(PurchaseRequest.status.in_([PS(s) for s in args["status"].split(",") if s in PS.__members__]))
    if args.get("item_status") in IS.__members__:
        stmt = stmt.where(exists().where(PurchaseItem.request_id == PurchaseRequest.id,
                                         PurchaseItem.item_status == IS(args["item_status"])))
    if args.get("unit"):
        stmt = stmt.where(PurchaseRequest.requester_unit == args["unit"])
    # drill-down filters from the management dashboard
    if args.get("priority") in L.FLOW_PRIORITY:
        pr = PurchasePriority(args["priority"])
        stmt = stmt.where(exists().where(PurchaseItem.request_id == PurchaseRequest.id,
                                         PurchaseItem.item_status.in_([IS.PENDING, IS.INQUIRY, IS.AWAITING_APPROVAL, IS.AWAITING_RECEIPT,
                                                                      IS.IN_FINANCE, IS.PAID, IS.SHIPPING]),
                                         func.coalesce(PurchaseItem.priority, PurchaseRequest.priority) == pr))
    if args.get("responsible_id"):
        stmt = stmt.where(exists().where(PurchaseItem.request_id == PurchaseRequest.id,
                                         PurchaseItem.responsible_user_id == int(args["responsible_id"])))
    d1, d2 = S._date(args.get("date_from"), "date_from", label="از تاریخ"), S._date(args.get("date_to"), "date_to", label="تا تاریخ")
    if d1:
        stmt = stmt.where(PurchaseRequest.request_date >= d1)
    if d2:
        stmt = stmt.where(PurchaseRequest.request_date <= d2)
    q = (args.get("q") or "").strip()[:80]
    if q:
        like = _like(q)
        stmt = stmt.where(PurchaseRequest.request_no.like(like, escape="\\") | PurchaseRequest.requester_name.like(like, escape="\\")
                          | exists().where(PurchaseItem.request_id == PurchaseRequest.id, PurchaseItem.name.like(like, escape="\\")))
    total = db.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.session.scalars(
        stmt.options(selectinload(PurchaseRequest.items).selectinload(PurchaseItem.payment),
                     selectinload(PurchaseRequest.items).selectinload(PurchaseItem.quotes))
        .order_by(PurchaseRequest.created_at.desc(), PurchaseRequest.id.desc()).offset((page - 1) * per_page).limit(per_page)).all()
    out = []
    for r in rows:
        d = request_dict(actor, r, detail=False)
        d["items"] = [{k: i[k] for k in ("id", "name", "status", "status_label", "priority", "priority_label", "supply_place_label",
                                         "receipt_missing", "has_payment", "quantity", "unit", "stage")}
                      | {"overdue": bool(i["timing"] and i["timing"]["overdue"])} for i in d["items"]]
        out.append(d)
    return out, total


# ── KPIs ─────────────────────────────────────────────────────────────
def _filters(args):
    d1 = S._date(args.get("date_from"), "date_from", label="از تاریخ")
    d2 = S._date(args.get("date_to"), "date_to", label="تا تاریخ")
    pr = args.get("priority")
    S._need(pr in (None, "", *L.FLOW_PRIORITY), "اولویت معتبر نیست.", "priority")
    return d1, d2, args.get("unit") or None, pr or None


def _bucket() -> dict:
    return {"items": 0, "requests": set(), "delivered": 0, "on_time": 0, "late": 0, "open": 0, "open_overdue": 0,
            "delay_sum": 0.0, "elapsed_sum": 0.0}


def _finish(b: dict) -> dict:
    due = b["delivered"] + b["open_overdue"]          # items whose time has come: delivered, or open and already late
    return {
        "items": b["items"], "requests": len(b["requests"]), "delivered": b["delivered"], "delivered_on_time": b["on_time"],
        "delivered_late": b["late"], "open": b["open"], "open_overdue": b["open_overdue"], "open_in_time": b["open"] - b["open_overdue"],
        "attainment_pct": round(b["on_time"] * 100 / due, 1) if due else None,
        "avg_delay_hours": round(b["delay_sum"] / (b["late"] + b["open_overdue"]), 1) if (b["late"] + b["open_overdue"]) else 0.0,
        "avg_elapsed_hours_delivered": round(b["elapsed_sum"] / b["delivered"], 1) if b["delivered"] else None,
    }


def kpi_rows(actor: User, args) -> tuple[dict, list[dict]]:
    S.require_any(actor, ("read", "procure", "manager"))
    d1, d2, unit, pr = _filters(args)
    stmt = _stmt().options(selectinload(PurchaseRequest.items))
    if d1:
        stmt = stmt.where(PurchaseRequest.request_date >= d1)
    if d2:
        stmt = stmt.where(PurchaseRequest.request_date <= d2)
    if unit:
        stmt = stmt.where(PurchaseRequest.requester_unit == unit)
    sla, now = sla_map(), _now()
    overall = _bucket()
    by_pr = {k: _bucket() for k in L.FLOW_PRIORITY}
    rows = []
    for req in db.session.scalars(stmt):
        for it in req.items:
            p = (it.priority or PurchasePriority.NORMAL).value
            if pr and p != pr:
                continue
            t = timing(req, it, sla, now)
            if t is None:
                continue
            for b in (overall, by_pr[p]):
                b["items"] += 1
                b["requests"].add(req.id)
                if t["delivered"]:
                    b["delivered"] += 1
                    b["elapsed_sum"] += t["elapsed_hours"]
                    if t["on_time"]:
                        b["on_time"] += 1
                    else:
                        b["late"] += 1
                        b["delay_sum"] += t["delay_hours"]
                else:
                    b["open"] += 1
                    if t["overdue"]:
                        b["open_overdue"] += 1
                        b["delay_sum"] += t["delay_hours"]
            rows.append({
                "request_id": req.id, "request_no": req.request_no, "requester_unit": req.requester_unit,
                "item_id": it.id, "item_name": it.name + (f" — مرحلهٔ {it.stage_no}" if it.split_group_id else ""), "priority": p, "priority_label": L.FLOW_PRIORITY[p],
                "status": it.item_status.value, "status_label": L.ITEM_STATUS[it.item_status.value],
                "request_date_jalali": _j(req.request_date), "deadline": t["deadline"],
                "delivered_at": _stamp(it.delivered_at), "elapsed_hours": t["elapsed_hours"],
                "remaining_hours": t["remaining_hours"], "delay_hours": t["delay_hours"],
                "state": ("ON_TIME" if t["on_time"] else "LATE") if t["delivered"] else ("OVERDUE" if t["overdue"] else "OPEN"),
            })
    order = {"OVERDUE": 0, "LATE": 1, "OPEN": 2, "ON_TIME": 3}
    rows.sort(key=lambda r: (order[r["state"]], -r["delay_hours"], r["request_no"]))
    summary = {
        "overall": _finish(overall),
        "by_priority": [{"priority": k, "label": L.FLOW_PRIORITY[k], **_finish(v)} for k, v in by_pr.items()],
        "sla": [{"priority": k, "label": L.FLOW_PRIORITY[k], "amount": a, "unit": u, "unit_label": L.SLA_UNIT[u]}
                for k, (a, u) in sla.items()],
    }
    return summary, rows


def kpi(actor: User, args) -> dict:
    summary, rows = kpi_rows(actor, args)
    limit = min(max(int(args.get("limit") or 300), 1), 2000)
    return {**summary, "rows": rows[:limit], "rows_total": len(rows)}


def kpi_export(actor: User, args) -> tuple[str, list[str], list[list]]:
    S.require(actor, "export")
    _, rows = kpi_rows(actor, args)
    headers = ["شماره درخواست", "واحد متقاضی", "کالا", "اولویت", "وضعیت کالا", "تاریخ ثبت", "موعد تحویل", "تاریخ تحویل",
               "زمان سپری‌شده (ساعت)", "زمان باقی‌مانده (ساعت)", "میزان تاخیر (ساعت)", "نتیجه"]
    labels = {"ON_TIME": "تحویل در موعد", "LATE": "تحویل با تاخیر", "OVERDUE": "دارای تاخیر", "OPEN": "در مهلت"}
    body = [[r["request_no"], r["requester_unit"], r["item_name"], r["priority_label"], r["status_label"],
             r["request_date_jalali"], r["deadline"], r["delivered_at"], r["elapsed_hours"], r["remaining_hours"],
             r["delay_hours"], labels[r["state"]]] for r in rows]
    return "گزارش زمان‌بندی تامین", headers, body
