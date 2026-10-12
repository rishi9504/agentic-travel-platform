# Separate lifecycle approval, environment release and exposure

Date: 2026-09-27; implemented locally 2026-10-12.
Status: Accepted and implemented for local reconciliation and rollout; cloud deferred.

## Context and decision

One version state cannot represent v1 in UAT and v2 in DEV, nor a PROD candidate at
zero traffic. Preserve approved lifecycle milestones, immutable EnvironmentRelease
intent, separate fenced ReleaseExecution observations, and append-only RolloutRevision
and RegistryActivation history. Keep one ACTIVE registry primary per capability/environment;
canary is a separate candidate assignment. READY and VERIFIED carry LOCAL_SIMULATED
assurance. `release_domain.authority` and `rollout_domain.ready/route_eligible` recheck
current policy/certificate/evidence/bindings and roles rather than trusting old approval.

## Alternatives and consequences

Deployment inside the approval transaction is fragile across timeouts and holds locks
while doing uncertain work. A mutable lifecycle field loses environment independence;
two ACTIVE registry entries violate discovery uniqueness. Persisting intent and claiming
outside adapter execution supports restart and fenced acceptance, at the cost of queue
polling, additional history and global governance contention. Database fencing cannot
undo a remote write. Measure p95 lock wait/queue age before environment sharding or
introducing an outbox and authenticated destination controller.

`rollout_domain._activate` atomically switches the entire capability bundle; rollback
reuses descriptors and creates history. All writers use governance before version,
request, agent, sorted run, assignment, sorted capability and descriptor locks. Legacy
rows migrate to LEGACY_UNVERIFIED with no manufactured evidence. Active search excludes
them; authorized history remains readable. Old publication endpoints require current
full release authority, including exact retries. This is an intentional serving change.

## Failure, exercise and verification

If FULL crashes after one capability insert, SQL rolls back the complete bundle,
generation and audit. Exercise: revoke the old release's policy before rollback.
Expected: blocked rollback, unchanged assignment, durable rejection event; PAUSE remains
available. Historical activation is necessary but cannot override current eligibility.

Enforcing code: [release_domain.py](../../services/studio_api/release_domain.py),
[release_worker.py](../../services/studio_api/release_worker.py),
[rollout_domain.py](../../services/studio_api/rollout_domain.py),
[registry.py](../../services/studio_api/registry.py).
Exact tests in [test_releases.py](../../services/studio_api/tests/test_releases.py):
`test_release_lease_takeover_rejects_old_and_expired_callback`,
`test_partial_full_activation_failure_rolls_back_every_capability`,
`test_governed_activation_waiting_behind_revocation_cannot_expose`,
`test_concurrent_full_and_rollback_have_one_generation_winner`, and
`test_upgrade_marks_legacy_registry_unverified_without_inventing_evidence`.

Expiry/revocation fail local selection closed. External stop is not confirmed; runtime
006 must enforce current eligibility at invocation. Real deployment, signing/trust,
cloud IAM and online evaluation are deferred. Read the
[implementation and validation record](../design/005.2-environment-release-rollout-rollback.md#post-implementation-record)
and [learning exercise](../system-design-agent-mapping/11-release-reconciliation-rollback/README.md).
