# ADR 006 — Bounded orchestration over current release authority

Status: Accepted implementation direction for Task 006; runtime implementation pending.
Date: 2026-10-19.
Design: [Task 006](../design/006-super-agent-runtime.md).

## Context

005.2 separates lifecycle approval, immutable release intent and current exposure.
An ACTIVE capability descriptor is a discovery result, not an invocation permission.
A planner also cannot manufacture a capability, endpoint or right by emitting text.

## Decision

Use a provider-neutral typed Python state machine with deterministic local adapters first.
Retrieve a bounded authorized candidate set, validate one of four plan variants, and execute
sequential steps through a shared authority gate. DIRECT_TOOL operates inside a selected
released agent's dependency context. Select canary candidates through rollout authority rather
than treating them as additional ACTIVE registry entries. Persist a stable server-owned bucket.

Pin exact execution identity and recheck current authority before each call and after its return.
Release locks before external work. Drift blocks the plan; no automatic latest-version substitution.
Honor existing no-route semantics, including an invalid allocated canary. General consumption,
nonproduction preview and allowed operations are explicit separate checks.

Use bounded synchronous execution with durable safe observations and idempotent submission.
Process loss becomes INTERRUPTED after the deadline, without automatic external replay.
Use explicit offline harness authority for evaluation; never reuse evaluator grants for public serving.

## Alternatives

A free-form agent loop is flexible but makes termination and authority hard to inspect.
A graph framework may become useful for durable human waits or branch joins; neither is needed
for the initial sequential slice. Always resolving latest breaks reproducibility; trusting cached
eligibility breaks revocation. Holding locks across tools blocks governance without guaranteeing
remote rollback. An in-memory-only request loses audit and duplicate-submission protection.

## Consequences and limits

More typed contracts and repeated reads buy an explainable security/termination boundary.
The shared governance lock remains a throughput limit. Local fake adapters prove orchestration,
not remote permissions or real traffic. A call admitted before revocation may finish physically;
rejected result acceptance cannot undo it. Unknown writes and unsupported permissions remain blocked.

Adopt a durable engine when restart-surviving workflows or human waits are required; consider
parallel reads for measured critical-path latency, shared quota coordination before multi-process
provider claims, and hybrid retrieval for measured candidate-recall failures.

## Failure drill and evidence

Retrieve v1, then PAUSE before dispatch. The adapter must never run.
Pause during an admitted call: reject stale result acceptance and prevent another call;
do not claim the physical operation was cancelled.

Existing anchors: [rollout selection](../../services/studio_api/rollout_domain.py),
[release authority](../../services/studio_api/release_domain.py),
[registry](../../services/studio_api/registry.py).
Planned tests: test_runtime_revocation_before_dispatch_prevents_invocation,
test_runtime_revocation_during_call_rejects_result and
test_runtime_canary_bucket_is_stable_on_replay.
Replace planned references with actual source/tests and observed results when 006 completes.
