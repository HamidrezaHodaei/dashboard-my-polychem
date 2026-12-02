"""«درخواست پرداخت» permission row in the matrix + «درخواست تغییر اطلاعات» of a purchase request.

NOTE: written alongside the change but not executed in the authoring environment (no SQLAlchemy / Flask there);
run `pytest tests/modules/purchases/test_payment_request_access_and_change_request.py` after `pip install -r requirements.txt`.
"""
from app.core.authorization.models import ScopeType
from app.extensions import db
from app.permissions.matrix import ensure_registry_permissions
from app.permissions.registry import MATRIX_MODULES
from app.permissions.service import has_permission
from tests.core4.factories import assign_role, auth_headers, grant_role_permission, make_role, make_user
from tests.modules.purchases.test_purchase_flow import BASE, get, head, line, register, staff, world  # noqa: F401

ADMIN_KEYS = ("core.user.read", "core.user.update", "core.permission.update", "core.role.read", "core.role.update",
              "procurement.purchase.finance")


# ── 2. permission row ────────────────────────────────────────────────
def test_payment_request_is_its_own_matrix_row_and_maps_to_the_finance_permission():
    rows = {m.key: m for m in MATRIX_MODULES}
    row = rows["procurement.payment_request"]
    assert row.actions == ("finance",)                       # no Read/Create/Edit/Delete boxes
    assert row.permission_key("finance") == "procurement.purchase.finance"
    assert "finance" not in rows["procurement.purchase"].actions   # one place only


def test_admin_enables_and_disables_payment_request_per_finance_user(client, app):
    with app.app_context():
        perms = ensure_registry_permissions()
        admin, role = make_user(), make_role()
        assign_role(admin, role)
        for key in ADMIN_KEYS:
            grant_role_permission(role, perms[key], ScopeType.GLOBAL)
        fin_a, fin_b = make_user(), make_user()
        db.session.commit()
        h, a_id, b_id = auth_headers(admin), fin_a.id, fin_b.id
    mods = {m["key"]: m["actions"] for m in
            client.get(f"/api/core/users/{a_id}/permission-matrix", headers=h).get_json()["data"]["modules"]}
    assert mods["procurement.payment_request"] == ["finance"]

    r = client.put(f"/api/core/users/{a_id}/permission-matrix", headers=h,
                   json={"cells": {"procurement.payment_request": {"finance": True}}})
    assert r.status_code == 200
    cell = r.get_json()["data"]["cells"]["procurement.payment_request"]["finance"]
    assert cell["effective"] and cell["direct"] == "ALLOW"

    from app.core.users.models import User
    with app.app_context():
        assert has_permission(db.session.get(User, a_id), "procurement.purchase.finance")
        assert not has_permission(db.session.get(User, b_id), "procurement.purchase.finance")   # independent per user
        ha = auth_headers(db.session.get(User, a_id))
    # the backend enforces it: user A reaches the finance cartable, user B does not
    assert client.get(f"{BASE}/requests?queue=finance", headers=ha).status_code == 200
    with app.app_context():
        hb = auth_headers(db.session.get(User, b_id))
    assert client.get(f"{BASE}/requests?queue=finance", headers=hb).status_code == 403

    # and the admin can switch it off again
    r = client.put(f"/api/core/users/{a_id}/permission-matrix", headers=h,
                   json={"cells": {"procurement.payment_request": {"finance": False}}})
    assert r.status_code == 200
    assert client.get(f"{BASE}/requests?queue=finance", headers=ha).status_code == 403


# ── 3. change request ────────────────────────────────────────────────
def test_expert_requests_change_procurement_approves_and_expert_sees_the_result(client, world):
    wh, other_wh, pr = staff("warehouse"), staff("warehouse"), staff("procure")
    rid = register(client, wh, world, [line(world)])["id"]
    d = get(client, wh, rid)
    assert d["my_actions"]["can_request_change"] is True and d["change_pending"] is None

    # only the registering expert, with a reason
    assert client.post(f"{BASE}/requests/{rid}/change-request", json={"reason": "اصلاح تعداد"}, headers=other_wh).status_code == 403
    assert client.post(f"{BASE}/requests/{rid}/change-request", json={"reason": ""}, headers=wh).status_code in (400, 422)
    d = client.post(f"{BASE}/requests/{rid}/change-request", json={"reason": "تعداد کالا اشتباه ثبت شده"}, headers=wh).get_json()["data"]
    assert d["change_pending"]["status"] == "PENDING" and d["my_actions"]["can_request_change"] is False
    assert client.post(f"{BASE}/requests/{rid}/change-request", json={"reason": "دوباره"}, headers=wh).status_code == 403   # one at a time

    # procurement sees it and decides; a warehouse user cannot
    assert get(client, pr, rid)["my_actions"]["can_decide_change"] is True
    assert client.post(f"{BASE}/requests/{rid}/change-request/decision", json={"action": "APPROVE"}, headers=wh).status_code == 403
    d = client.post(f"{BASE}/requests/{rid}/change-request/decision", json={"action": "APPROVE", "note": "اصلاح کنید"}, headers=pr).get_json()["data"]
    assert d["status"] == "RETURNED"                                   # handed back through the existing path
    assert d["change_pending"] is None and d["change_requests"][0]["status"] == "APPROVED"
    # the expert can now edit it with the existing «اصلاح و ارسال مجدد» route
    keep = [{"id": d["items"][0]["id"], **line(world, quantity=25)}]
    r = client.put(f"{BASE}/requests/{rid}", json=head(world, keep, request_no=d["request_no"]), headers=wh)
    assert r.status_code == 200
    mine = get(client, wh, rid)
    assert mine["change_requests"][0]["decision_note"] == "اصلاح کنید" and mine["change_requests"][0]["decided_by_name"] is not None


def test_rejection_needs_a_reason_and_keeps_the_request_as_is(client, world):
    wh, pr = staff("warehouse"), staff("procure")
    rid = register(client, wh, world, [line(world)])["id"]
    client.post(f"{BASE}/requests/{rid}/change-request", json={"reason": "تغییر واحد متقاضی"}, headers=wh)
    assert client.post(f"{BASE}/requests/{rid}/change-request/decision", json={"action": "REJECT"}, headers=pr).status_code in (400, 409)
    d = client.post(f"{BASE}/requests/{rid}/change-request/decision", json={"action": "REJECT", "note": "قابل تغییر نیست"}, headers=pr).get_json()["data"]
    assert d["status"] != "RETURNED" and d["change_requests"][0]["status"] == "REJECTED"
    assert d["change_requests"][0]["decision_note"] == "قابل تغییر نیست"
    assert d["my_actions"]["can_request_change"] is False             # expert viewing? (pr is not the creator)
    assert get(client, wh, rid)["my_actions"]["can_request_change"] is True   # the creator may ask again after the answer


def test_finance_only_user_gets_no_change_request_data(client, world):
    wh, fin = staff("warehouse"), staff("finance")
    rid = register(client, wh, world, [line(world)])["id"]
    client.post(f"{BASE}/requests/{rid}/change-request", json={"reason": "تغییر لازم است"}, headers=wh)
    list_rows = client.get(f"{BASE}/requests?queue=finance", headers=fin).get_json()["data"]
    assert all("change_pending" not in row for row in (list_rows if isinstance(list_rows, list) else list_rows.get("items", [])))
