"""Price list + price calculation (server side is the only source of truth for an order's amount).

Same formula as the customer UI (pricelist.vue): bracket by weight (customer special price wins over
the list price) -> + packaging -> + delivery (only for "customer" delivery under the free-shipping
threshold) -> payment-term adjustment. Every part is rounded to whole rials, like the UI.
"""
from decimal import ROUND_HALF_UP, Decimal

from app.extensions import db
from app.modules.client_portal.models import (
    PortalCustomerPrice, PortalPackagingType, PortalPaymentTerm, PortalPriceCategory, PortalProduct,
    PortalSetting,
)
from app.utils.exceptions import InvalidInputError, NotFoundError

DELIVERY_COST_KEY = "delivery_cost_customer"
DEFAULT_DELIVERY_COST = Decimal("150")
DELIVERY_METHODS = ("factory", "customer")


def _d(value) -> Decimal:
    return Decimal(str(value if value is not None else 0))


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def get_setting(key: str, default: str | None = None) -> str | None:
    row = db.session.get(PortalSetting, key)
    return row.value if row is not None and row.value is not None else default


def delivery_cost() -> Decimal:
    raw = get_setting(DELIVERY_COST_KEY)
    return _d(raw) if raw not in (None, "") else DEFAULT_DELIVERY_COST


def category_tree() -> list[dict]:
    cats = db.session.query(PortalPriceCategory).filter_by(is_active=True).order_by(
        PortalPriceCategory.display_order, PortalPriceCategory.name).all()
    products = db.session.query(PortalProduct).filter_by(is_active=True).order_by(PortalProduct.name).all()

    def prod(p: PortalProduct) -> dict:
        return {"id": p.id, "name": p.name, "product_code": p.product_code,
                "free_shipping_threshold": p.free_shipping_threshold, "description": p.description}

    tree = []
    for main in (c for c in cats if c.parent_id is None):
        subs = [c for c in cats if c.parent_id == main.id]
        tree.append({
            "id": main.id, "name": main.name, "display_order": main.display_order,
            "products": [prod(p) for p in products if p.category_id == main.id and p.subcategory_id is None],
            "subcategories": [
                {"id": s.id, "name": s.name, "display_order": s.display_order,
                 "products": [prod(p) for p in products if p.category_id == main.id and p.subcategory_id == s.id]}
                for s in subs
            ],
        })
    return tree


def _product_or_404(product_id: int) -> PortalProduct:
    product = db.session.get(PortalProduct, product_id)
    if product is None or not product.is_active:
        raise NotFoundError("Product not found.")
    return product


def weight_options(product_id: int, customer_id: int) -> dict:
    product = _product_or_404(product_id)
    overrides = {
        row.bracket_id: float(row.price_per_kg)
        for row in db.session.query(PortalCustomerPrice).filter_by(customer_id=customer_id).all()
    }
    brackets = [
        {"id": b.id, "min_weight": b.min_weight, "base_price_per_kg": float(b.price_per_kg),
         "client_price_per_kg": overrides.get(b.id)}
        for b in product.brackets
    ]
    return {
        "weight_options": sorted(b["min_weight"] for b in brackets),
        "brackets": brackets,
        "free_shipping_threshold": product.free_shipping_threshold,
    }


def packaging_options() -> list[dict]:
    rows = db.session.query(PortalPackagingType).filter_by(is_active=True).order_by(PortalPackagingType.name).all()
    return [{"id": r.id, "name": r.name, "extra_cost": float(r.extra_cost), "cost_type": r.cost_type} for r in rows]


def payment_options() -> list[dict]:
    rows = db.session.query(PortalPaymentTerm).filter_by(is_active=True).order_by(PortalPaymentTerm.adjustment).all()
    return [{"id": r.id, "name": r.name, "adjustment": float(r.adjustment), "adjustment_type": r.adjustment_type}
            for r in rows]


def delivery_options() -> dict:
    return {
        "methods": [
            {"id": "factory", "name": "Ex-Factory Delivery", "cost": 0},
            {"id": "customer", "name": "Delivery to Customer", "cost": float(delivery_cost())},
        ],
        "default_method": get_setting("delivery_method", "factory"),
    }


def calculate(customer_id: int, product_id: int, weight_kg: int, packaging_id: int, payment_term_id: int,
              delivery_method: str = "factory") -> dict:
    if delivery_method not in DELIVERY_METHODS:
        raise InvalidInputError("Unknown delivery method.", "delivery_method")
    if not isinstance(weight_kg, int) or weight_kg <= 0:
        raise InvalidInputError("weight_kg must be a positive whole number.", "weight_kg")
    product = _product_or_404(product_id)
    brackets = sorted(product.brackets, key=lambda b: b.min_weight)
    if not brackets:
        raise InvalidInputError("No price brackets are defined for this product.", "product_id")
    packaging = db.session.get(PortalPackagingType, packaging_id)
    payment = db.session.get(PortalPaymentTerm, payment_term_id)
    if packaging is None or not packaging.is_active:
        raise InvalidInputError("Unknown packaging.", "packaging_id")
    if payment is None or not payment.is_active:
        raise InvalidInputError("Unknown payment term.", "payment_term_id")

    bracket = next((b for b in reversed(brackets) if weight_kg >= b.min_weight), brackets[0])
    override = db.session.query(PortalCustomerPrice).filter_by(customer_id=customer_id, bracket_id=bracket.id).first()
    per_kg = _d(override.price_per_kg if override is not None else bracket.price_per_kg)

    base = per_kg * weight_kg
    pack_cost = base * _d(packaging.extra_cost) / 100 if packaging.cost_type == "percent" else _d(packaging.extra_cost)
    free_shipping = delivery_method == "customer" and weight_kg >= product.free_shipping_threshold
    deliv = delivery_cost() if delivery_method == "customer" and not free_shipping else Decimal(0)
    subtotal = base + pack_cost + deliv
    adjust = Decimal(0)
    if _d(payment.adjustment) != 0:
        adjust = subtotal * _d(payment.adjustment) / 100 if payment.adjustment_type == "percent" else _d(payment.adjustment)
    return {
        "product": product, "packaging": packaging, "payment": payment,
        "price_per_kg": float(per_kg), "has_special_price": override is not None,
        "base_price": _round(base), "packaging_cost": _round(pack_cost), "delivery_cost": _round(deliv),
        "payment_adjustment": _round(adjust), "total_price": _round(subtotal + adjust),
        "free_shipping": free_shipping,
    }
