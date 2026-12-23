# Roadmap

Each phase is a heading `### Phase N — ...` (day, week, milestone or sprint also work) with its tasks as checkboxes: `[ ]` open, `[~]` started, `[x]` done. Each phase's `tasks.md` comes from here.

### Phase 1 — Volume discount

**Goal:** invoice a large order with its discount and no manual maths.

- [x] `issue_invoice` returns discount and total for an amount.

**Done when**
- Both scenarios are green and no mutant survives in `shop.domain.invoicing`.

### Phase 2 — Coupons

**Goal:** let a customer apply a coupon to an order.

- [ ] `Coupon` contract with its code, percentage and expiry date.
- [ ] `issue_invoice` accepts a valid coupon and rejects an expired one.

**Done when**
- A coupon that expired yesterday is rejected; one that expires today is not.
