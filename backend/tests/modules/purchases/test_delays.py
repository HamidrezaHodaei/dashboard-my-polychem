"""تأخیر مالی / تأخیر کلی, and the mandatory reason for a payment made after the delivery deadline."""
from datetime import timedelta

from app.extensions import db
from app.modules.purchases.models import PurchaseItem, PurchasePaymentDelay, PurchaseRequest
from app.utils.jalali import format_jalali, tehran_today
from tests.modules.purchases.test_local_receipt_first_and_stages import approve, item, people, post, to_sourcing
from tests.modules.purchases.test_purchase_flow import get, upload, world  # noqa: F401


def age(rid, days):
    """Pretend the request was registered and approved `days` ago."""
    req = db.session.get(PurchaseRequest, rid)
    req.submitted_at -= timedelta(days=days)
    for it in req.items:
        if it.finance_entered_at:
            it.finance_entered_at -= timedelta(days=days - 1)
    db.session.commit()


def cash(client, fin, day=None, **extra):
    return {"method": "CASH", "paid_date": format_jalali(day or tehran_today()), "payment_ref": "T-9",
            "receipt_file_id": upload(client, fin), **extra}


def test_late_payment_needs_a_reason_and_keeps_it(client, world):
    wh, pr, mg, fin = people()
    rid, iid = to_sourcing(client, world, wh, pr)
    d = approve(client, pr, mg, rid, iid)
    assert item(d, iid)["finance_delay"]["active"] and d["delays"]["overall_hours"] == 0
    age(rid, 60)
    d = get(client, pr, rid)
    assert d["delays"]["overall_hours"] > 0 and d["delays"]["finance"]["active"]
    assert d["delays"]["finance"]["elapsed_hours"] > d["delays"]["finance"]["after_deadline_hours"] > 0
    url = f"/requests/{rid}/items/{iid}/payment"
    for bad in ({}, {"delay_reason": "  "}):
        r = client.post(f"/api/purchases/flow{url}", headers=fin, json=cash(client, fin, **bad))
        assert r.status_code == 400 and "delay_reason" in str(r.get_json())
    assert db.session.query(PurchasePaymentDelay).count() == 0
    assert item(get(client, pr, rid), iid)["has_payment"] is False
    post(client, fin, url, cash(client, fin, delay_reason="کمبود نقدینگی"))
    post(client, fin, f"/requests/{rid}/finance-return", {})          # reason already there
    d = get(client, pr, rid)                                          # procurement sees it, after the status changed
    it = item(d, iid)
    [rec] = it["payment_delays"]
    assert rec["reason"] == "کمبود نقدینگی" and rec["delay_days"] > 0 and rec["recorded_by_name"] and rec["recorded_at"]
    assert it["finance_delay"]["active"] is False and it["finance_delay"]["left_at"]
    assert any("کمبود نقدینگی" in (e["note"] or "") for e in d["events"])
    assert item(get(client, wh, rid), iid)["payment_delays"] == []
    listed = client.get("/api/purchases/flow/requests?queue=open", headers=pr).get_json()["data"]
    assert listed[0]["delays"]["overall_hours"] > 0 and listed[0]["delays"]["finance"]["elapsed_hours"] > 0


def test_payment_dated_before_the_deadline_needs_none(client, world):
    wh, pr, mg, fin = people()
    rid, iid = to_sourcing(client, world, wh, pr)
    approve(client, pr, mg, rid, iid)
    age(rid, 60)
    post(client, fin, f"/requests/{rid}/items/{iid}/payment", cash(client, fin, day=tehran_today() - timedelta(days=59)))
    post(client, fin, f"/requests/{rid}/finance-return", {})
    assert db.session.query(PurchasePaymentDelay).count() == 0


def test_payment_recorded_earlier_without_reason_is_asked_at_hand_back(client, world):
    wh, pr, mg, fin = people()
    rid, iid = to_sourcing(client, world, wh, pr)
    approve(client, pr, mg, rid, iid)
    post(client, fin, f"/requests/{rid}/items/{iid}/payment", cash(client, fin))
    age(rid, 60)                                    # the deadline is now long before the payment date
    assert item(get(client, fin, rid), iid)["return_needs_reason"] is True
    post(client, fin, f"/requests/{rid}/finance-return", {}, 400)
    assert db.session.get(PurchaseItem, iid).item_status.value == "IN_FINANCE"
    post(client, fin, f"/requests/{rid}/finance-return", {"delay_reason": "تأیید دیرهنگام"})
    assert db.session.query(PurchasePaymentDelay).count() == 1
