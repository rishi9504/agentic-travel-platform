# Designing a Production-Oriented Agent Platform

For the full single-page reading edition, including design rationale and complete checkpoint sources, read the [handbook through 005.1](../handbook-through-005.1.md). This shorter guide also mentions subsequent 005.2 work and planned runtime behavior.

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

## Follow one version through the promotion design

Consider TripPlanner v17. Its manifest freezes when submitted. Task 004 evaluates that
exact version against published data and evaluator versions. A quality observation
records what happened, but has no authority to publish an agent.

Task 005 now checks whether those observations meet the chosen versioned policy. The result is
reproducible because policy and evidence identities are explicit. Independent approval
answers a different question: whether an authorized person permits this transition.
Certification records the assertion and its limited validity. These mechanisms are implemented for Task 005's offline scope. Environment context is implemented in 005.1; neither claim alone establishes live deployment or serving authority.

Now suppose a worker repair changes a metric between assessment and approval.
A passing screen cannot be trusted indefinitely. Approval must verify the current evidence
fingerprint, policy and permissions in a transaction. This is the same stale-check problem
seen in inventory allocation, financial limits and access revocation.

## Same artifact does not mean same execution context

The staging agent may use a sandbox ticket backend while production uses a real queue.
The artifact is identical; the dependencies and permitted effects are different.
A versioned binding makes that difference visible. Some retrieval bindings can safely
share authorized production read-only data; others require sanitized snapshots. The
goal is an explicit assurance contract rather than mechanically duplicating every index.

Studio and runtime also have different release schedules. Pin their deployments explicitly.
To introduce a new manifest schema, deploy a runtime that reads both old and new forms
before enabling Studio to emit the new form. Only retire old support after migration.
This is expand–migrate–contract applied to an agent platform.

## Readiness and customer exposure are separate

A production candidate can be deployed with zero customer exposure while constrained
checks run. The release controller records observed readiness; the traffic record decides
which eligible version receives requests. If communication fails, persistent intent and
fenced callbacks let a controller retry without accepting obsolete results.

A rollback is a new decision to activate a previous exact release, not an edit to history.
It must still be compatible and eligible today. The current registry's unique descriptor
constraint makes activation history a concrete schema problem, not just an arrow labeled
"rollback" in a diagram.

Task 005.2 models this locally. Actual cloud rollout and Task 006 runtime enforcement are
later implementations; a database field cannot by itself stop a remote service.

## Use a model where uncertain language requires it

For the live travel companion, route progress and detour distance are deterministic state.
A model can interpret preferences and explain a recommendation. Frequent GPS updates
should reduce into meaningful events before consuming model calls. This combines familiar
event processing with bounded agent orchestration.

A supervisor, specialist agents and reflection loops are tools with costs. Start by
identifying the work each one adds. Prefer a direct tool for exact operations, a workflow
for known sequences, and model planning when results determine the next action.
Evaluate the chosen path and its failures before adding more autonomous components.

## A practical study session

Read one chapter, then open its code and test references. Before executing a test, predict
the database state after a crash or rejected action. Explain one alternative design and
why it would be better under different constraints. After Codex implements a new task,
compare actual behavior with the proposal and update that chapter.

For example, ask: "Does this fence stop a second ticket, or only a second evidence row?"
If you can identify the downstream enforcement boundary, you understand the mechanism.
If the answer is only "we used idempotency," return to the call path and test.
