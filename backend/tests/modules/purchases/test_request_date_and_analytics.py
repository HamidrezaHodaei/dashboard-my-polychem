"""Manual request date (warehouse) and the management analytics. Written with the code; not executed in the
authoring environment (no Flask there) -- run with pytest after installing requirements."""
from datetime import timedelta

from app.utils.jalali import tehran_today

from .test_purchase_flow import BASE, line, register, staff, world  # noqa: F401
from .test_payment_plans_and_reminders import approved_item


def test_request_date_is_manual_but_validated(client, world):
    wh = staff("warehouse")
    past = (tehran_today() - timedelta(days=5)).isoformat()
    d = register(client, wh, world, items=[line(world, 0)], request_date=past)
    assert d["request_date"] == past and d["registered_at"]          # business date kept apart from the system stamp

    future = (tehran_today() + timedelta(days=2)).isoformat()
    r = client.post(f"{BASE}/requests", json={"request_no": "X-9", "requester_unit": "تولید", "requester_name": "ع",
                                              "required_date": (tehran_today() + timedelta(days=9)).isoformat(),
                                              "request_date": future, "items": [line(world, 0)]}, headers=wh)
    assert r.status_code == 400                                       # never in the future


def test_analytics_counts_real_items(client, world):
    rid, iid, pr = approved_item(client, world, {"payment_model": "FULL_CASH"})   # now IN_FINANCE
    r = client.get(f"{BASE}/analytics", headers=pr)
    assert r.status_code == 200
    d = r.get_json()["data"]
    assert d["awaiting_payment"]["items"] == 1 and d["awaiting_payment"]["requests"] == 1
    assert sum(p["items"] for p in d["open"]["by_priority"]) == d["open"]["items"] >= 1
    # the same figure is reachable from the list (drill-down)
    lst = client.get(f"{BASE}/requests?item_status=IN_FINANCE", headers=pr).get_json()
    assert lst["meta"]["total"] == 1
