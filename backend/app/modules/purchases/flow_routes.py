"""
/api/purchases/flow -- the item-based purchase flow (warehouse -> procurement -> manager -> finance -> delivery).
Every handler only parses the body; permissions and rules are in flow.py.

    GET    /meta                                  pick lists, labels, allowed times, my permissions
    GET    /options?kind=  POST /options  PATCH|DELETE /options/<id>        requesting units / request types (settings)
    GET    /sla            PUT /sla                                         allowed delivery time per priority (settings)
    GET    /requests?queue=&status=&item_status=&unit=&q=&page=             list / cartables
    POST   /requests                              register (warehouse)
    GET    /requests/<id>      PUT /requests/<id>                           detail / edit after «استرداد جهت اصلاح»
    POST   /requests/<id>/status                  {status, note}  procurement
    POST   /requests/<id>/change-request          {reason}  the warehouse expert who registered it
    POST   /requests/<id>/change-request/decision {action: APPROVE|REJECT, note}  procurement
    PUT    /requests/<id>/items/<item>/supply-place        {supply_place}
    PUT    /requests/<id>/items/<item>/stage-quantity      {quantity}  staged purchase (procurement)
    POST   /requests/<id>/items/<item>/quotes     PUT|DELETE .../quotes/<quote>
    POST   /requests/<id>/submit-to-manager       {item_ids}
    POST   /requests/<id>/items/<item>/decision   {action: APPROVE|RETURN, quote_id, note}  manager
    POST   /requests/<id>/items/<item>/payment    finance
    POST   /requests/<id>/finance-return          {item_ids?}  finance -> procurement
    POST   /requests/<id>/items/<item>/status     {status: SHIPPING|DELIVERED|CANCELLED, note, file_id}
    POST   /requests/<id>/items/<item>/receipt    {file_id}
    GET    /kpi?date_from=&date_to=&unit=&priority=        GET /kpi/export
"""
from flask import Blueprint, g, request

from app.core.auth.decorators import require_authenticated
from app.utils.responses import error_response
from app.extensions import db
from app.modules.purchases import flow
from app.modules.purchases import services as S
from app.modules.purchases.flow_schemas import (
    ChangeDecisionIn, ChequeStatusIn, FinanceReturnIn, FlowRequestIn, ItemStatusIn, ManagerDecisionIn, OptionIn, PaymentIn, QuoteIn, ReceiptIn,
    TransactionIn, VatIn, DeliveryDueIn, DeliveryIn, FollowupIn, ReminderConfigIn, ResponsibleIn,
    SlaIn, StageQuantityIn, StatusIn, SubmitItemsIn, SupplyPlaceIn,
)
from app.core.request_schemas import ChangeRequestIn
from app.utils.pagination import parse_pagination
from app.utils.responses import success_response

bp = Blueprint("purchase_flow", __name__, url_prefix="/api/purchases/flow")


def _json() -> dict:
    return request.get_json(silent=True) or {}


def _ok(req, status_code: int = 200):
    return success_response(data=flow.request_dict(g.current_user, req), status_code=status_code)


@bp.get("/meta")
@require_authenticated
def meta():
    return success_response(data=flow.meta(g.current_user))


@bp.get("/options")
@require_authenticated
def options():
    return success_response(data=flow.list_options(g.current_user, request.args.get("kind")))


@bp.post("/options")
@require_authenticated
def create_option():
    return success_response(data=flow.create_option(g.current_user, OptionIn.model_validate(_json()), request.remote_addr), status_code=201)


@bp.patch("/options/<int:option_id>")
@require_authenticated
def update_option(option_id: int):
    return success_response(data=flow.update_option(g.current_user, option_id, OptionIn.model_validate(_json()), request.remote_addr))


@bp.delete("/options/<int:option_id>")
@require_authenticated
def delete_option(option_id: int):
    flow.delete_option(g.current_user, option_id, request.remote_addr)
    return success_response(data={"id": option_id, "deleted": True})


@bp.get("/sla")
@require_authenticated
def get_sla():
    flow.S.require_any(g.current_user, flow.S.READERS)
    return success_response(data=flow.meta(g.current_user)["sla"])


@bp.put("/sla")
@require_authenticated
def put_sla():
    return success_response(data=flow.save_sla(g.current_user, SlaIn.model_validate(_json()), request.remote_addr))


@bp.put("/vat")
@require_authenticated
def put_vat():
    body = VatIn.model_validate(_json())
    return success_response(data={"vat_rate": flow.save_vat_rate(g.current_user, body.rate, request.remote_addr)})


@bp.get("/requests")
@require_authenticated
def list_():
    page, per_page = parse_pagination(request.args)
    rows, total = flow.list_requests(g.current_user, request.args, page, per_page)
    return success_response(data=rows, meta={"page": page, "per_page": per_page, "total": total})


