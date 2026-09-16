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
| transport deadline | an external call returns within a bound |
| reconciliation | persisted state eventually reaches a valid state |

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

Task 004.3 therefore verifies five end-to-end properties:

- every physical provider request receives admission;
- every external-I/O adapter receives deadline and cancellation context;
- fairness excludes work that cannot run now;
- normal completion does not rescan the run after every case;
- bounded repair pages cannot permanently hide later anomalies or publish stale
  aggregates.

This is the distinction an architecture review should make between a locally plausible
component and a system-wide invariant.
