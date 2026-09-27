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

The registry adds a publication/read-model boundary. Its current SQL implementation
updates transactionally; eventual consistency becomes relevant if we later replicate or
cache it for serving. Publication and retirement must be idempotent and observable.
Logical separation alone does not give independent failure domains.

## Where this pattern appears elsewhere

- Kubernetes control plane versus worker/data plane
- feature-flag administration versus local flag evaluation
- continuous-delivery configuration versus deployed workloads
- model registry versus inference serving

## Interview framing

State the different availability and latency goals first. Then explain why runtime
has a small, stable dependency surface and how configuration reaches it safely.

## Current code and learning drill

**Status:** Implemented Studio and registry foundations; runtime separation is a target contract until Task 006.

Read [registry.py](../../../services/studio_api/registry.py), especially publish and SqlCapabilitySearch.search.
Inspect the relevant scenarios in [verification source](../../../services/studio_api/tests/test_manifest_registry.py).

**Exercise:** Trace a publication transaction and then a registry query. Which fields come from immutable manifest data? Which authoring changes can reach an ACTIVE entry?

**Expected reasoning:** The current registry is a SQL projection in the same database and publication is transactional. Runtime replication/caching could introduce eventual consistency later. Splitting logical planes alone does not remove the database as a shared failure domain.

**Alternative and evolution:** A single application is simpler for a prototype. Separate serving deployment/caches when measured authoring outages or query contention threaten serving objectives.

After changing this component, record the exact new test names and the observed result here.

Existing test to inspect: `test_supersession_preserves_history_and_one_active_entry`. This documentation update did not rerun it.
