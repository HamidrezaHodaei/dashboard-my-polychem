"""
Financial summary of ONE purchase item (flow v2) -- derived, never stored, so it can not drift from the facts.

Facts:    the selected quotation (price x quantity = total) with its payment plan (stages), and the append-only
          money movements finance recorded (`purchase_item_transactions`; the old single `purchase_item_payments`
          row of items paid before the staged model counts as one movement that settles the derived stage).
Derived:  covered amount, balance, per-stage progress, status (UNPAID / PARTIAL / SETTLED), and the two questions
          the workflow asks: is everything due BEFORE delivery covered?  is anything still open AFTER delivery?

A cheque counts as covered while it is ISSUED or CLEARED; a BOUNCED / CANCELLED cheque stops counting, which
reopens its stage automatically.
"""
from decimal import Decimal, ROUND_HALF_UP

from app.modules.purchases import labels as L
from app.utils.jalali import format_jalali
from app.modules.purchases import services as S
from app.modules.purchases.models import ChequeStatus, PayMethod, PurchaseItem, PurchaseItemQuote, StageTiming

ZERO = Decimal(0)
_LIVE = (ChequeStatus.ISSUED, ChequeStatus.CLEARED)


def _amt(v) -> Decimal:
    return S._dec(v) or ZERO


def quote_amounts(q: PurchaseItemQuote, quantity) -> tuple[Decimal, Decimal, Decimal]:
    """(net, VAT, payable) of a quotation in whole rials. THE one place a quotation is priced."""
    one = Decimal(1)
    net = (_amt(q.unit_price) * _amt(quantity)).quantize(one, ROUND_HALF_UP)
    vat = (net * _amt(q.vat_rate) / 100).quantize(one, ROUND_HALF_UP)
    return net, vat, net + vat


def gross_unit(q: PurchaseItemQuote) -> Decimal:
    """Unit price including VAT: what quotations are compared by."""
    return _amt(q.unit_price) * (100 + _amt(q.vat_rate)) / 100


def selected_quote(it: PurchaseItem) -> PurchaseItemQuote | None:
    return next((q for q in it.quotes if q.id == it.selected_quote_id), None)


def counts(tx) -> bool:
    """Does this movement count as money covered? (a bounced / cancelled cheque does not)"""
    return tx.method == PayMethod.CASH or tx.cheque_status in _LIVE


def has_persisted_plan(q: PurchaseItemQuote | None) -> bool:
    return q is not None and bool(q.stages)


def _plan(q: PurchaseItemQuote, total: Decimal) -> list[dict]:
    if q.stages:
        return [{"id": s.id, "kind": s.kind, "timing": s.timing, "amount": _amt(s.amount),
                 "due_date": s.due_date, "note": s.note} for s in q.stages]
    # a quotation saved before payment plans existed: one stage for the whole amount, by its single method
    return [{"id": None, "kind": q.payment_method or PayMethod.CASH, "timing": StageTiming.BEFORE_DELIVERY,
             "amount": total, "due_date": None, "note": None}]


def summary(it: PurchaseItem) -> dict | None:
    q = selected_quote(it)
    if q is None:
        return None
    total = quote_amounts(q, it.quantity)[2]
    plan = _plan(q, total)
    legacy = _amt(it.payment.amount) if it.payment is not None else ZERO

    by_stage: dict[int | None, Decimal] = {}
    cash = cheque_live = cheque_cleared = ZERO
    for tx in it.transactions:
        if not counts(tx):
            continue
        by_stage[tx.stage_id] = by_stage.get(tx.stage_id, ZERO) + _amt(tx.amount)
        if tx.method == PayMethod.CASH:
            cash += _amt(tx.amount)
        else:
            cheque_live += _amt(tx.amount)
            if tx.cheque_status == ChequeStatus.CLEARED:
                cheque_cleared += _amt(tx.amount)
    if legacy:
        cash += legacy

    stages = []
    for s in plan:
        covered = by_stage.get(s["id"], ZERO) + (legacy if s["id"] is None else ZERO)
        remaining = max(s["amount"] - covered, ZERO)
        stages.append({**s, "covered": covered, "remaining": remaining, "done": remaining == ZERO})
    covered_total = cash + cheque_live
    balance = max(total - covered_total, ZERO)
    status = "SETTLED" if total > 0 and balance == ZERO else ("PARTIAL" if covered_total > 0 else "UNPAID")
    model = q.payment_model.value if q.payment_model else None
    return {
        "total": total, "covered": covered_total, "balance": balance, "status": status, "model": model,
        "cash_paid": cash, "cheque_live": cheque_live, "cheque_cleared": cheque_cleared,
        "cheque_pending": cheque_live - cheque_cleared, "stages": stages,
        "pre_open": any(not s["done"] and s["timing"] == StageTiming.BEFORE_DELIVERY for s in stages),
        "post_open": any(not s["done"] and s["timing"] == StageTiming.AFTER_DELIVERY for s in stages),
    }


def pre_covered(it: PurchaseItem) -> bool:
    """Everything due before delivery is covered -> the item may be handed back to procurement as PAID."""
    s = summary(it)
    return s is not None and not s["pre_open"] and (s["covered"] > 0 or not any(
        x["timing"] == StageTiming.BEFORE_DELIVERY for x in s["stages"]))


def has_money(it: PurchaseItem) -> bool:
    """Any payment recorded at all (blocks cancelling the item)."""
    return it.payment is not None or any(counts(t) for t in it.transactions)


def out(s: dict | None) -> dict | None:
    """JSON form of summary()."""
    if s is None:
        return None
    return {
        "total": S.num(s["total"]), "covered": S.num(s["covered"]), "balance": S.num(s["balance"]),
        "status": s["status"], "status_label": L.FIN_STATUS[s["status"]],
        "model": s["model"], "model_label": L.PAY_MODEL.get(s["model"]) if s["model"] else None,
        "cash_paid": S.num(s["cash_paid"]), "cheque_issued": S.num(s["cheque_live"]),
        "cheque_cleared": S.num(s["cheque_cleared"]), "cheque_pending": S.num(s["cheque_pending"]),
        "pre_open": s["pre_open"], "post_open": s["post_open"],
        "stages": [{
            "id": x["id"], "kind": x["kind"].value, "kind_label": L.PAY_METHOD[x["kind"].value],
            "timing": x["timing"].value, "timing_label": L.STAGE_TIMING[x["timing"].value],
            "amount": S.num(x["amount"]), "covered": S.num(x["covered"]), "remaining": S.num(x["remaining"]),
            "done": x["done"], "due_date": x["due_date"].isoformat() if x["due_date"] else None,
            "due_date_jalali": format_jalali(x["due_date"]) if x["due_date"] else None, "note": x["note"],
        } for x in s["stages"]],
    }
