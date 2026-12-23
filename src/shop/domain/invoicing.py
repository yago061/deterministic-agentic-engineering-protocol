"""Invoicing rules."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from shop.domain.schemas import Coupon, CouponExpiredError, Invoice, Order

DISCOUNT_FROM = Decimal("100")
DISCOUNT_RATE = Decimal("0.10")
CENT = Decimal("0.01")


def issue_invoice(order: Order, coupon: Coupon | None = None, today: date | None = None) -> Invoice:
    """Applies the larger of the volume and coupon discounts (specs 001 and 002)."""
    rate = DISCOUNT_RATE if order.amount >= DISCOUNT_FROM else Decimal(0)
    if coupon is not None:
        if today is None or isinstance(today, datetime):
            raise ValueError("today must be a date without time when there is a coupon")
        if today > coupon.expires_on:
            raise CouponExpiredError(coupon.code)
        rate = max(rate, Decimal(coupon.percentage) / 100)
    discount = (order.amount * rate).quantize(CENT, ROUND_HALF_UP) if rate else Decimal(0)
    return Invoice(discount=discount, total=order.amount - discount)
