"""
Official inquiry (price comparison) report of a purchase request -- generated from the REAL data of the flow.

Nothing here is typed in again: the report is built from the request, its items and the quotations procurement
registered (plus the manager's choice). Only fields that exist in the data model appear (the paper form also has
pro-forma number, carriage... which the system does not record -- they are left out, never invented).
VAT is recorded for official purchases only and is shown separately (`total_price` stays the amount before VAT).

Versions: `snapshot()` is called after every change that alters the report (quotation saved / deleted, sent to the
manager, manager's decision). A snapshot is written only when the content really changed (hash), so the version
number counts real revisions. Old versions stay readable.
"""
from __future__ import annotations

import hashlib
import io
import json
from datetime import datetime, timezone

from app.extensions import db
from app.modules.purchases import finance as FIN
from app.modules.purchases import labels as L
from app.modules.purchases import services as S
from app.modules.purchases.models import ItemStatus as IS, PurchaseInquiryReportVersion, PurchaseRequest
from app.utils.jalali import format_jalali, to_tehran

FORM_CODE = "PCA-PRO-FR-0107-03"          # code printed on the company's paper form
TITLE = "برگ مقایسه استعلام خرید کالا"
SLOTS = 3                                 # supplier columns of the paper form


def _d(v):
    return format_jalali(v) if v else None


def build(req: PurchaseRequest) -> dict:
    items = []
    for it in req.items:
        if it.item_status == IS.CANCELLED or not it.quotes:
            continue
        quotes = sorted(it.quotes, key=lambda q: (FIN.gross_unit(q), q.id))
        sel = next((q for q in it.quotes if q.id == it.selected_quote_id), None)
        shown = quotes[:SLOTS]
        if sel is not None and sel not in shown:   # the manager's choice is always on the sheet
            shown = shown[:SLOTS - 1] + [sel]

        def money(q):
            net, vat, _ = FIN.quote_amounts(q, it.quantity)
            out = {"supplier": q.supplier_name, "unit_price": S.num(q.unit_price), "total_price": S.num(net)}
            if q.vat_rate is not None:
                out |= {"vat_rate": float(q.vat_rate), "vat_amount": S.num(vat)}
            return out

        items.append({
            "name": it.name + (f" (مرحلهٔ {it.stage_no})" if it.split_group_id else ""), "unit": it.unit, "quantity": S.num(it.quantity), "usage": req.requester_unit,
            "offers": [money(q) | {"selected": q.id == it.selected_quote_id} for q in shown],
            "more_offers": max(len(quotes) - SLOTS, 0),
            "winner": None if sel is None else {
                **money(sel),
                "pay_model": L.PAY_MODEL.get(sel.payment_model.value) if sel.payment_model else (L.PAY_METHOD.get(sel.payment_method.value) if sel.payment_method else None),
                "pay_stages": [f"{L.PAY_METHOD[s.kind.value]} {S.num(s.amount):,} ریال ({L.STAGE_TIMING[s.timing.value]})" for s in sel.stages] if len(sel.stages) > 1 else [],
                "payment_terms": sel.payment_terms, "delivery_days": sel.delivery_days,
                "validity_days": sel.validity_days, "received_date": _d(sel.received_date), "note": sel.note,
                "manager_note": it.manager_note,
            },
        })
    return {
        "form_code": FORM_CODE, "title": TITLE,
        "request_no": req.request_no, "request_date": _d(req.request_date), "required_date": _d(req.required_date),
        "requester_unit": req.requester_unit, "requester_name": req.requester_name,
        "items": items,
        "approved_by": sorted({i.approved_by_name for i in req.items if i.approved_by_name}),
    }


def _hash(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def snapshot(req: PurchaseRequest, actor=None, reason: str | None = None) -> PurchaseInquiryReportVersion | None:
    """Store a new version when the report content changed. Runs inside the caller's transaction (no commit)."""
    data = build(req)
    if not data["items"]:
        return None
    h = _hash(data)
    last = (db.session.query(PurchaseInquiryReportVersion).filter_by(request_id=req.id)
            .order_by(PurchaseInquiryReportVersion.version.desc()).first())
    if last is not None and last.data_hash == h:
        return last
    row = PurchaseInquiryReportVersion(
        request_id=req.id, version=(last.version + 1 if last else 1), data=data, data_hash=h, reason=reason,
        created_by_name=((actor.full_name or "")[:200] or None) if actor is not None else None,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None))
    db.session.add(row)
    db.session.flush()
    return row


def _stamp(v):
    return None if v is None else format_jalali(to_tehran(v.replace(tzinfo=timezone.utc)).date()) + " " + to_tehran(v.replace(tzinfo=timezone.utc)).strftime("%H:%M")


def report_for(req: PurchaseRequest, version: int | None = None) -> dict | None:
    """The current report (or an old version) + the list of versions. Creates version 1 lazily for requests
    that existed before this feature (attributed to nobody)."""
    if version is None:
        snapshot(req, None, "نخستین مشاهده")
        db.session.commit()
    rows = (db.session.query(PurchaseInquiryReportVersion).filter_by(request_id=req.id)
            .order_by(PurchaseInquiryReportVersion.version.desc()).all())
    if not rows:
        return None
    cur = next((r for r in rows if r.version == version), None) if version else rows[0]
    if cur is None:
        return None
    return {
        "version": cur.version, "latest": rows[0].version, "created_by_name": cur.created_by_name,
        "created_at": _stamp(cur.created_at), "report_date": format_jalali(to_tehran(datetime.now(timezone.utc)).date()),
        "data": cur.data,
        "versions": [{"version": r.version, "created_at": _stamp(r.created_at), "created_by_name": r.created_by_name,
                      "reason": r.reason} for r in rows],
    }


