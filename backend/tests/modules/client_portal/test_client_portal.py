"""Customer portal: separate authentication, data isolation between companies, portal.* permissions, pricing."""
import io

import pytest

from app.core.authorization.models import ScopeType
from app.extensions import db
from app.modules.client_portal import auth as portal_auth
from app.modules.client_portal.models import PortalAccount
from app.modules.customers.models import Customer, CustomerType
from tests.core4.factories import auth_headers, grant_user_permission, make_permission, make_user

RESOURCES = ("customer", "account", "price", "order", "ticket")
ACTIONS = ("read", "create", "update", "delete")
PDF = b"%PDF-1.4 test"


def _customer(name: str) -> Customer:
    c = Customer(customer_type=CustomerType.LEGAL, company_name=name, contacts=[])
    db.session.add(c)
    db.session.commit()
    return c


def _staff(*keys: str) -> dict:
    user = make_user()
    for key in keys:
        grant_user_permission(user, make_permission(key), ScopeType.GLOBAL, None)
    db.session.commit()
    return auth_headers(user)


@pytest.fixture
def admin(app):
    return _staff(*(f"portal.{r}.{a}" for r in RESOURCES for a in ACTIONS))


def _account(customer: Customer, username: str, password="Passw0rd-123", level="ORDERER") -> PortalAccount:
    a = PortalAccount(customer_id=customer.id, username=username, password_hash="x", access_level=level)
    db.session.add(a)
    db.session.flush()
    portal_auth.set_password(a, password)
    db.session.commit()
    return a


def _login(client, username, password="Passw0rd-123"):
    r = client.post("/api/client/login", json={"username": username, "password": password})
    return r


def _bearer(client, username) -> dict:
    r = _login(client, username)
    assert r.status_code == 200, r.get_json()
    return {"Authorization": f"Bearer {r.get_json()['access_token']}"}


@pytest.fixture
def two_companies(app):
    a, b = _customer("شرکت الف"), _customer("شرکت ب")
    _account(a, "alef")
    _account(b, "be")
    return a, b


def _seed_prices(client, admin):
    cat = client.post("/api/portal-admin/price/categories", json={"name": "PE"}, headers=admin).get_json()["data"]
    prod = client.post("/api/portal-admin/price/products", headers=admin, json={
        "name": "HD 5218", "category_id": cat["id"], "free_shipping_threshold": 1000,
        "brackets": [{"min_weight": 0, "price_per_kg": 100}, {"min_weight": 500, "price_per_kg": 90}]}).get_json()["data"]
    pack = client.post("/api/portal-admin/price/packaging", json={"name": "کیسه", "extra_cost": 10, "cost_type": "percent"}, headers=admin).get_json()["data"]
    pay = client.post("/api/portal-admin/price/payment-terms", json={"name": "نقد", "adjustment": 0}, headers=admin).get_json()["data"]
    return prod, pack, pay


# ── authentication ───────────────────────────────────────────────────
def test_login_ok_and_wrong_password_look_the_same(client, two_companies):
    ok = _login(client, "alef")
    assert ok.status_code == 200 and ok.get_json()["access_token"] and ok.get_json()["user"]["company_name"] == "شرکت الف"
    bad = _login(client, "alef", "nope-nope-nope")
    unknown = _login(client, "ghost", "nope-nope-nope")
    assert bad.status_code == unknown.status_code == 401
    assert bad.get_json()["error"]["message"] == unknown.get_json()["error"]["message"]


def test_account_locks_after_repeated_failures(client, two_companies):
    for _ in range(portal_auth.MAX_FAILED_LOGINS):
        _login(client, "alef", "wrong-wrong")
    assert _login(client, "alef").status_code == 401  # even the right password, while locked


def test_customer_token_is_useless_on_staff_routes_and_vice_versa(client, two_companies, admin):
    customer = _bearer(client, "alef")
    assert client.get("/api/portal-admin/stats", headers=customer).status_code == 401
    assert client.get("/api/customers/options", headers=customer).status_code == 401
    assert client.get("/api/me", headers=customer).status_code == 401
    assert client.get("/api/client/profile", headers=admin).status_code == 401  # a staff token


