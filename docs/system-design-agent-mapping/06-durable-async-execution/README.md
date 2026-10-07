# Decision 6 — Treat Long Evaluations as Durable Workflows

## The intuition

An evaluation can outlive an HTTP request, browser session, access token or provider
credential. Accepted work therefore lives in persisted job state, not in the
submitter's process.

## The execution model

1. The API validates and persists an EvaluationRun.
2. Dataset cases are materialized in bounded, resumable pages.
3. Workers claim cases using leases and fencing tokens.
4. External calls happen outside database transactions.
5. Results commit only while ownership and fence still match.
6. Reconciliation repairs expired or inconsistent state.

## The invariant

At-least-once attempts must produce at-most-one logical result. A stale worker may
finish physical work, but it cannot commit after its lease/fence is invalid.

## Important distinctions

| Mechanism | What it actually guarantees |
|---|---|
| idempotency key | duplicate logical submission is recognized |
| lease | ownership expires after silence |
| heartbeat | a healthy owner extends its lease |
| fencing token | a stale owner cannot write |
| transport deadline | bounds a cooperative transport; an ignoring adapter may continue |
| reconciliation | repairs recoverable state while scheduling, storage and repair logic remain available |

A fence does not physically cancel a model call. A Python future cancellation does
not necessarily stop a running thread. The transport adapter needs a real deadline,
and side-effecting invocations need stable idempotency identities.

## Scale lesson

Batching ingestion is insufficient if every case completion rescans the entire run.
Counters and aggregates must be incremental, database-aggregated or streamed with
bounded memory.

## Interview framing

Trace one worker crash from claim through lease expiry, reclaim and rejection of the
late write. Then state the delivery guarantee precisely instead of claiming
"exactly once."


## Current implementation checkpoint

Task 004.2 now implements durable run state, materializer leases/fences, case leases,
incremental counters, persisted dispatch ordering, due reconciliation and bounded call
pools. Independent review also produced a useful system-design lesson: adding the
right mechanism is not enough if one retry, evaluator or repair path bypasses it.

Task 004.3 closed and recorded local verification of these end-to-end properties:

- every physical provider request receives admission;
- every external-I/O adapter receives deadline and cancellation context;
- fairness excludes work that cannot run now;
- normal completion does not rescan the run after every case;
- bounded repair pages cannot permanently hide later anomalies or publish stale
  aggregates.

This is the distinction an architecture review should make between a locally plausible
component and a system-wide invariant.

## Current code and learning drill

**Status:** Task 004.3 implemented and locally verified; distributed provider coordination remains deferred.

Read [evaluation_worker.py](../../../services/studio_api/evaluation_worker.py), especially _owned, heartbeat, _checkpoint_execution and EvaluationReconciler.reconcile_one.
Inspect the relevant scenarios in [verification source](../../../services/studio_api/tests/test_evaluation_closure.py).

**Exercise:** Worker A checkpoints a target result, then loses its lease during a judge call. Worker B takes over. Which step can be reused, and what blocks A's late write?

**Expected reasoning:** The saved target response can be reused for missing judges; a fence protects accepted evidence. A stable invocation ID prevents duplicate real side effects only if the downstream service enforces it.

**Alternative and evolution:** An in-memory background task suffices for disposable work. Durable jobs are justified when accepted work must survive process/session failure. A dedicated broker is a future choice based on queue pressure and operational requirements.

After changing this component, record the exact new test names and the observed result here.

Existing test to inspect: `test_postgres_materializer_lease_takeover_fences_stale_owner`. This documentation update did not rerun it.
