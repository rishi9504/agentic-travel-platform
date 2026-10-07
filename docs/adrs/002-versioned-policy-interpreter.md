# Versioned typed rules instead of scattered lifecycle checks

Date: 2026-09-27
Status: Recommended for 005; not yet implemented.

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

Details: [task design](../design/005-promotion-policy-hidden-certification.md). After implementation, add the actual enforcing symbols and tests; do not change this record's status merely because a prompt was written.
