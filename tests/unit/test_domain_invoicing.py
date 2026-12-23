from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from shop.domain.invoicing import issue_invoice
from shop.domain.schemas import Order


def _discount(amount: str) -> Decimal:
    return issue_invoice(Order(amount=Decimal(amount))).discount


@given(st.decimals(min_value=0, max_value=1_000_000, places=2))
def test_discount_plus_total_is_always_the_amount(amount: Decimal) -> None:
    invoice = issue_invoice(Order(amount=amount))
    assert invoice.discount + invoice.total == amount


def test_the_exact_threshold_already_gets_the_discount() -> None:
    assert _discount("100.00") == Decimal("10.00")


def test_half_a_cent_is_rounded_in_favour_of_the_customer() -> None:
    assert _discount("100.05") == Decimal("10.01")


def test_a_negative_amount_is_rejected_by_the_contract() -> None:
    with pytest.raises(ValidationError):
        Order(amount=Decimal("-0.01"))
