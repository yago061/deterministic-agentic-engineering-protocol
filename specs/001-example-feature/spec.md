# Volume discount

**Status:** approved (2026-12-23)

## Problem
Large orders are invoiced like small ones and the discount is applied by hand, with rounding mistakes.

## What it does
When an order of €100 or more is invoiced, it takes 10% off and returns the discount and the total.

## What it does not do
Coupons, taxes, other currencies or stacked discounts.

## Acceptance criteria
- **AC1** · Given an order of €200.00, when the invoice is issued, then the discount is €20.00 and the total €180.00.
- **AC2** · Given an order of €99.99, when the invoice is issued, then the discount is €0.00 and the total €99.99.

## Contracts
- Input: `Order(amount)`, amount ≥ 0 with two decimals.
- Output: `Invoice(discount, total)`, both ≥ 0 with two decimals.
- Error: Pydantic's `ValidationError` for a negative amount.

## Edge cases and failures
- Exactly €100.00 already gets the discount.
- Half a cent is rounded in favour of the customer (€100.05 → €10.01).
- Discount plus total always equals the amount.

## Open questions
None.