def test_disabled_account_or_company_loses_access_immediately(client, two_companies, admin):
    a, _ = two_companies
    h = _bearer(client, "alef")
    assert client.get("/api/client/profile", headers=h).status_code == 200
    acc = PortalAccount.query.filter_by(username="alef").one()
    r = client.put(f"/api/portal-admin/accounts/{acc.id}", json={"is_active": False}, headers=admin)
    assert r.status_code == 200
    assert client.get("/api/client/profile", headers=h).status_code == 401
    assert _login(client, "alef").status_code == 401
    # company switched off in the customer bank
    PortalAccount.query.filter_by(username="alef").one().is_active = True
    a.is_active = False
    db.session.commit()
    assert _login(client, "alef").status_code == 401


def test_refresh_rotates_and_reuse_is_rejected(client, two_companies):
    first = _login(client, "alef").get_json()["refresh_token"]
    r = client.post("/api/client/refresh", json={"refresh_token": first})
    assert r.status_code == 200 and r.get_json()["refresh_token"] != first
    assert client.post("/api/client/refresh", json={"refresh_token": first}).status_code == 401


# ── staff permissions ────────────────────────────────────────────────
def test_every_staff_route_needs_its_permission(client, two_companies):
    none = _staff()
    a, _ = two_companies
    for method, url in [("get", "/api/portal-admin/customers"), ("get", "/api/portal-admin/accounts"),
                        ("get", "/api/portal-admin/price/overview"), ("get", "/api/portal-admin/orders"),
                        ("get", "/api/portal-admin/tickets"), ("post", f"/api/portal-admin/customers/{a.id}/accounts")]:
        assert getattr(client, method)(url, headers=none, json={}).status_code == 403, url
    only_read = _staff("portal.customer.read")
    assert client.get("/api/portal-admin/customers", headers=only_read).status_code == 200
    assert client.post(f"/api/portal-admin/customers/{a.id}/accounts", headers=only_read,
                       json={"username": "new_user", "password": "Passw0rd-123"}).status_code == 403


def test_staff_creates_account_from_customer_bank(client, admin, app):
    c = _customer("شرکت ج")
    r = client.post(f"/api/portal-admin/customers/{c.id}/accounts", headers=admin,
                    json={"username": "Jim", "password": "Passw0rd-123", "access_level": "VIEWER"})
    assert r.status_code == 201 and r.get_json()["data"]["username"] == "jim"
    assert client.post(f"/api/portal-admin/customers/{c.id}/accounts", headers=admin,
                       json={"username": "jim", "password": "Passw0rd-123"}).status_code == 409
    me = _bearer(client, "jim")
    assert client.get("/api/client/pricing/categories-tree", headers=me).status_code == 200
    assert client.get("/api/client/orders/list", headers=me).status_code == 403  # VIEWER: prices only


# ── pricing + orders + isolation ─────────────────────────────────────
def test_order_amount_is_computed_by_the_server_and_special_price_applies(client, two_companies, admin):
    a, b = two_companies
    prod, pack, pay = _seed_prices(client, admin)
    alef, be = _bearer(client, "alef"), _bearer(client, "be")
    body = {"product_id": prod["id"], "weight_kg": 600, "packaging_id": pack["id"], "payment_term_id": pay["id"],
            "delivery_method": "factory", "total_price": 1, "base_price": 1}  # forged amounts are ignored
    r = client.post("/api/client/orders/create", json=body, headers=alef)
    assert r.status_code == 201
    assert r.get_json()["data"]["total_price"] == 59400.0  # 600 x 90 = 54000, +10% packaging
    bracket = prod["brackets"][1]["id"]
    assert client.put(f"/api/portal-admin/price/customers/{a.id}", headers=admin,
                      json={"prices": [{"bracket_id": bracket, "price_per_kg": 80}]}).status_code == 200
    mine = client.post("/api/client/orders/create", json=body, headers=alef).get_json()["data"]
    theirs = client.post("/api/client/orders/create", json=body, headers=be).get_json()["data"]
    assert mine["total_price"] == 52800.0 and theirs["total_price"] == 59400.0
    opts = client.get(f"/api/client/pricing/products/{prod['id']}/weight-options", headers=alef).get_json()
    assert [b["client_price_per_kg"] for b in opts["brackets"]] == [None, 80.0]


