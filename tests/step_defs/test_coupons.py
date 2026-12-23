from datetime import date
from decimal import Decimal

from pytest_bdd import given, parsers, scenarios, then, when

from shop.domain.invoicing import issue_invoice
from shop.domain.schemas import Coupon, CouponExpiredError, Invoice, Order

scenarios("coupons.feature")


@given(parsers.parse("an order of {amount} euros"), target_fixture="order")
def _order(amount: str) -> Order:
    return Order(amount=Decimal(amount))


@given(parsers.parse("a {percentage:d}% coupon that expires on {day}"), target_fixture="coupon")
def _coupon(percentage: int, day: str) -> Coupon:
    return Coupon(code="WELCOME", percentage=percentage, expires_on=date.fromisoformat(day))


@when(parsers.parse("the invoice is issued on {day}"), target_fixture="outcome")
def _outcome(order: Order, coupon: Coupon, day: str) -> Invoice | CouponExpiredError:
    try:
        return issue_invoice(order, coupon, date.fromisoformat(day))
    except CouponExpiredError as error:
        return error


@then(parsers.parse("the discount is {amount} euros"))
def _discount(outcome: Invoice | CouponExpiredError, amount: str) -> None:
    assert isinstance(outcome, Invoice)
    assert outcome.discount == Decimal(amount)


@then(parsers.parse("the total is {amount} euros"))
def _total(outcome: Invoice | CouponExpiredError, amount: str) -> None:
    assert isinstance(outcome, Invoice)
    assert outcome.total == Decimal(amount)


@then("it is rejected because the coupon has expired")
def _rejected(outcome: Invoice | CouponExpiredError) -> None:
    assert isinstance(outcome, CouponExpiredError)


@then("there is no invoice")
def _no_invoice(outcome: Invoice | CouponExpiredError) -> None:
    assert not isinstance(outcome, Invoice)
