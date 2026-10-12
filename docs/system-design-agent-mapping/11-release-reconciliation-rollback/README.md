# Decision 11 — Separate Release Intent, Readiness and Exposure

**Status:** existing lifecycle/registry foundation; release/rollout models planned in
[005.2](../../design/005.2-environment-release-rollout-rollback.md).

## Start with a deployment failure

Studio approves v18, sends deployment work, then loses the connection. Did deployment fail,
succeed, or finish after timeout? Repeating a blind deployment can create duplicates; marking
it successful without observation is also wrong.

Persist a release intent first, execute through a trusted adapter, then accept a matching
fenced observation. This is **desired-state reconciliation**. Its benefit is recoverability;
its cost is temporary disagreement between desired and observed state and the need to expose
that disagreement operationally.

## Keep three records understandable

| Concept | Example |
|---|---|
| Certification | v18 is eligible under policy P and context C until expiry |
| Environment release | PROD selects v18 with binding set B and runtime digest R |
| Traffic revision | v17 receives primary traffic; v18 gets a limited candidate allocation |

A deployed candidate can remain at zero customer traffic. Smoke evidence must identify the
release context and constrained test identity. Deployment success cannot imply safe exposure.

## Why canary needs a separate record here

The current registry permits one ACTIVE provider per capability/environment. Two ACTIVE
rows would violate that invariant. Keep primary discovery in the registry and record the
candidate allocation separately. Full activation atomically swaps the required capability
pointers. Task 006 must consume the rollout contract for real request selection; a local
simulator demonstrates the model only.

## Rollback is another governed activation

v17 was safe last week, but its credential permissions or runtime compatibility may have
changed. Validate the old release against current required eligibility before restoring it.
Create new activation history and point at the exact former artifact/context. Do not edit
the old manifest or erase v18's failed release.

The existing unique registry descriptor for an environment/capability/version also means
"insert v17 again" can fail. Model activation history separately from immutable descriptors.
If no eligible fallback exists, an explicit paused/no-route outcome is preferable to
claiming successful rollback.

## Failure dry run

Controller A receives intent I, times out, and loses its lease. B takes over with a new
fence and commits READY. A returns late. Its callback must match I and the current fence
before any mutation. An old callback cannot activate traffic. For actual cloud side effects,
the destination must also enforce stable operation identity; local fencing protects only
the accepted record.

## Read and test

Current code: [registry.py](../../../services/studio_api/registry.py) publish/change_status
and [domain.py](../../../services/studio_api/domain.py) decide/deprecation.
Inspect the exact-entry early return and capability locks. After implementation, link
actual release reconciliation and activation symbols plus concurrent rollback tests.

Exercise: revoke certification while another transaction activates traffic. Expected:
a serialized valid outcome or conflict, with no newly eligible revoked route. Explain how
an already serving external runtime learns the revocation; database status alone is not
proof the network traffic stopped.

## Alternatives and evolution

Synchronous deployment in the approval request is simple but fragile across timeouts.
A transactional outbox becomes useful when database intent must be delivered to a separate
controller/broker. It is deferred here, not claimed as implemented. A saga would apply to
a genuine multi-step distributed operation with defined compensations; do not use the name
as a synonym for any background job. Destination-account trust/signature validation remains
a future deployment design.


## Implemented foundation checkpoint - 2026-10-12

`release_domain.create` persists an immutable intent plus a separate `ReleaseExecution`.
`ReleaseWorker.run_once` claims and commits, calls its trusted local adapter without SQL
locks, then commits `accept`. This is desired-state reconciliation rather than synchronous
work in an approval transaction. `ReleaseEvent` describes accepted or rejected observations;
it does not make this database an event-sourced system. The lease/fence is a database
acceptance boundary, not a promise that an external write was cancelled.

Worked crash: process A commits DEPLOY claim then disappears. Its lease expires; process B
claims with the same operation identity and a newer fence. A's late result is rejected; B's
matching result queues a separately checked SMOKE phase. A smoke PASS yields simulated READY,
never traffic. Tests: `test_release_lease_takeover_rejects_old_and_expired_callback` and
`test_release_restart_readiness_is_simulated_zero_and_does_not_publish` in
[test_releases.py](../../../services/studio_api/tests/test_releases.py).

Exercise: cancel while a callback is waiting on governance. Expected: cancellation advances
the fence and commits; the callback returns false, observed state stays CANCELLED, and no
registry descriptor is published. `test_release_cancel_and_callback_are_serialized` forces
this PostgreSQL order. Receipt retries also recheck context and cannot revive invalid intent.

This mechanism costs persisted queue/lease records, repeated authority checks and global
mutex contention. Prefer a synchronous local operation only when it cannot outlive the
transaction and has no external uncertainty. Move to a destination controller/outbox when
release work must cross processes/accounts and measured reconciliation delays exceed the
service objective; preserve stable phase identities and destination trust/idempotency.

The additive foundation and migration are implemented; rollout revisions, registry serving
migration and rollback remain in progress. No cloud deployment or real traffic claim is
made. See the [checkpoint results and lock graph](../../design/005.2-environment-release-rollout-rollback.md#foundation-checkpoint---implemented-2026-10-12).