def test_companies_cannot_see_each_others_orders_tickets_or_files(client, two_companies, admin):
    prod, pack, pay = _seed_prices(client, admin)
    alef, be = _bearer(client, "alef"), _bearer(client, "be")
    order = client.post("/api/client/orders/create", headers=alef, json={
        "product_id": prod["id"], "weight_kg": 100, "packaging_id": pack["id"], "payment_term_id": pay["id"]}).get_json()["data"]
    ticket = client.post("/api/client/tickets", headers=alef, json={"title": "سلام", "message": "متن"}).get_json()["ticket"]
    up = client.post(f"/api/client/tickets/{ticket['id']}/files", headers=alef, content_type="multipart/form-data",
                     data={"file": (io.BytesIO(PDF), "a.pdf")})
    assert up.status_code == 201

    assert client.get("/api/client/orders/list", headers=be).get_json()["data"] == []
    assert client.get("/api/client/tickets", headers=be).get_json()["tickets"] == []
    assert client.get(f"/api/client/orders/{order['id']}", headers=be).status_code == 404
    assert client.get(f"/api/client/tickets/{ticket['id']}", headers=be).status_code == 404
    assert client.post(f"/api/client/tickets/{ticket['id']}/messages", json={"message": "x"}, headers=be).status_code == 404
    assert client.get("/api/client/tickets/files/1", headers=be).status_code == 404
    assert client.get(f"/api/client/orders/{order['id']}", headers=alef).status_code == 200


def test_proforma_flow_staff_to_customer_and_back(client, two_companies, admin):
    prod, pack, pay = _seed_prices(client, admin)
    alef = _bearer(client, "alef")
    order = client.post("/api/client/orders/create", headers=alef, json={
        "product_id": prod["id"], "weight_kg": 100, "packaging_id": pack["id"], "payment_term_id": pay["id"]}).get_json()["data"]
    assert order["status"] == "awaiting_proforma"
    sign = lambda: client.post(f"/api/client/orders/{order['id']}/upload-signed-proforma", headers=alef,
                               content_type="multipart/form-data", data={"file": (io.BytesIO(PDF), "s.pdf")})
    assert sign().status_code == 409  # nothing to sign yet
    r = client.post(f"/api/portal-admin/orders/{order['id']}/proforma", headers=admin, content_type="multipart/form-data",
                    data={"file": (io.BytesIO(PDF), "p.pdf")})
    assert r.status_code == 201 and r.get_json()["data"]["status"] == "awaiting_proforma_approval"
    assert sign().status_code == 200
    detail = client.get(f"/api/client/orders/{order['id']}", headers=alef).get_json()["data"]
    assert detail["status"] == "awaiting_bill_issue" and {f["file_type"] for f in detail["files"]} == {"proforma_admin", "proforma_signed"}
    # a non-PDF disguised as a PDF is refused
    assert client.post(f"/api/portal-admin/orders/{order['id']}/proforma", headers=admin, content_type="multipart/form-data",
                       data={"file": (io.BytesIO(b"<html>"), "x.pdf")}).status_code == 400
    # staff moves it on and the customer sees the driver data
    r = client.put(f"/api/portal-admin/orders/{order['id']}", headers=admin,
                   json={"status": "awaiting_loading", "driver_name": "رضا", "vehicle_plate": "12ع345-10"})
    assert r.status_code == 200
    seen = client.get(f"/api/client/orders/{order['id']}", headers=alef).get_json()["data"]
    assert seen["status"] == "awaiting_loading" and seen["driver_info"]["driver_name"] == "رضا"


def test_ticket_conversation_between_customer_and_staff(client, two_companies, admin):
    alef = _bearer(client, "alef")
    t = client.post("/api/client/tickets", headers=alef, json={"title": "مشکل", "category": "order", "message": "کمک"}).get_json()["ticket"]
    r = client.post(f"/api/portal-admin/tickets/{t['id']}/messages", headers=admin, json={"message": "در حال بررسی"})
    assert r.status_code == 201
    got = client.get(f"/api/client/tickets/{t['id']}", headers=alef).get_json()["ticket"]
    assert got["status"] == "awaiting" and [m["sender_type"] for m in got["messages"]] == ["client", "admin"]
    assert client.put(f"/api/portal-admin/tickets/{t['id']}", headers=admin, json={"status": "closed"}).status_code == 200
    assert client.post(f"/api/client/tickets/{t['id']}/messages", headers=alef, json={"message": "باز؟"}).status_code == 409