def to_docx(rep: dict) -> bytes:
    """A real .docx (right-to-left, A4 landscape) of the same report."""
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    d = rep["data"]
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(0.8))
    st = doc.styles["Normal"]
    # many items: smaller type and no spacer lines, so the sheet stays on one page
    compact = len(d["items"]) > 4
    st.font.name, st.font.size = "Tahoma", Pt(7.5 if compact else 9)
    st.paragraph_format.space_after = Pt(0 if compact else 4)
    st.paragraph_format.line_spacing = 1.0
    st.element.rPr.rFonts.set(qn("w:cs"), "Tahoma")

    def rtl(par):
        ppr = par._p.get_or_add_pPr()
        ppr.append(OxmlElement("w:bidi"))
        par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for r in par.runs:
            rpr = r._r.get_or_add_rPr()
            rpr.append(OxmlElement("w:rtl"))
        return par

    def para(text, bold=False, size=None, center=False):
        p = doc.add_paragraph()
        run = p.add_run(str(text))
        run.bold = bold
        if size:
            run.font.size = Pt(size)
        rtl(p)
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return p

    def table(headers, rows):
        t = doc.add_table(rows=1, cols=len(headers))
        t.style = "Table Grid"
        tpr = t._tbl.tblPr
        tpr.append(OxmlElement("w:bidiVisual"))
        for i, h in enumerate(headers):
            c = t.rows[0].cells[i]
            c.text = ""
            r = c.paragraphs[0].add_run(h)
            r.bold = True
            rtl(c.paragraphs[0])
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                cells[i].paragraphs[0].add_run("" if v is None else str(v))
                rtl(cells[i].paragraphs[0])
        return t

    para(f"{d['title']}   ({d['form_code']})", bold=True, size=14, center=True)
    para(f"نسخهٔ گزارش: {rep['version']}   |   تاریخ تهیهٔ گزارش: {rep['report_date']}", center=True)
    para(f"شمارهٔ درخواست خرید: {d['request_no']}    تاریخ درخواست: {d['request_date'] or '—'}    "
         f"تاریخ نیاز: {d['required_date'] or '—'}    واحد درخواست‌کننده: {d['requester_unit'] or '—'}")
    heads = ["شرح کالا", "تعداد", "واحد"] + sum([[f"پیشنهاد {i}", f"قیمت واحد {i}", f"قیمت کل {i}"] for i in range(1, SLOTS + 1)], [])
    rows = []
    for it in d["items"]:
        r = [it["name"], it["quantity"], it["unit"] or ""]
        for k in range(SLOTS):
            o = it["offers"][k] if k < len(it["offers"]) else None
            r += [(o["supplier"] + (" ✓" if o["selected"] else "")) if o else "", f"{o['unit_price']:,}" if o else "", f"{o['total_price']:,}" if o else ""]
        rows.append(r)
    main = table(heads, rows)
    # one grand total of ALL items at the end of the table: the manager's choice, else the cheapest offer
    chosen = [it["winner"] or min(it["offers"], key=lambda o: o["total_price"] + o.get("vat_amount", 0)) for it in d["items"]]
    vat_all = sum(x.get("vat_amount", 0) for x in chosen)
    total_all = sum(x["total_price"] for x in chosen) + vat_all
    cells = main.add_row().cells
    merged = cells[0].merge(cells[-1])
    merged.text = ""
    decided = all(it["winner"] for it in d["items"])
    label = "بر اساس پیشنهادهای منتخب" if decided else "منتخب مدیر، و برای اقلام بدون انتخاب کمترین قیمت"
    merged.paragraphs[0].add_run(
        f"جمع کل نهایی همهٔ اقلام ({len(d['items'])} قلم، {label}): {total_all:,} ریال"
        + (f" (شامل {vat_all:,} ریال ارزش افزوده)" if vat_all else "")).bold = True
    rtl(merged.paragraphs[0])
    if not compact:
        para("")
    para("مشخصات تامین‌کنندهٔ برنده", bold=True)
    wrows = [[it["name"], w["supplier"], f"{w['total_price']:,}", f"{w.get('vat_amount', 0):,}",
              f"{w['total_price'] + w.get('vat_amount', 0):,}", w["pay_model"] or "", " + ".join(w["pay_stages"]) or (w["payment_terms"] or ""),
              w["delivery_days"] or "", w["manager_note"] or w["note"] or ""] for it in d["items"] if (w := it["winner"])]
    table(["کالا", "تامین‌کننده", "قیمت کل (ریال)", "ارزش افزوده", "با ارزش افزوده", "مدل پرداخت", "شرایط پرداخت", "مدت تحویل (روز)", "توضیحات"], wrows)
    if not compact:
        para("")
    table(["کارشناس خرید (نام، تاریخ، امضا)", "سرپرست/رئیس خرید", "مدیر بازرگانی", "مدیر عامل"], [["", "", "", ""]])
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
