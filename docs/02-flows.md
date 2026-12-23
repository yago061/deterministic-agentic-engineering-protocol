# Flows

## Issue an invoice

```mermaid
sequenceDiagram
    actor C as Customer
    participant A as application
    participant D as domain
    C->>A: order
    alt valid amount
        A->>D: Order
        D-->>C: Invoice (discount and total)
    else negative amount
        A-->>C: validation error
    end
```

## Life of an order

```mermaid
stateDiagram-v2
    [*] --> open
    open --> invoiced: issue invoice
    open --> [*]: cancel
    invoiced --> [*]
```
