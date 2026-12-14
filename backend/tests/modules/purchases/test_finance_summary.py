"""Financial summary of a purchase item: payment plan (stages) + append-only transactions -> status/balance."""
from decimal import Decimal
from types import SimpleNamespace as NS

from app.modules.purchases import finance as F
from app.modules.purchases.models import ChequeStatus, PayMethod, StageTiming

B, A = StageTiming.BEFORE_DELIVERY, StageTiming.AFTER_DELIVERY


def _item(stages, txs=(), legacy=None, qty=10, price=1000):
    q = NS(id=1, unit_price=price, payment_method=PayMethod.CASH, payment_model=None, stages=stages, vat_rate=None)
    return NS(quotes=[q], selected_quote_id=1, quantity=qty, transactions=list(txs), payment=legacy)


def _stage(i, kind, timing, amount):
    return NS(id=i, kind=kind, timing=timing, amount=amount, due_date=None, note=None)


def _tx(stage_id, method, amount, status=None):
    return NS(stage_id=stage_id, method=method, amount=amount, cheque_status=status)


def test_advance_then_cheques_after_delivery():
    it = _item([_stage(1, PayMethod.CASH, B, 3000), _stage(2, PayMethod.CHEQUE, A, 7000)])
    s = F.summary(it)
    assert (s["status"], s["pre_open"], s["post_open"], s["balance"]) == ("UNPAID", True, True, Decimal(10000))
    assert not F.pre_covered(it)

    it.transactions = [_tx(1, PayMethod.CASH, 3000)]
    s = F.summary(it)
    assert s["status"] == "PARTIAL" and not s["pre_open"] and s["post_open"] and s["balance"] == 7000
    assert F.pre_covered(it)  # the item may go back to procurement; the rest is paid after delivery

    it.transactions += [_tx(2, PayMethod.CHEQUE, 4000, ChequeStatus.ISSUED), _tx(2, PayMethod.CHEQUE, 3000, ChequeStatus.ISSUED)]
    assert F.summary(it)["status"] == "SETTLED"


def test_bounced_cheque_reopens_its_stage():
    it = _item([_stage(1, PayMethod.CHEQUE, B, 10000)], [_tx(1, PayMethod.CHEQUE, 10000, ChequeStatus.ISSUED)])
    assert F.summary(it)["status"] == "SETTLED"
    it.transactions[0].cheque_status = ChequeStatus.BOUNCED
    s = F.summary(it)
    assert s["status"] == "UNPAID" and s["pre_open"] and s["balance"] == 10000


def test_old_single_payment_still_settles_the_derived_stage():
    legacy = _item([], legacy=NS(amount=10000))
    s = F.summary(legacy)
    assert s["status"] == "SETTLED" and F.pre_covered(legacy) and F.has_money(legacy)
    unpaid = _item([])
    assert F.summary(unpaid)["status"] == "UNPAID" and not F.pre_covered(unpaid) and not F.has_money(unpaid)
