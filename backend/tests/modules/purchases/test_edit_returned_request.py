"""Editing a returned request must keep lines whose catalog product no longer supplies a group / unit."""
from app.extensions import db
from app.modules.purchases.models import PurchaseProduct
from app.modules.suppliers.models import SupplierCategory
from tests.modules.purchases.test_local_receipt_first_and_stages import people, post
from tests.modules.purchases.test_purchase_flow import get, line, register, world  # noqa: F401


def returned(client, world):
    wh, pr, _, _ = people()
    d = register(client, wh, world, items=[line(world, 0)])
    post(client, pr, f"/requests/{d['id']}/status", {"status": "RETURNED", "note": "اصلاح شود"})
    return wh, d


def resubmit(client, wh, d, quantity=5):
    """Exactly what the edit form sends: the product, but neither group nor unit."""
    keys = ("id", "product_id", "current_stock", "reorder_point", "request_type", "purchase_subject", "priority")
    body = {"request_no": d["request_no"], "requester_unit": d["requester_unit"], "requester_name": d["requester_name"],
            "request_date": d["request_date"], "required_date": d["required_date"],
            "items": [{**{k: i[k] for k in keys}, "quantity": quantity} for i in d["items"]]}
    return client.put(f"/api/purchases/flow/requests/{d['id']}", json=body, headers=wh)


def check(client, wh, d):
    r = resubmit(client, wh, d)
    assert r.status_code == 200, r.get_json()
    after = get(client, wh, d["id"])["items"][0]
    before = d["items"][0]
    assert (after["category_id"], after["category_name"], after["unit"]) == (
        before["category_id"], before["category_name"], before["unit"])
    assert after["quantity"] == 5


def test_product_without_group_or_unit_any_more(client, world):
    wh, d = returned(client, world)
    p = db.session.get(PurchaseProduct, d["items"][0]["product_id"])
    p.category_id, p.unit = None, None
    db.session.commit()
    check(client, wh, d)


def test_group_deactivated_after_registration(client, world):
    wh, d = returned(client, world)
    db.session.get(SupplierCategory, d["items"][0]["category_id"]).is_active = False
    db.session.commit()
    check(client, wh, d)
