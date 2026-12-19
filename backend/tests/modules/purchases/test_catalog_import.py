"""Excel import of the product catalog (Sepidar export): new codes only, empty units filled, nothing else touched."""
import io

import openpyxl
import pytest

from app.extensions import db
from app.modules.purchases.models import PurchaseProduct
from tests.modules.purchases.test_purchase_flow import staff

URL = "/api/purchases/products/import"
HEAD = [None, "كد", "عنوان", "مشخصات كالا", "عنوان (2)", "واحد اصلي", "واحد اصلي (2)", "نوع", "فعال"]


def xlsx(rows, head=HEAD):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(head)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def send(client, headers, buf, name="کالا.xlsx"):
    return client.post(URL, data={"file": (buf, name)}, headers=headers, content_type="multipart/form-data")


def row(code, title2, unit, title=None):
    return [None, code, title if title is not None else title2, "", title2, unit, unit, "كالا", True]


def test_import_is_keyed_on_code_and_idempotent(client, app):
    admin = staff("manage_catalog")
    db.session.add_all([PurchaseProduct(name="قدیمی بدون واحد", code="001", unit=None),
                        PurchaseProduct(name="قدیمی با واحد", code="002", unit="کیلوگرم")])
    db.session.commit()
    rows = [[None, "", "", "", "", "", "", "", None, ],                         # junk row of the real export
            row("001", "نام جدید که نباید جایگزین شود", "دستگاه"),               # exists, empty unit -> filled
            row("002", "x", "عدد"),                                             # exists, unit kept
            row("000005", "گلس فول", "عدد"),                                    # new, leading zeros kept
            row("000005", "گلس فول", "عدد"),                                    # same code twice in the file
            row("003", " تلفن سيسكو 7942", "دستگاه", title="عنوان 1 نباید خوانده شود"),
            row("004", "گلس فول", "عدد"),                                       # name taken by another code
            row("", "بدون کد", "عدد"),
            row("005", "", "عدد", title="فقط عنوان یک")]
    r = send(client, admin, xlsx(rows))
    assert r.status_code == 200, r.get_json()
    d = r.get_json()["data"]
    assert (d["created"], d["units_filled"], d["existing"]) == (3, 1, 3), d
    assert {p["reason"][:8] for p in d["problems"]} == {"کالایی ب", "کد ندارد"}
    got = {p.code: p for p in db.session.query(PurchaseProduct)}
    assert got["001"].unit == "دستگاه" and got["001"].name == "قدیمی بدون واحد"
    assert got["002"].unit == "کیلوگرم"
    assert got["000005"].name == "گلس فول"
    assert got["003"].name == "تلفن سیسکو 7942"        # Arabic letters normalised, taken from «عنوان (2)»
    assert got["005"].name == "فقط عنوان یک"
    again = send(client, admin, xlsx(rows)).get_json()["data"]
    assert (again["created"], again["units_filled"]) == (0, 0)
    assert db.session.query(PurchaseProduct).count() == 5


def test_import_needs_permission_and_a_valid_file(client, app):
    assert send(client, staff("read"), xlsx([row("1", "الف", "عدد")])).status_code == 403
    admin = staff("manage_catalog")
    assert send(client, admin, io.BytesIO(b"not excel"), "a.xlsx").status_code in (400, 422)
    assert send(client, admin, xlsx([]), "a.csv").status_code in (400, 422)
    assert send(client, admin, xlsx([row("1", "الف", "عدد")], head=["a", "b"])).status_code in (400, 422)
    assert client.post(URL, headers=admin).status_code in (400, 422)


def test_real_sepidar_sample(client, app):
    import os
    p = "/mnt/user-data/uploads/کالاهای_سپیدار.xlsx"
    if not os.path.exists(p):
        pytest.skip("sample file not available")
    d = send(client, staff("manage_catalog"), open(p, "rb")).get_json()["data"]
    assert d["created"] == 9 and d["problems_count"] == 0
    assert db.session.query(PurchaseProduct).filter_by(code="000005").one().unit == "عدد"
