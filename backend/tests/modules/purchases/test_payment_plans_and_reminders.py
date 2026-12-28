"""Staged payment plans (quotation -> finance transactions) and the delivery-countdown reminders.

NOTE: written alongside the code but not executed in the authoring environment (no Flask / SQLAlchemy there);
run `pytest tests/modules/purchases/test_payment_plans_and_reminders.py` after `pip install -r requirements.txt`.
"""
from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.modules.notifications.models import Notification
from app.modules.purchases import flow, reminders
from app.modules.purchases import services as S
from app.modules.purchases.models import PurchaseItem, PurchaseReminderLog, PurchaseRequest
from app.utils.jalali import tehran_today

from .test_purchase_flow import BASE, by_name, get, line, register, staff, upload, world  # noqa: F401


def approved_item(client, world, plan: dict, price=1000):
    """One item (quantity 10) taken to IN_FINANCE with the given payment plan."""
    wh, pr, mg = staff("warehouse"), staff("procure", "read"), staff("manager")
    d = register(client, wh, world, items=[line(world, 0)])
    rid, iid = d["id"], d["items"][0]["id"]
    client.post(f"{BASE}/requests/{rid}/status", json={"status": "SOURCING"}, headers=pr)
    client.put(f"{BASE}/requests/{rid}/items/{iid}/supply-place", json={"supply_place": "LOCAL"}, headers=pr)
    r = client.post(f"{BASE}/requests/{rid}/items/{iid}/quotes",
                    json={"supplier_name": "فروشنده", "unit_price": price, "delivery_days": 12, **plan}, headers=pr)
    assert r.status_code == 201, r.get_json()
    qid = r.get_json()["data"]["items"][0]["quotes"][0]["id"]
    client.post(f"{BASE}/requests/{rid}/submit-to-manager", json={"item_ids": [iid]}, headers=pr)
    r = client.post(f"{BASE}/requests/{rid}/items/{iid}/decision", json={"action": "APPROVE", "quote_id": qid}, headers=mg)
    assert r.status_code == 200, r.get_json()
    return rid, iid, pr


# ── payment plans ────────────────────────────────────────────────────
def test_staged_plan_total_must_match_and_finance_follows_it(client, world):
    # total = 10 x 1000 = 10,000: the stages must add up exactly
    wh, pr = staff("warehouse"), staff("procure", "read")
    d = register(client, wh, world, items=[line(world, 0)])
    rid, iid = d["id"], d["items"][0]["id"]
    client.post(f"{BASE}/requests/{rid}/status", json={"status": "SOURCING"}, headers=pr)
    bad = {"supplier_name": "ف", "unit_price": 1000, "payment_model": "STAGED",
           "stages": [{"kind": "CASH", "amount": 3000}, {"kind": "CASH", "timing": "AFTER_DELIVERY", "amount": 6000}]}
    assert client.post(f"{BASE}/requests/{rid}/items/{iid}/quotes", json=bad, headers=pr).status_code == 400

    plan = {"payment_model": "STAGED", "stages": [
        {"kind": "CASH", "timing": "BEFORE_DELIVERY", "amount": 3000},
        {"kind": "CHEQUE", "timing": "AFTER_DELIVERY", "amount": 7000}]}
    rid, iid, pr = approved_item(client, world, plan)
    fin = staff("finance", "read")
    item = by_name(get(client, fin, rid), "رزین PP")
    assert item["fin"]["status"] == "UNPAID" and item["fin"]["balance"] == 10000
    s_cash, s_chq = item["fin"]["stages"][0]["id"], item["fin"]["stages"][1]["id"]

    # the after-delivery stage cannot be paid before delivery; amount cannot exceed the stage
    chq = {"stage_id": s_chq, "method": "CHEQUE", "amount": 7000, "cheque_no": "55", "cheque_file_id": upload(client, fin),
           "cheque_issue_date": "1405/09/01", "cheque_due_date": "1405/10/01"}
    assert client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions", json=chq, headers=fin).status_code == 400
    pay = {"stage_id": s_cash, "method": "CASH", "amount": 4000, "paid_date": "1405/09/01", "payment_ref": "T1",
           "receipt_file_id": upload(client, fin)}
    assert client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions", json=pay, headers=fin).status_code == 400  # > 3000
    pay.update(amount=3000, receipt_file_id=upload(client, fin))
    r = client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions", json=pay, headers=fin)
    assert r.status_code == 201, r.get_json()
    item = by_name(r.get_json()["data"], "رزین PP")
    assert item["fin"]["status"] == "PARTIAL" and item["fin"]["balance"] == 7000 and item["fin"]["pre_open"] is False

    # everything due BEFORE delivery is covered -> finance hands the item back as PAID; the rest stays open
    d = client.post(f"{BASE}/requests/{rid}/finance-return", json={}, headers=fin).get_json()["data"]
    assert by_name(d, "رزین PP")["status"] == "PAID"
    assert by_name(d, "رزین PP")["fin"]["post_open"] is True
    # history is append-only: the cash movement is still listed
    assert len(by_name(d, "رزین PP")["transactions"]) == 1


