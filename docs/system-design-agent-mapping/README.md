# System Design Through an Agent Platform

For one continuous reading page with the full sources and an integrated explanation, use the [architecture and design handbook through 005.1](../handbook-through-005.1.md). It is a pinned checkpoint edition; this index tracks later work too.

This folder turns the platform's implementation decisions into reusable system-design
lessons. It is written for learning: start with the intuition, connect it to the
agent platform, examine the failure it prevents, and then practice defending the
trade-off.

The formal architecture remains in [`docs/architecture`](../architecture/). The
implementation contracts and detailed task records remain in
[`docs/design`](../design/). These pages answer a different question:

> What general system-design principle are we learning from this agent-platform
> decision?

## Reading path

| Chapter | Platform decision | General system-design lesson |
|---|---|---|
| [1](01-control-plane-runtime-plane/README.md) | Studio and Super Agent are separate planes | Separate slow governance from latency-sensitive serving |
| [2](02-immutable-artifacts-lifecycle/README.md) | Agent versions freeze before evaluation | Immutable artifacts make releases reproducible |
| [3](03-authorization-and-promotion/README.md) | Persisted scoped RBAC and independent approval | Identity, authority and workflow are different concerns |
| [4](04-capability-registry-routing/README.md) | Runtime discovers published capabilities | Use registries and candidate retrieval instead of hard-coded routing |
| [5](05-evaluation-as-evidence/README.md) | Evaluation measures but never promotes | Evidence production must be separate from policy decisions |
| [6](06-durable-async-execution/README.md) | Evaluations are leased background jobs | Durable state, idempotency and fencing survive retries and crashes |
| [7](07-deployment-and-scale-evolution/README.md) | Logical services may begin on one machine | Preserve boundaries while evolving infrastructure from evidence |
| [8](08-backpressure-fairness-reconciliation/README.md) | Bound physical calls and repair persisted work | Admission, backpressure, fair scheduling and reconciliation |
| [9](09-policy-certification-decisions/README.md) | Govern exact evidence under versioned policy | Deterministic decisions, stale-check races and certification validity |
| [10](10-environment-bindings-compatibility/README.md) | Resolve logical dependencies per environment | Indirection, least privilege and expand–migrate–contract |
| [11](11-release-reconciliation-rollback/README.md) | Separate release intent from exposure | Desired-state reconciliation, fenced callbacks and rollback |
| [12](12-agentic-runtime-travel-patterns/README.md) | Choose tools, workflows and agents deliberately | Bounded orchestration, event reduction and evidence-based optimization |

For a continuous, blog-style explanation, read
[Designing a Production-Oriented Agent Platform](agent-platform-system-design-guide.md).

## How to study each decision

After reading a chapter, answer these without looking back:

1. What constraint created the decision?
2. What invariant does the design preserve?
3. What breaks in the naive design?
4. What alternative did we reject, and under what constraint would it become better?
5. Which metric or failure signal would trigger the next evolution?

The goal is not to memorize the repository. It is to be able to transfer the
reasoning to a different product with different traffic, security and cost
constraints.

## Current boundary

Chapters 1–8 explain foundations implemented through Task 004.3, while identifying future runtime/deployment boundaries. Chapter 9 explains implemented Task 005 offline policy/certification; chapters 10–11 explain implemented local binding/release mechanisms in 005.1/005.2. Chapter 12 explains the local Task 006 bounded runtime, with completed local/CI verification; real providers and travel behavior remain planned.

Before 005 read 3, 5, 8 and 9; before 005.1 read 10; before 005.2 read 11. After each task, follow the [learning documentation contract](../learning-documentation-contract.md): add actual code symbols, exact tests, results and design deviations. See the [discussion ledger](../project-context.md) and [ADRs](../adrs/README.md) for continuity.

Chapters 5, 6 and 12 now include completed 006.1/006.2 browser workspaces and exact-intent observation/reconciliation; see ADR 006.1 and each task design for final verification.
