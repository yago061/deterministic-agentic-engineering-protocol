# Flows

## <Main flow>

```mermaid
sequenceDiagram
    actor U as User
    participant A as API
    participant D as Domain
    U->>A: request
    A->>D: validated command
    alt accepted
        D-->>U: result
    else rejected
        D-->>U: reason
    end
```

## States of <entity>

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> confirmed: confirm
    draft --> [*]: cancel
    confirmed --> [*]
```