def test_bounced_cheque_reopens_the_balance(client, world):
    plan = {"payment_model": "CHEQUE", "stages": [{"kind": "CHEQUE", "amount": 10000}]}
    rid, iid, pr = approved_item(client, world, plan)
    fin = staff("finance", "read")
    stage = by_name(get(client, fin, rid), "رزین PP")["fin"]["stages"][0]["id"]
    body = {"stage_id": stage, "method": "CHEQUE", "amount": 10000, "cheque_no": "9", "cheque_file_id": upload(client, fin),
            "cheque_issue_date": "1405/09/01", "cheque_due_date": "1405/10/01"}
    d = client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions", json=body, headers=fin).get_json()["data"]
    tx = by_name(d, "رزین PP")["transactions"][0]
    assert by_name(d, "رزین PP")["fin"]["status"] == "SETTLED"
    d = client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions/{tx['id']}/cheque-status",
                    json={"status": "BOUNCED"}, headers=fin).get_json()["data"]
    assert by_name(d, "رزین PP")["fin"]["status"] == "UNPAID" and by_name(d, "رزین PP")["fin"]["balance"] == 10000
    # a finished cheque status can't be changed again
    assert client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions/{tx['id']}/cheque-status",
                       json={"status": "CLEARED"}, headers=fin).status_code == 400


def test_only_finance_records_money(client, world):
    rid, iid, pr = approved_item(client, world, {"payment_model": "FULL_CASH"})
    assert client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions", json={"method": "CASH"}, headers=pr).status_code == 403


# ── delivery reminders ───────────────────────────────────────────────
def _set_due(iid, days_from_today):
    """موعد تحویل is the SLA deadline (registration + the priority's allowed time), so move the registration
    moment until that deadline falls `days_from_today` days from now."""
    item = db.session.get(PurchaseItem, iid)
    req = db.session.get(PurchaseRequest, item.request_id)
    pr = (item.priority or flow.PurchasePriority.NORMAL).value
    amount, unit = flow.sla_map().get(pr, flow.DEFAULT_SLA[pr])
    req.submitted_at = S._now() - flow._delta(amount, unit) + timedelta(days=days_from_today)
    item.delivery_deadline_at = None      # a delivered line keeps its deadline; this helper moves time on purpose
    db.session.commit()
    assert reminders.due_date_for(req, item) == tehran_today() + timedelta(days=days_from_today)


def _count(iid):
    return db.session.query(PurchaseReminderLog).filter_by(item_id=iid).count()


def test_stage_and_band_rules():
    class Cfg:
        offsets = [10, 5, 3, 2, 1, 0]
        overdue_every_days = 1
    assert reminders.stage_for(10, Cfg) == "D10" and reminders.stage_for(3, Cfg) == "D3"
    assert reminders.stage_for(4, Cfg) == "D3"        # missed day: the tightest crossed offset (never 'D5' twice)
    assert reminders.stage_for(11, Cfg) is None        # not due yet
    assert reminders.stage_for(-2, Cfg) == "OVER2"
    assert [reminders.band(n) for n in (9, 5, 2, 0, -1)] == ["normal", "yellow", "orange", "red", "overdue"]


def test_reminders_fire_once_per_stage_and_restart_on_new_due_date(client, world):
    rid, iid, pr = approved_item(client, world, {"payment_model": "FULL_CASH"})
    me = db.session.get(PurchaseItem, iid).responsible_user_id
    assert me is not None                              # the officer who sent it to the manager follows it up

    _set_due(iid, 10)
    assert reminders.run()["sent"] >= 1
    n = _count(iid)
    assert reminders.run()["sent"] == 0 and _count(iid) == n        # a second cron run creates nothing

    _set_due(iid, 5)                                   # next day of the program
    assert reminders.run()["sent"] >= 1

    # the date is no longer separately editable: reminders follow the SLA deadline only
    r = client.put(f"{BASE}/requests/{rid}/items/{iid}/delivery-due", json={"due_date": (tehran_today() + timedelta(days=10)).isoformat()}, headers=pr)
    assert r.status_code == 409

    # a restarted program (log cleared) sends the current stage again
    reminders.reset_item(iid)
    db.session.commit()
    assert _count(iid) == 0 and reminders.run()["sent"] >= 1


def test_full_delivery_stops_reminders_and_partial_delivery_continues(client, world):
    rid, iid, pr = approved_item(client, world, {"payment_model": "FULL_CASH"})
    fin = staff("finance", "read")
    stage = by_name(get(client, fin, rid), "رزین PP")["fin"]["stages"][0]["id"]
    client.post(f"{BASE}/requests/{rid}/items/{iid}/transactions", headers=fin, json={
        "stage_id": stage, "method": "CASH", "amount": 10000, "paid_date": "1405/09/01", "payment_ref": "T", "receipt_file_id": upload(client, fin)})
    client.post(f"{BASE}/requests/{rid}/finance-return", json={}, headers=fin)

    _set_due(iid, 1)
    d = client.post(f"{BASE}/requests/{rid}/items/{iid}/delivery", json={"quantity": 4}, headers=pr).get_json()["data"]
    item = by_name(d, "رزین PP")
    assert item["status"] != "DELIVERED" and item["remaining_quantity"] == 6
    assert reminders.run()["sent"] >= 1                 # still running for the remaining quantity

    client.post(f"{BASE}/requests/{rid}/items/{iid}/delivery", json={"quantity": 6}, headers=pr)
    assert by_name(get(client, pr, rid), "رزین PP")["status"] == "DELIVERED"
    before = db.session.query(Notification).count()
    _set_due(iid, 0)
    reminders.run()
    assert db.session.query(Notification).count() == before     # delivered -> no more reminders


def test_new_responsible_gets_the_current_stage(client, world):
    rid, iid, pr = approved_item(client, world, {"payment_model": "FULL_CASH"})
    _set_due(iid, 3)
    reminders.run()
    other = staff("procure")
    from app.core.users.models import User
    uid = db.session.query(User).order_by(User.id.desc()).first().id
    r = client.put(f"{BASE}/requests/{rid}/items/{iid}/responsible", json={"user_id": uid}, headers=pr)
    assert r.status_code == 200
    assert reminders.run()["sent"] >= 1                 # the new person has no log row yet -> receives it
    assert db.session.query(PurchaseReminderLog).filter_by(item_id=iid, user_id=uid).count() == 1
