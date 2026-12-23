from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from shop.domain.invoicing import issue_invoice
from shop.domain.schemas import Coupon, CouponExpiredError, Invoice, Order

EXPIRY = date(2027, 1, 31)
# Any amount, and more often the ones around the volume threshold.
CENTS = st.integers(min_value=0, max_value=100_000_000) | st.integers(0, 20_000)
PERCENTAGES = st.integers(min_value=1, max_value=100)


def _order(amount: str) -> Order:
    return Order(amount=Decimal(amount))


def _coupon(**changes: Any) -> Coupon:
    return Coupon(**{"code": "WELCOME", "percentage": 20, "expires_on": EXPIRY, **changes})


def _invoice(amount: str, percentage: int) -> Invoice:
    return issue_invoice(_order(amount), _coupon(percentage=percentage), EXPIRY)


# Amounts


@given(CENTS, PERCENTAGES)
def test_the_customer_gets_the_larger_discount_and_never_both(cents: int, percentage: int) -> None:
    # In whole cents, half a cent up: an independent calculation of the same rule.
    by_coupon = (cents * percentage + 50) // 100
    by_volume = (cents * 10 + 50) // 100 if cents >= 10_000 else 0
    amount = Decimal(cents).scaleb(-2)

    invoice = issue_invoice(Order(amount=amount), _coupon(percentage=percentage), EXPIRY)

    assert invoice.discount == Decimal(max(by_coupon, by_volume)).scaleb(-2)
    assert invoice.discount + invoice.total == amount


@pytest.mark.parametrize(
    ("amount", "percentage", "discount", "total"),
    [
        pytest.param("0.10", 15, "0.02", "0.08", id="half a cent favours the customer"),
        pytest.param("50.00", 100, "50.00", "0.00", id="100% leaves nothing to pay"),
        pytest.param("50.00", 1, "0.50", "49.50", id="smallest percentage"),
        pytest.param("0.00", 20, "0.00", "0.00", id="empty order"),
        pytest.param("99.99", 5, "5.00", "94.99", id="no volume discount below 100"),
        pytest.param("100.00", 5, "10.00", "90.00", id="volume discount from 100"),
        pytest.param("200.00", 10, "20.00", "180.00", id="a tie is not added up"),
    ],
)
def test_discount_and_total(amount: str, percentage: int, discount: str, total: str) -> None:
    invoice = _invoice(amount, percentage)
    assert (invoice.discount, invoice.total) == (Decimal(discount), Decimal(total))


# Dates


@given(st.dates(min_value=date(2, 1, 1)), st.integers(min_value=0, max_value=365))
def test_a_coupon_is_valid_up_to_and_including_its_expiry_date(expiry: date, days: int) -> None:
    today = expiry - timedelta(days=days)
    invoice = issue_invoice(_order("50.00"), _coupon(expires_on=expiry), today)
    assert invoice.discount == Decimal("10.00")


@given(st.dates(max_value=date(9998, 12, 31)), st.integers(min_value=1, max_value=365))
def test_a_coupon_is_rejected_from_the_day_after_it_expires(expiry: date, days: int) -> None:
    today = expiry + timedelta(days=days)
    with pytest.raises(CouponExpiredError):
        issue_invoice(_order("50.00"), _coupon(expires_on=expiry), today)


def test_an_expired_coupon_is_rejected_even_if_the_volume_discount_is_larger() -> None:
    with pytest.raises(CouponExpiredError):
        issue_invoice(_order("200.00"), _coupon(percentage=5), EXPIRY + timedelta(days=1))


def test_the_error_names_the_expired_coupon() -> None:
    with pytest.raises(CouponExpiredError, match="SUMMER-27"):
        issue_invoice(_order("50.00"), _coupon(code="SUMMER-27"), EXPIRY + timedelta(days=1))


# In both errors, the message starts with the name of the wrong argument.


def test_a_coupon_without_today_is_an_error() -> None:
    with pytest.raises(ValueError, match="^today "):
        issue_invoice(_order("50.00"), _coupon())


@pytest.mark.parametrize("today", [datetime(2027, 1, 31), datetime(2027, 1, 30, 12, 30)])
def test_today_with_a_time_is_an_error(today: datetime) -> None:
    with pytest.raises(ValueError, match="^today "):
        issue_invoice(_order("50.00"), _coupon(), today)


# Without a coupon


def test_without_any_discount_the_amounts_are_written_as_before() -> None:
    # Compared as text: Decimal("0") == Decimal("0.00"), so == would miss the change.
    invoice = issue_invoice(_order("50"))
    assert (str(invoice.discount), str(invoice.total)) == ("0", "50")


@given(CENTS, st.dates())
def test_today_without_a_coupon_changes_nothing(cents: int, today: date) -> None:
    order = Order(amount=Decimal(cents).scaleb(-2))
    assert issue_invoice(order, today=today) == issue_invoice(order)


# Contract


@pytest.mark.parametrize("percentage", [1, 100])
def test_the_percentage_limits_are_valid(percentage: int) -> None:
    assert _coupon(percentage=percentage).percentage == percentage


@given(st.integers(max_value=0) | st.integers(min_value=101))
def test_a_percentage_out_of_range_is_rejected(percentage: int) -> None:
    with pytest.raises(ValidationError):
        _coupon(percentage=percentage)


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"percentage": 12.5}, id="fractional percentage"),
        pytest.param({"percentage": "20"}, id="percentage as text"),
        pytest.param({"percentage": True}, id="percentage as a boolean"),
        pytest.param({"percentage": None}, id="no percentage"),
        pytest.param({"code": ""}, id="empty code"),
        pytest.param({"code": " \t\n"}, id="whitespace code"),
        pytest.param({"code": "\u00a0"}, id="no-break space code"),
        pytest.param({"code": "\u200b"}, id="zero-width space code"),
        pytest.param({"code": None}, id="no code"),
        pytest.param({"expires_on": datetime(2027, 1, 31)}, id="expiry with a time"),
        pytest.param({"expires_on": "2027-01-31"}, id="expiry as text"),
        pytest.param({"expires_on": None}, id="no expiry"),
    ],
)
def test_an_invalid_coupon_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _coupon(**changes)


@pytest.mark.parametrize("code", ["A", " A ", "\u00d1", "-"])
def test_one_visible_character_is_enough_and_the_code_is_kept_as_is(code: str) -> None:
    assert _coupon(code=code).code == code
