from decimal import Decimal

from pytest_bdd import given, parsers, scenarios, then, when

from shop.domain.invoicing import issue_invoice
from shop.domain.schemas import Invoice, Order

scenarios("volume_discount.feature")


@given(parsers.parse("an order of {amount} euros"), target_fixture="order")
def _order(amount: str) -> Order:
    return Order(amount=Decimal(amount))


@when("the invoice is issued", target_fixture="invoice")
def _invoice(order: Order) -> Invoice:
    return issue_invoice(order)


@then(parsers.parse("the discount is {amount} euros"))
def _discount(invoice: Invoice, amount: str) -> None:
    assert invoice.discount == Decimal(amount)


@then(parsers.parse("the total is {amount} euros"))
def _total(invoice: Invoice, amount: str) -> None:
    assert invoice.total == Decimal(amount)
