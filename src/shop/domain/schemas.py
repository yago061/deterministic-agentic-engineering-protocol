"""Contracts of the domain."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    amount: Decimal = Field(ge=0, decimal_places=2)


class Invoice(BaseModel):
    model_config = ConfigDict(frozen=True)

    discount: Decimal = Field(ge=0, decimal_places=2)
    total: Decimal = Field(ge=0, decimal_places=2)
