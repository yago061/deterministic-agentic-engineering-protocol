"""Invoicing rules."""

from decimal import ROUND_HALF_UP, Decimal

from shop.domain.schemas import Invoice, Order

DISCOUNT_FROM = Decimal("100")
DISCOUNT_RATE = Decimal("0.10")
CENT = Decimal("0.01")


def issue_invoice(order: Order) -> Invoice:
    """Applies the volume discount (specs/001-example-feature)."""
    if order.amount < DISCOUNT_FROM:
        return Invoice(discount=Decimal(0), total=order.amount)
    discount = (order.amount * DISCOUNT_RATE).quantize(CENT, ROUND_HALF_UP)
    return Invoice(discount=discount, total=order.amount - discount)
