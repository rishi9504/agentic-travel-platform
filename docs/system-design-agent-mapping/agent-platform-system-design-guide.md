# Designing a Production-Oriented Agent Platform

Agent applications often begin with a prompt, a few tools and one model call. That
is enough to prove an interaction, but it does not answer the production questions:
Who may change the behavior? What exactly was evaluated? Which version is serving?
What survives a crash? How is a capability discovered without sending the entire
catalog to a model?

This project uses an agent platform to study those broader system-design problems.

## Begin with responsibilities, not services

The platform has three planes:

- **Studio control plane:** authoring, versioning, authorization, evaluation,
  promotion and audit.
- **Super Agent runtime plane:** request understanding, candidate retrieval,
  planning, invocation and verification.
- **Product plane:** the user-facing travel experience.

These are responsibility boundaries before they are deployment boundaries. On a
small installation they may share one server. At scale they may use separate
services, databases and failure domains. The important decision is that a runtime
request does not depend on mutable Studio state.

## Make behavior referentially stable

An agent is more than source code. Its prompt, model selection, parameters, tool
dependencies, schemas, routing examples, permissions and risk metadata all influence
behavior. Those inputs belong to a versioned manifest.

Once submitted, the version freezes. Evaluations and approvals refer to that exact
identity. If anything behavior-changing is edited, the platform creates a new
version. This produces a trustworthy chain:

```text
immutable target + immutable dataset + immutable evaluators + execution config
                                ↓
                         reproducible evidence
```

## Keep discovery bounded

An orchestrator should not know every service endpoint and should not paste every
agent description into every model prompt. The Capability Registry exposes only
published logical capabilities for an environment. Retrieval produces a small
candidate set; deterministic policy and health filters narrow it before model-based
planning.

This combines a familiar search-system pattern—candidate generation followed by
ranking—with a security boundary. A model never grants itself access to a capability
that retrieval policy excluded.

## Treat evaluation as a data system

Evaluation is not a button that calls a judge model. It is an evidence pipeline with
versioned inputs, asynchronous execution, structured failures, aggregates, artifacts
and provenance.

The browser submits a run and receives its identity. Workers execute the durable job
independently, so logout does not cancel accepted work. Large datasets are paged and
checkpointed. A worker crash is handled through lease expiry and reconciliation.
Fencing rejects a late result from the old owner.

The platform retains separate quality dimensions because correctness, safety,
latency and cost are not interchangeable. Promotion policy may combine them, but the
raw evidence remains inspectable.

## Be precise about distributed guarantees

Many designs sound correct at one scope and fail at another. A quota limiter keyed
by run protects one run but not a provider shared by many runs. A uniqueness
constraint prevents duplicate rows but does not stop two materializers from
advancing the same cursor. A timeout that ignores the network transport stops
waiting but may leave the physical call running.

For every guarantee, ask:

- Is it local to one function, process, host, cluster or provider account?
- Which actors can race?
- Which state is durable?
- What happens after duplicate delivery?
- Can a stale actor still create a side effect?
- Which adversarial test demonstrates the claim?

## Let infrastructure follow evidence

A production-oriented architecture can start on one Lightsail instance. Docker
Compose preserves service boundaries at low cost. PostgreSQL can move out first when
state durability or resource contention requires it. Workers can move next when
queue delay requires independent scaling. Kubernetes becomes justified when replica
count, deployment coordination, availability or team boundaries create enough
operational pressure.

That evolution is a system-design answer in itself:

```text
one host
→ managed state
→ independently scaled compute
→ multiple failure domains
→ orchestration platform when measured complexity warrants it
```

## A reusable review method

For every new component, work through:

1. **Requirements:** traffic, latency, availability, security, retention and cost.
2. **Constraints:** what is true today, including team and operational capacity.
3. **Options:** at least two plausible designs.
4. **Trade-offs:** what becomes simpler and what new failure is introduced.
5. **Decision:** the smallest design that preserves the required invariants.
6. **Failure modes:** timeout, duplicate, crash, partition, stale writer and overload.
7. **Evolution trigger:** a measurement that justifies the next component.

There is no universally best architecture. There is only an architecture whose
trade-offs fit its current constraints and whose boundaries permit safe evolution.
