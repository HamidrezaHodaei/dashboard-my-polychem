"""Small helpers shared by the customer API and the staff API of the portal."""
from datetime import datetime

from flask import jsonify

from app.permissions.exceptions import PermissionDeniedError
from app.permissions.service import has_permission
from app.utils.jalali import to_jalali, to_tehran


def customer_name(customer) -> str:
    if customer is None:
        return ""
    for value in (customer.company_name, customer.brand_name):
        if value:
            return value
    return " ".join(p for p in (customer.first_name, customer.last_name) if p) or f"#{customer.id}"


def person_name(first: str | None, last: str | None) -> str:
    return " ".join(p for p in (first, last) if p)


def jdt(value: datetime | None) -> str | None:
    """UTC datetime -> Jalali 'YYYY/MM/DD HH:MM' in Tehran time (what both panels show)."""
    if value is None:
        return None
    local = to_tehran(value)
    jy, jm, jd = to_jalali(local.date())
    return f"{jy:04d}/{jm:02d}/{jd:02d} {local:%H:%M}"


def iso(value: datetime | None) -> str | None:
    return value.isoformat() + ("Z" if value is not None and value.tzinfo is None else "") if value else None


def need(actor, key: str) -> None:
    if not has_permission(actor, key, None, None):
        raise PermissionDeniedError("permission_denied", f"Missing permission '{key}' for this action.")


def can(actor, key: str) -> bool:
    return bool(has_permission(actor, key, None, None))


def ok(status: int = 200, **body):
    """Customer API envelope: the shapes the portal UI has always read (`success` + top-level keys)."""
    return jsonify({"success": True, **body}), status
