# Immutable certification assertion with current validity

Date: 2026-09-27
Status: Implemented OFFLINE_V1 in 005; separate binding-context assertions implemented in 005.1.

## Context
Permanent CERTIFIED status cannot express which dependencies were tested, expiry or changed permissions.

## Decision
Bind assertion to exact target/policy/evidence and scoped context. Preserve issuance and append revocation/invalidation; validate current eligibility before reuse.

## Alternatives
Live recomputation alone loses yesterday's explanation. A permanent boolean accepts stale assumptions. Mutating an issued certificate obscures history.

## Consequences
Stable historical account plus revocation; extra context versions and validity checks.

## Verification and limits
A repaired aggregate or expanded tool permission changes eligibility even when the agent version ID is unchanged.

`_fresh_assessment`, `certificate_status` and `observe_assessment` in
`promotion_domain.py` bind and recheck the assertion. `PolicyEvaluationEvent` records
supersession/invalidation; `CertificationEvent` records issuance/revocation and
observed invalidation. Original gate results remain immutable. Read observations
are serialized and idempotent; timestamps describe detection rather than the
underlying repair instant. Expiry is checked synchronously without requiring a job.

Failure exercise: repair a certified run, inspect certificate status twice, then
restore the previous permission. **Expected:** the historical PASS remains, one
invalidation observation exists, and the invalidated certificate does not resurrect.
See `test_invalidation_history_is_append_only_and_idempotent` and
`test_observed_certificate_invalidation_cannot_resurrect_after_authority_restored`.
This trades status-read writes and a global governance mutex for durable explanation;
measure lock waits before introducing finer-grained locking or a separate observer.

Observed closure: 169 PostgreSQL tests, 149 SQLite passed / 20 skipped, 15 frontend
tests passed. No certificate renewal, deployment or traffic enforcement is claimed.
Source/test links and recovery:
[implementation record](../design/005-promotion-policy-hidden-certification.md#post-implementation-record),
[worked lesson](../system-design-agent-mapping/09-policy-certification-decisions/README.md).


## Binding context extension in 005.1

`binding_domain.issue_assertion` consumes the original certificate and exact completed
context evidence, creating a separate `CertificationContextAssertion`. It never adds context
to old NULL-context runs. `assertion_valid` rechecks evidence, current selected revision,
attestation and issuer authority/independence, and expiry. BOUND_V1 final approval requires
this claim for STAGING/PRODUCTION. Revocation persists; computed context INVALIDATED status
has no permanent observation, so it differs from the original certificate's durable
invalidation history. See [ADR 005](005-immutable-environment-context.md) for the rationale,
race tests and external enforcement boundary.
