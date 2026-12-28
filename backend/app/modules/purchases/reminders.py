"""
Delivery-countdown reminders (procurement) -- ONE reminder program per goods ITEM, not per request.

Active item   : approved by the manager and not yet fully delivered (IN_FINANCE / PAID / SHIPPING).
                Fully delivered, cancelled and returned items drop out by themselves.
Due date      : the SLA deadline shown as «موعد تحویل» on the item (registration moment + allowed time of the
                item's priority) -- see `due_date_for()`. The stored `delivery_due_date` column is NOT read.
Program       : `offsets` days before the due date (default 10, 5, 3, 2, 1, 0), then every `overdue_every_days`
                while overdue. Time = Asia/Tehran; the cron may run any number of times a day.
Idempotent    : each (item, stage, user) is written to `purchase_reminder_log` (unique key) in the same transaction
                as its notification, so a second run creates nothing new. A missed day is caught up once: the
                tightest offset already crossed is sent if it was never sent.
Changes       : a new responsible
                user has no log rows, so they receive the current stage on the next run; delivery / cancel / leaving
                the supply flow simply make the item inactive.
Recipients    : the item's responsible user (everyone with `procure` while nobody is assigned) + the extra users of
                the settings; managers (`settings` holders) additionally get the critical ones (<= 1 day / overdue).
Delivery      : the bell entry and the phone push are created by the shared notifications.notify() -- no own system.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.users.models import User
from app.extensions import db
from app.modules.notifications import services as notifications
from app.modules.purchases import labels as L
from app.modules.purchases import services as S
from app.modules.purchases.models import (
    ItemStatus as IS, PurchaseItem, PurchaseReminderConfig, PurchaseReminderLog, PurchaseRequest,
)
from app.utils.jalali import format_jalali, to_tehran

log = logging.getLogger("polychem.purchases.reminders")

ACTIVE = (IS.AWAITING_RECEIPT, IS.IN_FINANCE, IS.PAID, IS.SHIPPING)
DEFAULT_OFFSETS = [10, 5, 3, 2, 1, 0]


_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa(n) -> str:
    return str(n).translate(_FA)


def tehran_now(now: datetime | None = None) -> datetime:
    return to_tehran(now or datetime.now(timezone.utc))


def get_config() -> PurchaseReminderConfig:
    row = db.session.get(PurchaseReminderConfig, 1)
    if row is None:
        row = PurchaseReminderConfig(id=1, enabled=True, offsets=list(DEFAULT_OFFSETS), overdue_every_days=1,
                                     run_hour=8, extra_user_ids=[], notify_managers=True)
        db.session.add(row)
        db.session.flush()
    return row


def remaining_qty(it: PurchaseItem) -> float:
    return max(float(S._dec(it.quantity) - (S._dec(it.delivered_quantity) or 0)), 0.0)


def band(days_left: int) -> str:
    """Colour band of the dashboard: normal / yellow / orange / red (due today) / overdue."""
    if days_left < 0:
        return "overdue"
    if days_left == 0:
        return "red"
    if days_left <= 2:
        return "orange"
    if days_left <= 7:
        return "yellow"
    return "normal"


def stage_for(days_left: int, cfg: PurchaseReminderConfig) -> str | None:
    """The reminder stage an item is in today, or None when nothing is due yet. Catch-up included: the tightest
    offset that has already been crossed (e.g. 4 days left with offsets 10/5/3 -> D5)."""
    if days_left < 0:
        every = max(int(cfg.overdue_every_days or 1), 1)
        late = -days_left
        return f"OVER{late}" if (late - 1) % every == 0 else None
    crossed = [int(o) for o in cfg.offsets if int(o) >= days_left]
    return f"D{min(crossed)}" if crossed else None


def _message(item: PurchaseItem, req: PurchaseRequest, days_left: int) -> tuple[str, str]:
    ref = req.request_no
    if days_left > 0:
        title = f"{fa(days_left)} روز تا موعد تحویل باقی مانده است."
        body = (f"یادآوری موعد تحویل: برای تامین قلم کالای {item.name} از درخواست خرید شماره {ref}، "
                f"{fa(days_left)} روز فرصت باقی مانده است. لطفاً وضعیت تامین را پیگیری کنید.")
    elif days_left == 0:
        title = "امروز موعد تحویل است."
        body = (f"یادآوری موعد تحویل: امروز موعد تحویل قلم کالای {item.name} از درخواست خرید شماره {ref} است. "
                "لطفاً وضعیت تامین را پیگیری کنید.")
    else:
        title = f"{fa(-days_left)} روز از موعد تحویل گذشته است."
        body = (f"تاخیر در تحویل: موعد تحویل قلم کالای {item.name} از درخواست خرید شماره {ref} "
                f"{fa(-days_left)} روز پیش بوده و هنوز تحویل کامل نشده است. لطفاً تعیین تکلیف کنید.")
    return title, body


def _recipients(item: PurchaseItem, cfg: PurchaseReminderConfig, days_left: int) -> list[int]:
    from app.modules.purchases.notifications import _holders

    ids: list[int] = []
    if item.responsible_user_id:
        ids.append(item.responsible_user_id)
    else:
        ids.extend(_holders("procure"))
    ids.extend(int(x) for x in (cfg.extra_user_ids or []))
    if cfg.notify_managers and days_left <= 1:
        ids.extend(_holders("settings"))
    active = {u for (u,) in db.session.query(User.id).filter(User.id.in_(set(ids)), User.is_active.is_(True),
                                                             User.deleted_at.is_(None))} if ids else set()
    return [u for u in dict.fromkeys(ids) if u in active]


def due_date_for(req: PurchaseRequest, item: PurchaseItem, sla: dict | None = None) -> date | None:
    """The item's «موعد تحویل» as a Tehran calendar date: exactly the SLA deadline the item page shows
    (registration moment + allowed time of the item's priority). Single source of truth for the reminders."""
    from app.modules.purchases import flow  # lazy: flow imports this module

    t = flow.timing(req, item, sla if sla is not None else flow.sla_map(), flow._now())
    if not t:
        return None
    return to_tehran(datetime.fromisoformat(t["deadline_iso"])).date()


def active_items(today: date):
    return (
        db.session.query(PurchaseItem, PurchaseRequest)
        .join(PurchaseRequest, PurchaseRequest.id == PurchaseItem.request_id)
        .filter(PurchaseRequest.deleted_at.is_(None), PurchaseItem.item_status.in_(ACTIVE))
        .all()
    )


def run(*, now: datetime | None = None, respect_hour: bool = False) -> dict:
    """Create the reminders that are due. Safe to call repeatedly."""
    cfg = get_config()
    stats = {"enabled": bool(cfg.enabled), "items": 0, "sent": 0}
    if not cfg.enabled:
        db.session.commit()
        return stats
    local = tehran_now(now)
    if respect_hour and local.hour < int(cfg.run_hour):
        stats["skipped"] = "before_run_hour"
        return stats
    today = local.date()
    from app.modules.purchases import flow
    sla = flow.sla_map()
    for item, req in active_items(today):
        if remaining_qty(item) <= 0:
            continue
        due = due_date_for(req, item, sla)
        if due is None:
            continue
        stats["items"] += 1
        days_left = (due - today).days
        key = stage_for(days_left, cfg)
        if key is None:
            continue
        title, body = _message(item, req, days_left)
        for uid in _recipients(item, cfg, days_left):
            exists = db.session.scalar(select(PurchaseReminderLog.id).where(
                PurchaseReminderLog.item_id == item.id, PurchaseReminderLog.stage_key == key,
                PurchaseReminderLog.user_id == uid))
            if exists:
                continue
            try:
                with db.session.begin_nested():
                    n = notifications.notify(uid, "PURCHASE_REMINDER", title, body,
                                             link=f"/procurement/purchases/flow/{req.id}")
                    db.session.add(PurchaseReminderLog(item_id=item.id, stage_key=key, user_id=uid,
                                                       notification_id=getattr(n, "id", None),
                                                       due_date=due))
                    db.session.flush()
                stats["sent"] += 1
            except IntegrityError:  # a concurrent run won the race: the unique key did its job
                continue
            except Exception:  # noqa: BLE001 - one failing recipient must not stop the others
                log.exception("delivery reminder failed for item %s user %s", item.id, uid)
    db.session.commit()
    return stats


def reset_item(item_id: int) -> None:
    """Restart this item's reminder program (clears its log)."""
    db.session.query(PurchaseReminderLog).filter(PurchaseReminderLog.item_id == item_id).delete()


def dashboard_rows(actor: User) -> list[dict]:
    """The «یادآوری موعد تحویل» block: each person sees their own items (and unassigned ones); procurement
    managers (settings permission) see all. Sorted: overdue first, then the nearest due date."""
    sees_all = S.can(actor, "settings") or S.can(actor, "manager")
    S._need(sees_all or S.can(actor, "procure"), "دسترسی به یادآوری موعد تحویل ندارید.", "permission")
    today = tehran_now().date()
    from app.modules.purchases import flow
    sla = flow.sla_map()
    rows = []
    for item, req in active_items(today):
        if remaining_qty(item) <= 0:
            continue
        if not sees_all and item.responsible_user_id not in (None, actor.id):
            continue
        due = due_date_for(req, item, sla)
        if due is None:
            continue
        days_left = (due - today).days
        who = db.session.get(User, item.responsible_user_id) if item.responsible_user_id else None
        rows.append({
            "item_id": item.id, "request_id": req.id, "request_no": req.request_no, "item_name": item.name,
            "quantity": S.num(item.quantity), "unit": item.unit,
            "delivered_quantity": S.num(item.delivered_quantity or 0), "remaining_quantity": remaining_qty(item),
            "requested_at": format_jalali(to_tehran(req.submitted_at or req.created_at).date()),
            "due_date": due.isoformat(), "due_date_jalali": format_jalali(due),
            "days_left": days_left, "band": band(days_left),
            "status": item.item_status.value, "status_label": L.ITEM_STATUS[item.item_status.value],
            "responsible_id": item.responsible_user_id, "responsible_name": who.full_name if who else None,
            "last_followup_at": None if item.last_followup_at is None else format_jalali(to_tehran(item.last_followup_at.replace(tzinfo=timezone.utc)).date()),
            "critical": days_left <= 1,
        })
    rows.sort(key=lambda r: (r["days_left"], r["request_no"]))
    return rows
