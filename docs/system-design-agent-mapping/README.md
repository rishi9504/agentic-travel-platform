# System Design Through an Agent Platform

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

These pages describe implemented architecture through Task 004.2, including its
documented process-local limits and the adversarial gaps isolated for Task 004.3.
Future tasks should extend the relevant chapter rather than creating a separate
review pack.
