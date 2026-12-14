"""VAT on official purchases (configurable rate), staged delivery history, and requests with many items."""
from app.extensions import db
from app.modules.purchases.models import PurchaseProduct
from tests.modules.purchases.test_purchase_flow import (BASE, get, line, quote, register, staff, world)  # noqa: F401


def _to_manager(client, wh, proc, world, items=None, **q):
    d = register(client, wh, world, items or [line(world, 0, quantity=30000)])
    rid = d["id"]
    r = client.post(f"{BASE}/requests/{rid}/status", json={"status": "SOURCING"}, headers=proc)
    assert r.status_code == 200, r.get_json()
    for it in d["items"]:
        r = client.put(f"{BASE}/requests/{rid}/items/{it['id']}/supply-place", json={"supply_place": "LOCAL"}, headers=proc)
        assert r.status_code == 200
        quote(client, proc, rid, it["id"], 1000, "الف", **q)
    r = client.post(f"{BASE}/requests/{rid}/submit-to-manager", json={"item_ids": [i["id"] for i in d["items"]]}, headers=proc)
    assert r.status_code == 200, r.get_json()
    return r.get_json()["data"]


def test_vat_rate_is_configurable_and_snapshotted(client, world):
    wh, proc, admin = staff("warehouse"), staff("procure"), staff("settings", "procure")
    d = _to_manager(client, wh, proc, world, is_official=True)
    q = d["items"][0]["quotes"][0]
    assert (q["net_price"], q["vat_amount"], q["total_price"], q["vat_rate"]) == (30_000_000, 3_000_000, 33_000_000, 10)
    assert client.put(f"{BASE}/vat", json={"rate": 12}, headers=proc).status_code == 403
    assert client.put(f"{BASE}/vat", json={"rate": 101}, headers=admin).status_code in (400, 422)
    assert client.put(f"{BASE}/vat", json={"rate": 12}, headers=admin).status_code == 200
    assert get(client, proc, d["id"])["items"][0]["quotes"][0]["total_price"] == 33_000_000   # history unchanged
    new = _to_manager(client, wh, proc, world, is_official=True)
    assert new["items"][0]["quotes"][0]["total_price"] == 33_600_000
    plain = _to_manager(client, wh, proc, world)
    assert plain["items"][0]["quotes"][0]["total_price"] == 30_000_000


def test_staged_delivery_keeps_every_shipment(client, world):
    wh, proc, boss, fin = staff("warehouse"), staff("procure"), staff("manager"), staff("finance")
    d = _to_manager(client, wh, proc, world, is_official=True)
    rid, it = d["id"], d["items"][0]
    url = f"{BASE}/requests/{rid}/items/{it['id']}"
    r = client.post(f"{url}/decision", json={"action": "APPROVE", "quote_id": it["quotes"][0]["id"]}, headers=boss)
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["data"]["items"][0]["fin"]["total"] == 33_000_000
    from tests.modules.purchases.test_purchase_flow import upload
    r = client.post(f"{url}/transactions", json={"method": "CASH", "paid_date": "2026-01-01", "payment_ref": "1",
                    "receipt_file_id": upload(client, fin)}, headers=fin)
    assert r.status_code in (200, 201), r.get_json()
    assert client.post(f"{BASE}/requests/{rid}/finance-return", json={}, headers=fin).status_code == 200
    r = client.post(f"{url}/delivery", json={"quantity": 10000, "note": "محموله ۱"}, headers=wh).get_json()["data"]
    assert r["status"] == "PARTIAL_DELIVERY" and r["items"][0]["remaining_quantity"] == 20000
    assert client.post(f"{url}/delivery", json={"quantity": 25000}, headers=wh).status_code == 400
    assert client.post(f"{url}/delivery", json={"quantity": 12000}, headers=wh).status_code == 200
    r = client.post(f"{url}/status", json={"status": "DELIVERED"}, headers=wh).get_json()["data"]
    assert [x["quantity"] for x in r["items"][0]["deliveries"]] == [10000, 12000, 8000]
    assert r["status"] == "COMPLETED" and r["items"][0]["remaining_quantity"] == 0


def test_inquiry_with_many_items(client, world):
    wh, proc = staff("warehouse"), staff("procure")
    prods = [PurchaseProduct(name=f"کالا {i}", code=f"M-{i}", unit="عدد", category_id=world["cats"][0]) for i in range(40)]
    db.session.add_all(prods)
    db.session.commit()
    w = {**world, "prods": [p.id for p in prods]}
    items = [{**line(world, 0), "product_id": p} for p in w["prods"]]
    d = _to_manager(client, wh, proc, world, items=items, is_official=True)
    assert len(d["items"]) == 40 and all(i["status"] == "AWAITING_APPROVAL" for i in d["items"])
    rep = client.get(f"{BASE}/requests/{d['id']}/inquiry-report", headers=proc).get_json()["data"]
    assert len(rep["data"]["items"]) == 40 and rep["data"]["items"][39]["offers"][0]["vat_amount"] == 1000
    assert client.get(f"{BASE}/requests/{d['id']}/inquiry-report.docx", headers=proc).status_code == 200


def test_purchase_request_items_must_come_from_catalog(client, world):
    wh = staff("warehouse")
    from tests.modules.purchases.test_purchase_flow import head
    bad = line(world)
    bad.pop("product_id")
    assert client.post(f"{BASE}/requests", json=head(world, [bad]), headers=wh).status_code == 400
    assert client.post(f"{BASE}/requests", json=head(world, [{**bad, "name": "دستی"}]), headers=wh).status_code in (400, 422)
