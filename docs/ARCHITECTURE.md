# Architecture

## Invariants

1. PostgreSQL is authoritative; Redis is coordination only.
2. Framework types do not cross the runtime adapter boundary.
3. The model proposes; deterministic code authorizes.
4. Tool inputs/outputs are validated and treated as untrusted.
5. Side effects are idempotent and high-risk effects require approval.
6. Every tenant query includes a workspace boundary.
7. Public events expose decisions and evidence, never hidden reasoning.

## Runtime lifecycle

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Planning
    Planning --> Running
    Running --> WaitingForApproval
    WaitingForApproval --> Running: approved
    WaitingForApproval --> Running: rejected
    Running --> Succeeded
    Running --> Failed
    Queued --> Cancelled
    Running --> Cancelled
```

The provider boundary supports both a deterministic offline implementation and an OpenAI Responses API implementation. OpenAI planning uses strict Pydantic structured output. Regardless of provider, deterministic code replaces model-supplied risk labels with authoritative tool metadata, then rejects cycles, unknown dependencies, unauthorized tools, and excess steps. The worker persists plan revisions and graph checkpoints, advances ready steps, and emits ordered events.

## Approval binding

```mermaid
sequenceDiagram
    participant A as Agent runtime
    participant P as Policy engine
    participant D as PostgreSQL
    participant O as Operator
    participant T as Tool adapter
    A->>P: normalized tool proposal
    P-->>A: approval required
    A->>D: arguments hash + checkpoint
    O->>D: resolve exact hash
    D-->>A: durable resume command
    A->>T: execute with idempotency key
    T->>D: persist one outcome
```

## Package boundaries

- `api`: transport and response mapping.
- `planning`: provider-independent plan schema and validation.
- `llm`: provider protocol, selection factory, deterministic adapter, and OpenAI Responses API adapter.
- `runtime`: execution, checkpoints, events, approval interrupts.
- `tools`: registry, policy, built-in adapters.
- `artifacts`: opaque local storage adapter.
- `models`/`database`: SQLAlchemy persistence.

## Failure handling

- Duplicate queue jobs are safe because completed calls are found by deterministic idempotency keys.
- An unknown side-effect outcome is not retried blindly.
- Event replay reads PostgreSQL after the client’s `Last-Event-ID`.
- Approval expiry and rejection never report the action as completed.
- Cancellation is cooperative and checked before work advances.
