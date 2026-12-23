"""Contracts of the domain."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    amount: Decimal = Field(ge=0, decimal_places=2)


class Invoice(BaseModel):
    model_config = ConfigDict(frozen=True)

    discount: Decimal = Field(ge=0, decimal_places=2)
    total: Decimal = Field(ge=0, decimal_places=2)


class Coupon(BaseModel):
    """Strict: no text, float or bool as percentage, and no datetime as expiry date."""

    model_config = ConfigDict(frozen=True, strict=True)

    # At least one character that is neither blank nor a control or zero-width character.
    code: str = Field(pattern=r"[^\s\p{C}]")
    percentage: int = Field(ge=1, le=100)
    expires_on: date  # the last day on which it is valid


class CouponExpiredError(Exception):
    """The invoice is dated after the last valid day of the coupon."""

    def __init__(self, code: str) -> None:
        super().__init__(f"Coupon {code} has expired")
