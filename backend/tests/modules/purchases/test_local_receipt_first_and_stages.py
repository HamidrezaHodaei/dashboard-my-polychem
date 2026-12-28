"""«رسید انبار ← امور مالی» for local purchases, staged purchase (خرید مرحله‌ای), and the grand total data."""
from tests.modules.purchases.test_purchase_flow import (  # noqa: F401  (world is a fixture)
    BASE, by_name, get, line, quote, register, staff, upload, world,
)


def people():
    return staff("warehouse"), staff("procure", "read"), staff("manager"), staff("finance")


def post(client, h, url, body, code=200):
    r = client.post(f"{BASE}{url}", json=body, headers=h)
    assert r.status_code == code, r.get_json()
    return r.get_json().get("data")


def put(client, h, url, body, code=200):
    r = client.put(f"{BASE}{url}", json=body, headers=h)
    assert r.status_code == code, r.get_json()
    return r.get_json().get("data")


def to_sourcing(client, world, wh, pr, quantity=10, prod=0):
    d = register(client, wh, world, items=[line(world, prod, quantity=quantity)])
    rid = d["id"]
    post(client, pr, f"/requests/{rid}/status", {"status": "SOURCING"})
    return rid, d["items"][0]["id"]


def approve(client, pr, mg, rid, iid, price=100, place="LOCAL", receipt_first=None, **q):
    body = {"supply_place": place}
    if receipt_first is not None:
        body["receipt_first"] = receipt_first
    put(client, pr, f"/requests/{rid}/items/{iid}/supply-place", body)
    d = quote(client, pr, rid, iid, price, "الف", **q)
    qid = next(i for i in d["items"] if i["id"] == iid)["quotes"][0]["id"]
    post(client, pr, f"/requests/{rid}/submit-to-manager", {"item_ids": [iid]})
    return post(client, mg, f"/requests/{rid}/items/{iid}/decision", {"action": "APPROVE", "quote_id": qid})


def item(d, iid):
    return next(i for i in d["items"] if i["id"] == iid)


def cash(client, fin):
    return {"method": "CASH", "paid_date": "1405/09/01", "payment_ref": "T-1", "receipt_file_id": upload(client, fin)}


def test_local_receipt_first_full_path(client, world):
    wh, pr, mg, fin = people()
    rid, iid = to_sourcing(client, world, wh, pr)
    d = approve(client, pr, mg, rid, iid, receipt_first=True)
    assert item(d, iid)["status"] == "AWAITING_RECEIPT" and d["status"] == "FOLLOW_UP"
    # finance has nothing to do yet
    post(client, fin, f"/requests/{rid}/items/{iid}/payment", cash(client, fin), 409)
    # goods arrive without the receipt document: still not finance's turn
    d = post(client, pr, f"/requests/{rid}/items/{iid}/status", {"status": "DELIVERED"})
    it = item(get(client, pr, rid), iid)
    assert it["status"] == "AWAITING_RECEIPT" and it["receipt_missing"] and it["can"]["upload_receipt"]
    assert not it["can"]["deliver"] and it["timing"]["delivered"]
    d = post(client, wh, f"/requests/{rid}/items/{iid}/receipt", {"file_id": upload(client, wh)})
    d = get(client, pr, rid)
    assert item(d, iid)["status"] == "IN_FINANCE" and d["status"] == "REFERRED_FINANCE"
    # the line cannot close before a payment exists
    post(client, fin, f"/requests/{rid}/finance-return", {}, 400)
    post(client, fin, f"/requests/{rid}/items/{iid}/payment", cash(client, fin))
    post(client, fin, f"/requests/{rid}/finance-return", {})
    d = get(client, pr, rid)
    assert item(d, iid)["status"] == "DELIVERED" and d["status"] == "COMPLETED"


def test_receipt_with_the_delivery_and_partial_shipments(client, world):
    wh, pr, mg, fin = people()
    rid, iid = to_sourcing(client, world, wh, pr)
    approve(client, pr, mg, rid, iid, receipt_first=True)
    post(client, wh, f"/requests/{rid}/items/{iid}/delivery", {"quantity": 4})
    assert item(get(client, pr, rid), iid)["status"] == "AWAITING_RECEIPT"
    post(client, wh, f"/requests/{rid}/items/{iid}/delivery", {"quantity": 6, "file_id": upload(client, wh)})
    assert item(get(client, pr, rid), iid)["status"] == "IN_FINANCE"


