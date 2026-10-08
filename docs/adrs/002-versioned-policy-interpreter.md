# Versioned typed rules instead of scattered lifecycle checks

Date: 2026-09-27
Status: Implemented in Task 005 for offline lifecycle approval; release/rollback consumers remain deferred.

## Context
Approve, certify, publish and rollback must agree about evidence and exceptions.

## Decision
Use a restricted typed policy schema, exact immutable versions, explicit activation and PASS/FAIL/INCOMPLETE outcomes. Reject unknown inputs/operators.

## Alternatives
Arbitrary code is flexible but difficult to govern. An external policy engine adds deployment/administration cost before we need distributed policy ownership.

## Consequences
Deterministic explainable assessment and auditable evolution; policy schema migrations and activation semantics require care.

## Verification and limits
Preserve historical decisions when rules change. Recheck active policy and evidence at mutation time.

`PolicyDocument`/`evaluate` in `promotion_policy.py` restrict rules to exact
identities, Decimal thresholds, supported units/aggregations and full coverage.
`publish_policy`, `activate_policy` and `bind_request` pin immutable policy versions.
`test_policy_activation_pins_requests_and_rejects_unknown_metrics` and
`test_unknown_currency_and_safety_override_fail_closed` exercise those boundaries.

Failure exercise: publish a stricter policy after an existing request was assessed.
Does that silently change the old decision? **No:** activation normally applies to
new requests; explicit revocation/invalidation blocks old assertions. This avoids
rewriting history, at the cost of managing explicit activation/revocation operations.
V1 deliberately narrows the proposal to exact risk selectors, full coverage and USD
cost gates. Introduce broader rule operators only when an approved real policy needs
them and their provenance/compatibility semantics can be tested.

Observed closure: 169 PostgreSQL tests, 149 SQLite passed / 20 skipped, 15 frontend
tests passed. Details and source links:
[implementation record](../design/005-promotion-policy-hidden-certification.md#post-implementation-record),
[worked lesson](../system-design-agent-mapping/09-policy-certification-decisions/README.md).