@bp.post("/requests")
@require_authenticated
def create():
    return _ok(flow.create_request(g.current_user, FlowRequestIn.model_validate(_json()), request.remote_addr), 201)


@bp.get("/requests/<int:request_id>")
@require_authenticated
def get_(request_id: int):
    return _ok(flow.get_request(g.current_user, request_id))


@bp.delete("/requests/<int:request_id>")
@require_authenticated
def delete_(request_id: int):
    flow.delete_request(g.current_user, request_id, request.remote_addr)
    return success_response(data={"id": request_id, "deleted": True})


@bp.put("/requests/<int:request_id>")
@require_authenticated
def update(request_id: int):
    return _ok(flow.update_request(g.current_user, request_id, FlowRequestIn.model_validate(_json()), request.remote_addr))


@bp.post("/requests/<int:request_id>/status")
@require_authenticated
def set_status(request_id: int):
    body = StatusIn.model_validate(_json())
    return _ok(flow.set_status(g.current_user, request_id, body.status, body.note, request.remote_addr))


@bp.put("/requests/<int:request_id>/items/<int:item_id>/supply-place")
@require_authenticated
def supply_place(request_id: int, item_id: int):
    body = SupplyPlaceIn.model_validate(_json())
    return _ok(flow.set_supply_place(g.current_user, request_id, item_id, body.supply_place, request.remote_addr, body.receipt_first))


