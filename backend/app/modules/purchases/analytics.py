"""
Management analytics of the purchase flow: where the open requests are, by urgency / stage -- real counts only.

Everything is computed from the same tables as the lists (requests + items + quotes/transactions), within the same
visibility the user already has; nothing is sampled or estimated. Each figure is something the UI can drill into:
the list endpoint accepts the same filters (item_status, priority, unit, responsible_id, date_from, date_to).

  open              requests that still have an active item (not delivered / cancelled), by urgency
  inquiring         items being priced by procurement (INQUIRY) -- and those waiting for the manager's decision
  awaiting_payment  items handed to finance (IN_FINANCE), split by financial status
  in_transit        items on the road (SHIPPING)

"Urgency" of an item = its own priority, otherwise the request's.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.modules.purchases import finance as FIN
from app.modules.purchases import labels as L
from app.modules.purchases import reminders
from app.modules.purchases import services as S
from app.modules.purchases.models import ItemStatus as IS, PurchaseItem, PurchaseRequest, PurchaseStatus as PS
from app.utils.jalali import format_jalali

ACTIVE_ITEM = (IS.PENDING, IS.INQUIRY, IS.AWAITING_APPROVAL, IS.AWAITING_RECEIPT, IS.IN_FINANCE,
               IS.PAID, IS.SHIPPING)
PRIORITIES = ("NORMAL", "URGENT", "EMERGENCY")


def _prio(item: PurchaseItem, req: PurchaseRequest) -> str:
    p = item.priority or req.priority
    return p.value if hasattr(p, "value") else str(p)


def build(actor, args) -> dict:
    S.require_any(actor, ("read", "procure", "manager"))
    d1 = S._date(args.get("date_from"), "date_from", label="از تاریخ")
    d2 = S._date(args.get("date_to"), "date_to", label="تا تاریخ")
    unit = args.get("unit") or None
    resp = args.get("responsible_id", type=int) if hasattr(args, "get") else None
    sees_all = S.can(actor, "read") or S.can(actor, "manager") or S.can(actor, "settings")

    stmt = (select(PurchaseRequest).where(PurchaseRequest.deleted_at.is_(None),
                                         PurchaseRequest.status.not_in([PS.COMPLETED, PS.VOID]))
            .options(selectinload(PurchaseRequest.items).selectinload(PurchaseItem.quotes),
                     selectinload(PurchaseRequest.items).selectinload(PurchaseItem.transactions),
                     selectinload(PurchaseRequest.items).selectinload(PurchaseItem.payment)))
    if d1:
        stmt = stmt.where(PurchaseRequest.request_date >= d1)
    if d2:
        stmt = stmt.where(PurchaseRequest.request_date <= d2)
    if unit:
        stmt = stmt.where(PurchaseRequest.requester_unit == unit)
    reqs = db.session.scalars(stmt).all()

    def visible(it: PurchaseItem) -> bool:
        if resp is not None and it.responsible_user_id != resp:
            return False
        # a procurement officer sees the items they follow and the unassigned ones; managers / readers see all
        return sees_all or it.responsible_user_id in (None, actor.id)

    open_reqs: dict[str, set[int]] = {p: set() for p in PRIORITIES}
    open_items: dict[str, int] = {p: 0 for p in PRIORITIES}
    all_open_req: set[int] = set()
    inq_req, inq_items, mgr_items, mgr_req = set(), 0, 0, set()
    pay_req, pay_items, fin_split, balance = set(), 0, {"UNPAID": 0, "PARTIAL": 0, "SETTLED": 0}, 0
    ship_req, ship_rows = set(), []
    by_unit: dict[str, set[int]] = {}

    for req in reqs:
        for it in req.items:
            if it.item_status not in ACTIVE_ITEM or not visible(it):
                continue
            p = _prio(it, req)
            open_reqs.setdefault(p, set()).add(req.id)
            open_items[p] = open_items.get(p, 0) + 1
            all_open_req.add(req.id)
            if it.item_status == IS.INQUIRY:
                inq_req.add(req.id)
                inq_items += 1
                by_unit.setdefault(req.requester_unit or "—", set()).add(req.id)
            elif it.item_status == IS.AWAITING_APPROVAL:
                mgr_req.add(req.id)
                mgr_items += 1
            elif it.item_status == IS.IN_FINANCE:
                pay_req.add(req.id)
                pay_items += 1
                s = FIN.summary(it)
                if s is not None:
                    fin_split[s["status"]] += 1
                    balance += float(s["balance"])
            elif it.item_status == IS.SHIPPING:
                ship_req.add(req.id)
                ship_rows.append({"request_id": req.id, "request_no": req.request_no, "item": it.name,
                                  "unit": req.requester_unit, "due_date_jalali": (lambda d: format_jalali(d) if d else None)(reminders.due_date_for(req, it)),
                                  "priority": p, "priority_label": L.FLOW_PRIORITY.get(p, p)})
    return {
        "filters": {"date_from": args.get("date_from"), "date_to": args.get("date_to"), "unit": unit, "responsible_id": resp},
        "open": {
            "requests": len(all_open_req),
            "items": sum(open_items.values()),
            "by_priority": [{"value": p, "label": L.FLOW_PRIORITY[p], "requests": len(open_reqs.get(p, ())), "items": open_items.get(p, 0)}
                            for p in PRIORITIES],
        },
        "inquiring": {"requests": len(inq_req), "items": inq_items, "awaiting_manager_requests": len(mgr_req),
                      "awaiting_manager_items": mgr_items,
                      "by_unit": sorted(({"unit": u, "requests": len(v)} for u, v in by_unit.items()), key=lambda x: -x["requests"])[:8]},
        "awaiting_payment": {"requests": len(pay_req), "items": pay_items, "balance": round(balance),
                             "by_status": [{"value": k, "label": L.FIN_STATUS[k], "items": v} for k, v in fin_split.items() if k != "SETTLED" or v]},
        "in_transit": {"requests": len(ship_req), "items": len(ship_rows), "rows": ship_rows[:30]},
    }
