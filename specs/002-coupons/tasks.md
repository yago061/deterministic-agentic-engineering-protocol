# Tasks · Phase 2 — Coupons

**Goal:** let a customer apply a coupon to an order.

- [x] **T1** · `Coupon` contract, and `issue_invoice` accepts a valid coupon and rejects an expired one · covers AC1 to AC4

**Done when**

- A coupon that expired yesterday is rejected; one that expires today is not.
- No mutant survives in `shop.domain.invoicing`.
