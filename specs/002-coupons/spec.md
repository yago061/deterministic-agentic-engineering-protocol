# Coupons

**Status:** approved (2026-12-23)

## Problem
Customers get coupon codes by email, and today somebody applies them by hand.

## What it does
`issue_invoice` accepts an optional coupon and the date of the invoice. A valid coupon takes its percentage off the order. When the volume discount also applies, the customer gets the larger of the two, never both.

## What it does not do
Stacked discounts, single-use coupons, storing coupons, or reading the clock: the date is always an argument.

## Acceptance criteria
- **AC1** · Given an order of €50.00 and a 20% coupon that expires on 2027-01-31, when the invoice is issued on 2027-01-31, then the discount is €10.00 and the total €40.00.
- **AC2** · Given the same order and coupon, when the invoice is issued on 2027-02-01, then it is rejected with `CouponExpiredError` and there is no invoice.
- **AC3** · Given an order of €200.00 and a valid 5% coupon, when the invoice is issued, then the discount is €20.00 (volume, 10%) and the total €180.00.
- **AC4** · Given an order of €200.00 and a valid 25% coupon, when the invoice is issued, then the discount is €50.00 and the total €150.00.

## Contracts
- Input: `Coupon(code, percentage, expires_on)`: `code` with at least one visible character, `percentage` a whole number from 1 to 100, `expires_on` a date.
- Signature: `issue_invoice(order, coupon=None, today=None)`. With a coupon, `today` is required and has no time: a missing one or a `datetime` raises `ValueError`.
- Output: the existing `Invoice(discount, total)`.
- Error: `CouponExpiredError`, with the code of the coupon in its message.

## Edge cases and failures
- A coupon is still valid on the day it expires.
- An expired coupon is rejected even when the volume discount would have been larger.
- Half a cent is rounded in favour of the customer (15% of €0.10 → €0.02).
- A 100% coupon leaves a total of €0.00.
- `today` without a coupon changes nothing.
- Discount plus total always equals the amount.
- Calls without a coupon behave exactly as before (`specs/001-example-feature`).

## Open questions
None.
