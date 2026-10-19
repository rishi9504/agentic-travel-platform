# ADR 006 — Bounded orchestration over current release authority

Status: Accepted and implemented locally; full regression verification in progress.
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
Enforcing tests in [test_runtime_authority.py](../../services/studio_api/tests/test_runtime_authority.py)
include test_runtime_revocation_before_dispatch_prevents_invocation and
 test_runtime_canary_bucket_is_stable_on_replay. The in-flight barrier and original
snapshot checks are in [test_super_agent.py](../../services/studio_api/tests/test_super_agent.py).
Canonical replay, interruption recovery, bounded pools and offline isolation are in
[test_runtime_lifecycle.py](../../services/studio_api/tests/test_runtime_lifecycle.py).

Actual implementation: [RuntimeService](../../services/super_agent/orchestrator.py),
[RuntimeAuthority](../../services/super_agent/authority.py),
[bounded execution](../../services/super_agent/execution.py),
[canonical store/recovery](../../services/super_agent/store.py), and
[concrete operation contracts](../../services/super_agent/operation_policy.py).

Final result admission and persistence share governance. Request replay returns the same
logical receipt; completed operations are not repeated on replan. Default request/call
caps are eight/sixteen, with sixty-second request and ten-second per-call provider budgets.
A timed-out ignoring adapter retains its physical slot. Final safety SQL may extend wall
time; cooperative cancellation is not a guarantee that a remote effect stopped.

Run `python -m services.super_agent.recovery` for deadline-based INTERRUPTED status repair,
never replay. Retention is configurable; `--purge` explicitly deletes expired terminal
receipts. A durable engine remains preferable once restart-surviving work or human waits
are real requirements. See the [implementation and final validation record](../design/006-super-agent-runtime.md#local-implementation-record---2026-10-19).
