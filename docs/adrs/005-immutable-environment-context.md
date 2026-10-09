# Immutable environment context with explicit platform selection

Date: 2026-10-09
Status: Implemented control-plane in 005.1; external enforcement deferred.

## Problem and decision

An unchanged agent can create a sandbox ticket or a production ticket depending on its
identity, endpoint and operations. Certification therefore needs more than an agent hash.
Use immutable environment binding/set versions and independently registered Studio/runtime
artifact digests. `select_environment` appends a revision and atomically compares the expected
generation under governance. Supported schema/contract ranges and capabilities establish
compatibility; a tag or main commit never changes the selection automatically.

`submit_run` pins a safe snapshot. `issue_assertion` consumes a current certificate and
exact newly completed context evidence. BOUND_V1 approval rechecks the selected revision,
attestation/issuer authority, evidence and expiry with sorted run locks. The existing agent
is the isolation boundary until a tenant/project model exists. Privileged reference details
remain separate from logical views. Writes require bounded policies and recorded downstream
idempotency assurance; only a fake adapter currently simulates their limits.

## Alternatives and consequences

Mutable records lose the tested scope; latest lookup makes queued runs nondeterministic;
hard-coded endpoints couple the artifact to deployment identity. Immutable indirection adds
configuration storage, expiry failures and governance-lock contention but preserves a
reviewable historical account. Global serialization is a deliberate initial correctness
choice. Shard when measured p95 lock wait exceeds the decision-latency budget, preserving a
total lock order and repeating the races. Independent selections can intentionally be
incompatible; validation prevents them from becoming eligible evidence.

## Failure drill and verification

Assess generation 1, select create+update at generation 2, then approve. Expected:
ASSESSMENT_STALE, historical PASS retained and lifecycle unchanged. Exercise: revoke
DATA_AUTHORIZATION on a shared read-only production index. Expected: assurance blocker;
search-only authority alone does not establish document access.

Actual symbols: `binding_domain.resolve`, `select_environment`, `issue_assertion`,
`assertion_valid`; `evaluation_domain.submit_run`; `promotion_domain.authorize_approval`.
Tests: `test_concurrent_environment_selection_has_one_winner`,
`test_concurrent_context_change_blocks_waiting_approval`,
`test_evaluation_pins_context_and_fake_enforces_operations`,
`test_upgrade_preserves_populated_offline_evidence_and_certificate` in
[the binding suite](../../services/studio_api/tests/test_bindings.py).
Results and boundaries: [implementation record](../design/005.1-environment-bindings-platform-compatibility.md#final-local-validation).

OFFLINE_V1 history is preserved with absent context, never upgraded into a binding claim.
A context assertion is separate from its original certificate. Revocation persists, while
INVALIDATED context status is recomputed and has no durable observation record.
Network/IAM provisioning, secret resolution, real MCP access, remote idempotency and runtime
traffic enforcement are deferred; fixture attestations are simulated evidence. 005.2 must
consume this validity contract before authorizing releases.
