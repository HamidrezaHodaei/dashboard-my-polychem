"""Excel import of the purchase product catalog (the Sepidar goods export).

The employees export the WHOLE goods list from Sepidar every time, so most rows are already in the system. The import is
therefore keyed on the product code: a code that exists is never created again; only new codes are added.

Columns read (header row, matched by name; Arabic ي/ك in the header are treated as Persian ی/ک):
    «کد»            -> code     (kept as text, leading zeros preserved)
    «عنوان (2)»     -> name     (falls back to «عنوان» when the (2) cell is empty)
    «واحد اصلی»     -> unit
Every other column of the file is ignored.

For a product that already exists (same code) nothing is overwritten except the unit, and only when the stored unit is
still empty -- units typed by hand earlier are never replaced.
"""
import io
import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.audit_logs.services import write_audit_log
from app.core.users.models import User
from app.extensions import db
from app.modules.purchases import services as S
from app.modules.purchases.catalog import CODE_RE
from app.modules.purchases.models import PurchaseProduct
from app.utils.exceptions import InvalidInputError

MAX_BYTES = 15 * 1024 * 1024
MAX_ROWS = 100_000
NAME_MAX, CODE_MAX, UNIT_MAX = 255, 64, 40
BATCH = 500
REPORT_LIMIT = 200          # problem rows returned to the screen (the count is always complete)
_ARABIC = str.maketrans({"ك": "ک", "ي": "ی", "ى": "ی", "ـ": None})
HEADERS = {"code": ("کد", "کدکالا"), "name2": ("عنوان(2)",), "name": ("عنوان",), "unit": ("واحداصلی",)}


def clean(value) -> str:
    return " ".join(str(value).translate(_ARABIC).replace("\xa0", " ").split()) if value is not None else ""


def _key(text) -> str:
    return clean(text).replace("\u200c", "").replace(" ", "").lower()


def dup_key(text: str) -> str:
    """Same equivalence as the database's case/accent-insensitive unique indexes."""
    t = unicodedata.normalize("NFKD", clean(text))
    t = "".join(ch for ch in t if unicodedata.category(ch) not in ("Mn", "Cf"))
    return " ".join(t.casefold().split())


def read_rows(data: bytes) -> list[dict]:
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise InvalidInputError("فایل اکسل (xlsx) معتبر نیست.", "file") from exc
    it = wb.worksheets[0].iter_rows(values_only=True)
    cols: dict[str, int] = {}
    for header in it:            # the header is the first row that has the code column (skips a title row, if any)
        cols = {}
        for i, cell in enumerate(header or ()):
            k = _key(cell) if cell is not None else ""
            for field, names in HEADERS.items():
                if k in names and field not in cols:
                    cols[field] = i
        if "code" in cols:
            break
    if "code" not in cols or not ({"name2", "name"} & set(cols)):
        raise InvalidInputError("ستون‌های «کد» و «عنوان (2)» در ردیف اول فایل پیدا نشد.", "file")
    out = []
    for n, row in enumerate(it, start=2):
        if len(out) >= MAX_ROWS:
            raise InvalidInputError(f"حداکثر {MAX_ROWS:,} ردیف در هر بار پذیرفته می‌شود.", "file")

        def cell(f):
            i = cols.get(f)
            return row[i] if i is not None and i < len(row) else None
        raw = cell("code")
        if isinstance(raw, float) and raw.is_integer():
            raw = int(raw)
        code = clean(raw)
        name = clean(cell("name2")) or clean(cell("name"))
        if not code and not name:
            continue             # blank / junk row
        out.append({"line": n, "code": code, "name": name, "unit": clean(cell("unit"))})
    return out


def import_products(actor: User, file, ip: str | None = None) -> dict:
    S.require(actor, "manage_catalog")
    if file is None or not getattr(file, "filename", ""):
        raise InvalidInputError("فایل اکسل را انتخاب کنید.", "file")
    if not file.filename.lower().endswith(".xlsx"):
        raise InvalidInputError("فقط فایل اکسل با پسوند xlsx پذیرفته می‌شود.", "file")
    data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise InvalidInputError("حجم فایل بیش از ۱۵ مگابایت است.", "file")
    rows = read_rows(data)

    by_code = {}
    for p in db.session.scalars(select(PurchaseProduct).where(PurchaseProduct.code.is_not(None))):
        by_code[dup_key(p.code)] = p
    names = {dup_key(n) for n in db.session.scalars(select(PurchaseProduct.name))}

    new, problems, seen_in_file = [], [], set()
    existing = units_filled = 0
    for r in rows:
        why = None
        if not r["code"]:
            why = "کد ندارد"
        elif len(r["code"]) > CODE_MAX or not CODE_RE.match(r["code"]):
            why = "کد نامعتبر است"
        if why is None:
            ck = dup_key(r["code"])
            if ck in by_code:                       # already in the system: skip, but fill an empty unit
                p = by_code[ck]
                existing += 1
                if r["unit"] and not p.unit and len(r["unit"]) <= UNIT_MAX:
                    p.unit = r["unit"]
                    units_filled += 1
                continue
            if ck in seen_in_file:                  # the same code twice inside the file
                existing += 1
                continue
            if not r["name"]:
                why = "عنوان خالی است"
            elif len(r["name"]) > NAME_MAX:
                why = "عنوان بیش از ۲۵۵ نویسه است"
            elif dup_key(r["name"]) in names:
                why = "کالایی با همین نام (و کد دیگر) از قبل وجود دارد"
        if why:
            problems.append({"line": r["line"], "code": r["code"], "name": r["name"], "reason": why})
            continue
        seen_in_file.add(ck)
        names.add(dup_key(r["name"]))
        new.append(r)

    created = 0
    for i in range(0, len(new), BATCH):
        chunk = new[i:i + BATCH]

        def build(r):
            unit = r["unit"] if len(r["unit"]) <= UNIT_MAX else ""
            return PurchaseProduct(name=r["name"], code=r["code"], unit=unit or None, is_active=True,
                                   created_by_user_id=actor.id)
        try:
            with db.session.begin_nested():
                db.session.add_all([build(r) for r in chunk])
                db.session.flush()
            created += len(chunk)
        except IntegrityError:                      # a conflict the checks did not foresee: find the row(s), keep the rest
            for r in chunk:
                try:
                    with db.session.begin_nested():
                        db.session.add(build(r))
                        db.session.flush()
                    created += 1
                except IntegrityError:
                    problems.append({"line": r["line"], "code": r["code"], "name": r["name"],
                                     "reason": "با یک کالای موجود تداخل دارد (کد یا نام معادل)"})
    problems.sort(key=lambda p: p["line"])
    write_audit_log(user_id=actor.id, action="bulk_import", module=S.MODULE, entity_type="purchase_product", entity_id=None,
                    metadata={"file": file.filename[:120], "rows": len(rows), "created": created,
                              "units_filled": units_filled, "problems": len(problems)}, ip_address=ip)
    db.session.commit()
    return {"rows": len(rows), "created": created, "existing": existing, "units_filled": units_filled,
            "problems_count": len(problems), "problems": problems[:REPORT_LIMIT]}