def test_stuck_finance_item_can_switch_order_and_others_are_untouched(client, world):
    wh, pr, mg, fin = people()
    rid, iid = to_sourcing(client, world, wh, pr)
    d = approve(client, pr, mg, rid, iid)                       # default: finance first, as before
    assert item(d, iid)["status"] == "IN_FINANCE"
    d = put(client, pr, f"/requests/{rid}/items/{iid}/supply-place", {"supply_place": "LOCAL", "receipt_first": True})
    assert item(d, iid)["status"] == "AWAITING_RECEIPT"
    d = put(client, pr, f"/requests/{rid}/items/{iid}/supply-place", {"supply_place": "LOCAL", "receipt_first": False})
    assert item(d, iid)["status"] == "IN_FINANCE"
    post(client, fin, f"/requests/{rid}/items/{iid}/payment", cash(client, fin))
    put(client, pr, f"/requests/{rid}/items/{iid}/supply-place", {"supply_place": "LOCAL", "receipt_first": True}, 409)
    # a non-local purchase ignores the flag
    rid2, iid2 = to_sourcing(client, world, wh, pr)
    d = approve(client, pr, mg, rid2, iid2, place="NON_LOCAL", receipt_first=True)
    assert item(d, iid2)["status"] == "IN_FINANCE" and item(d, iid2)["receipt_first"] is False


def test_staged_purchase_like_request_189(client, world):
    wh, pr, mg, fin = people()
    rid, first = to_sourcing(client, world, wh, pr, quantity=30000, prod=1)
    url = f"/requests/{rid}/items"
    put(client, pr, f"{url}/{first}/stage-quantity", {"quantity": 30001}, 400)          # never above the request
    put(client, wh, f"{url}/{first}/stage-quantity", {"quantity": 10000}, 403)
    d = put(client, pr, f"{url}/{first}/stage-quantity", {"quantity": 10000})
    assert [i["quantity"] for i in d["items"]] == [10000, 20000] and d["items_count"] == 1
    second = d["items"][1]["id"]

    d = approve(client, pr, mg, rid, first, price=50, place="NON_LOCAL")
    assert item(d, first)["selected_total"] == 500000                                    # only this stage's volume
    put(client, pr, f"{url}/{first}/stage-quantity", {"quantity": 20000}, 409)           # locked after the manager
    d = put(client, pr, f"{url}/{second}/stage-quantity", {"quantity": 10000})
    third = d["items"][2]["id"]
    st = item(d, second)["stage"]
    assert st["stage_no"] == 2 and st["requested_quantity"] == 30000 and st["purchased_before"] == 10000
    assert st["remaining_quantity"] == 20000 and item(d, third)["quantity"] == 10000
    # changing the current stage moves the difference to / from the remainder, the total stays 30000
    put(client, pr, f"{url}/{second}/stage-quantity", {"quantity": 20001}, 400)
    d = put(client, pr, f"{url}/{second}/stage-quantity", {"quantity": 20000})
    assert [i["quantity"] for i in d["items"]] == [10000, 20000]
    d = put(client, pr, f"{url}/{second}/stage-quantity", {"quantity": 5000})
    assert sum(i["quantity"] for i in d["items"]) == 30000

    # the first stage runs to the end; the request stays open for the rest
    post(client, fin, f"{url}/{first}/payment", cash(client, fin))
    post(client, fin, f"/requests/{rid}/finance-return", {})
    post(client, pr, f"{url}/{first}/status", {"status": "DELIVERED"})
    d = get(client, pr, rid)
    assert d["status"] == "PARTIAL_DELIVERY"


def test_cancelled_stage_returns_to_remainder_and_payment_plan_follows_volume(client, world):
    wh, pr, mg, fin = people()
    rid, first = to_sourcing(client, world, wh, pr, quantity=300)
    url = f"/requests/{rid}/items"
    stages = [{"kind": "CASH", "timing": "BEFORE_DELIVERY", "amount": 9000},
              {"kind": "CASH", "timing": "AFTER_DELIVERY", "amount": 21000}]
    quote(client, pr, rid, first, 100, "الف", payment_model="STAGED", stages=stages)
    d = put(client, pr, f"{url}/{first}/stage-quantity", {"quantity": 100})
    q = item(d, first)["quotes"][0]
    assert q["total_price"] == 10000 and [s["amount"] for s in q["stages"]] == [3000, 7000]
    rest = d["items"][1]["id"]
    d = post(client, pr, f"{url}/{first}/status", {"status": "CANCELLED", "note": "لغو مرحله"})
    assert item(d, rest)["quantity"] == 300 and item(d, rest)["stage"]["requested_quantity"] == 300
    # cancelling the remainder itself means "do not buy it"
    d = post(client, pr, f"{url}/{rest}/status", {"status": "CANCELLED", "note": "نیاز نیست"})
    assert len(d["items"]) == 2 and item(d, rest)["stage"]["remaining_quantity"] == 0


def test_inquiry_report_covers_all_items(client, world):
    wh, pr, _, _ = people()
    d = register(client, wh, world, items=[line(world, 0) for _ in range(7)])
    rid = d["id"]
    post(client, pr, f"/requests/{rid}/status", {"status": "SOURCING"})
    for it in d["items"]:
        quote(client, pr, rid, it["id"], 100, "الف")
    r = client.get(f"/api/purchases/flow/requests/{rid}/inquiry-report", headers=pr).get_json()["data"]
    assert len(r["data"]["items"]) == 7
    doc = client.get(f"/api/purchases/flow/requests/{rid}/inquiry-report.docx", headers=pr)
    assert doc.status_code == 200