@bp.put("/requests/<int:request_id>/items/<int:item_id>/stage-quantity")
@require_authenticated
def stage_quantity(request_id: int, item_id: int):
    body = StageQuantityIn.model_validate(_json())
    return _ok(flow.set_stage_quantity(g.current_user, request_id, item_id, body.quantity, request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/quotes")
@require_authenticated
def add_quote(request_id: int, item_id: int):
    body = QuoteIn.model_validate({**_json(), "id": None})
    return _ok(flow.save_quote(g.current_user, request_id, item_id, body, request.remote_addr), 201)


@bp.put("/requests/<int:request_id>/items/<int:item_id>/quotes/<int:quote_id>")
@require_authenticated
def edit_quote(request_id: int, item_id: int, quote_id: int):
    body = QuoteIn.model_validate({**_json(), "id": quote_id})
    return _ok(flow.save_quote(g.current_user, request_id, item_id, body, request.remote_addr))


@bp.delete("/requests/<int:request_id>/items/<int:item_id>/quotes/<int:quote_id>")
@require_authenticated
def remove_quote(request_id: int, item_id: int, quote_id: int):
    return _ok(flow.delete_quote(g.current_user, request_id, item_id, quote_id, request.remote_addr))


@bp.post("/requests/<int:request_id>/submit-to-manager")
@require_authenticated
def to_manager(request_id: int):
    body = SubmitItemsIn.model_validate(_json())
    return _ok(flow.submit_to_manager(g.current_user, request_id, body.item_ids, request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/decision")
@require_authenticated
def decision(request_id: int, item_id: int):
    return _ok(flow.manager_decide(g.current_user, request_id, item_id, ManagerDecisionIn.model_validate(_json()), request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/payment")
@require_authenticated
def payment(request_id: int, item_id: int):
    return _ok(flow.record_payment(g.current_user, request_id, item_id, PaymentIn.model_validate(_json()), request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/transactions")
@require_authenticated
def transaction(request_id: int, item_id: int):
    return _ok(flow.record_transaction(g.current_user, request_id, item_id, TransactionIn.model_validate(_json()), request.remote_addr), 201)


@bp.post("/requests/<int:request_id>/items/<int:item_id>/transactions/<int:tx_id>/cheque-status")
@require_authenticated
def cheque_status(request_id: int, item_id: int, tx_id: int):
    return _ok(flow.set_cheque_status(g.current_user, request_id, item_id, tx_id, ChequeStatusIn.model_validate(_json()), request.remote_addr))


@bp.put("/requests/<int:request_id>/items/<int:item_id>/delivery-due")
@require_authenticated
def delivery_due(request_id: int, item_id: int):
    body = DeliveryDueIn.model_validate(_json())
    return _ok(flow.set_delivery_due(g.current_user, request_id, item_id, body.due_date, request.remote_addr))


@bp.put("/requests/<int:request_id>/items/<int:item_id>/responsible")
@require_authenticated
def responsible(request_id: int, item_id: int):
    body = ResponsibleIn.model_validate(_json())
    return _ok(flow.set_responsible(g.current_user, request_id, item_id, body.user_id, request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/followup")
@require_authenticated
def followup(request_id: int, item_id: int):
    body = FollowupIn.model_validate(_json())
    return _ok(flow.record_followup(g.current_user, request_id, item_id, body.note, request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/delivery")
@require_authenticated
def delivery(request_id: int, item_id: int):
    body = DeliveryIn.model_validate(_json())
    return _ok(flow.record_delivery(g.current_user, request_id, item_id, body, request.remote_addr))


def _report_access(actor):
    S.require_any(actor, ("read", "procure", "manager"))


@bp.get("/requests/<int:request_id>/inquiry-report")
@require_authenticated
def inquiry_report_get(request_id: int):
    """The official inquiry report, built from the real quotations. `?version=N` opens an older version."""
    from app.modules.purchases import inquiry_report
    _report_access(g.current_user)
    req = flow._load(request_id)
    rep = inquiry_report.report_for(req, request.args.get("version", type=int))
    if rep is None:
        return success_response(data=None)
    return success_response(data=rep)


@bp.get("/requests/<int:request_id>/inquiry-report.docx")
@require_authenticated
def inquiry_report_docx(request_id: int):
    from flask import Response
    from app.modules.purchases import inquiry_report
    _report_access(g.current_user)
    req = flow._load(request_id)
    rep = inquiry_report.report_for(req, request.args.get("version", type=int))
    if rep is None:
        return error_response("NOT_FOUND", "هنوز استعلامی برای گزارش ثبت نشده است.", 404)
    blob = inquiry_report.to_docx(rep)
    name = f"inquiry-{req.request_no}-v{rep['version']}.docx"
    return Response(blob, mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.get("/analytics")
@require_authenticated
def analytics_get():
    from app.modules.purchases import analytics
    return success_response(data=analytics.build(g.current_user, request.args))


@bp.get("/reminders")
@require_authenticated
def reminders_list():
    from app.modules.purchases import reminders
    return success_response(data=reminders.dashboard_rows(g.current_user))


@bp.get("/reminders/config")
@require_authenticated
def reminders_config():
    from app.modules.purchases import reminders
    S.require(g.current_user, "settings")
    c = reminders.get_config()
    return success_response(data={"enabled": c.enabled, "offsets": c.offsets, "overdue_every_days": c.overdue_every_days,
                                  "run_hour": c.run_hour, "extra_user_ids": c.extra_user_ids, "notify_managers": c.notify_managers})


@bp.put("/reminders/config")
@require_authenticated
def reminders_config_save():
    from app.modules.purchases import reminders
    S.require(g.current_user, "settings")
    body = ReminderConfigIn.model_validate(_json())
    S._need(all(0 <= o <= 60 for o in body.offsets), "روزهای یادآوری باید بین ۰ و ۶۰ باشند.", "offsets")
    c = reminders.get_config()
    c.enabled, c.offsets = body.enabled, sorted(set(body.offsets), reverse=True)
    c.overdue_every_days, c.run_hour = body.overdue_every_days, body.run_hour
    c.extra_user_ids, c.notify_managers = sorted(set(body.extra_user_ids)), body.notify_managers
    db.session.commit()
    return success_response(data={"enabled": c.enabled, "offsets": c.offsets, "overdue_every_days": c.overdue_every_days,
                                  "run_hour": c.run_hour, "extra_user_ids": c.extra_user_ids, "notify_managers": c.notify_managers})


@bp.post("/requests/<int:request_id>/finance-return")
@require_authenticated
def finance_return(request_id: int):
    return _ok(flow.finance_return(g.current_user, request_id, FinanceReturnIn.model_validate(_json()), request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/status")
@require_authenticated
def item_status(request_id: int, item_id: int):
    return _ok(flow.set_item_status(g.current_user, request_id, item_id, ItemStatusIn.model_validate(_json()), request.remote_addr))


@bp.post("/requests/<int:request_id>/items/<int:item_id>/receipt")
@require_authenticated
def receipt(request_id: int, item_id: int):
    body = ReceiptIn.model_validate(_json())
    return _ok(flow.upload_receipt(g.current_user, request_id, item_id, body.file_id, request.remote_addr))


@bp.get("/kpi")
@require_authenticated
def kpi():
    return success_response(data=flow.kpi(g.current_user, request.args))


@bp.get("/kpi/export")
@require_authenticated
def kpi_export():
    from app.modules.purchases.routes import _workbook
    title, headers, rows = flow.kpi_export(g.current_user, request.args)
    return _workbook([(title, headers, rows)], "purchase-timing-kpi.xlsx")


@bp.post("/requests/<int:request_id>/change-request")
@require_authenticated
def change_request(request_id: int):
    body = ChangeRequestIn.model_validate(_json())
    return _ok(flow.request_change(g.current_user, request_id, body.reason, request.remote_addr))


@bp.post("/requests/<int:request_id>/change-request/decision")
@require_authenticated
def change_request_decision(request_id: int):
    return _ok(flow.decide_change(g.current_user, request_id, ChangeDecisionIn.model_validate(_json()), request.remote_addr))
