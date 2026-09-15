# Decision 1 — Separate the Control Plane from the Runtime Plane

## The intuition

The system used to configure a product usually has a different job from the system
serving live traffic. Configuration favors correctness, review and auditability.
Serving favors low latency, availability and bounded dependencies.

Our **Studio** is the control plane. It owns authoring, versions, permissions,
evaluations and promotions. The **Super Agent** is the runtime plane. It interprets a
request, discovers approved capabilities, plans and executes.

```mermaid
flowchart LR
    B["Builders"] --> S["Studio control plane"]
    S --> R["Published registry"]
    U["Users"] --> A["Super Agent runtime"]
    R --> A
```

## The invariant

Runtime may consume published, environment-scoped capability contracts. It must not
read mutable drafts or depend on the Studio user interface being available.

## Failure avoided

If every user request queried authoring tables, a Studio outage could stop runtime
traffic. A half-edited draft could also change production behavior without review.
Publishing creates a deliberate boundary between configuration and serving.

## Trade-off

The registry becomes an eventually consistent read model. Publication and
retirement must therefore be idempotent and observable. The extra model is justified
because it isolates production serving from governance activity.

## Where this pattern appears elsewhere

- Kubernetes control plane versus worker/data plane
- feature-flag administration versus local flag evaluation
- continuous-delivery configuration versus deployed workloads
- model registry versus inference serving

## Interview framing

State the different availability and latency goals first. Then explain why runtime
has a small, stable dependency surface and how configuration reaches it safely.
