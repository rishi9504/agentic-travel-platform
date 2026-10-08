# Evidence production and policy authority

Date: 2026-09-27
Status: Implemented through Task 005 for offline evidence and independently approved certification.

## Context
Evaluators report observations but cannot grant deployment authority. A passed run has meaning only relative to a risk/environment policy.

## Decision
Keep immutable evaluation provenance and use a deterministic versioned policy assessment followed by independently authorized approval.

## Alternatives
Automatic promotion from evaluator callback couples provider availability and model judgment to authorization. Route-local threshold checks duplicate rules.

## Consequences
Clear authority and reproducible decisions; more records and explicit handling of missing/stale evidence.

## Verification and limits
An evaluator failure remains missing evidence. Test the old approval endpoint as well as new policy APIs.

`domain.decide` calls `promotion_domain.authorize_approval`; the worker only
produces/reconciles evidence. `test_readiness_uses_final_authority_without_issuing_certificate`
proves that a readiness preview cannot issue a certificate. The original decision
endpoint remains protected, including independent owner/requester checks.

Failure exercise: run an evaluator successfully while leaving required evidence
incomplete. Can its callback certify? **No:** `promotion_policy.evaluate` returns
INCOMPLETE and only independently authorized final approval may issue a certificate.
An external policy service would become useful if independently administered rule
domains require distribution; it adds a deployment dependency unnecessary for v1.

Observed closure: 169 PostgreSQL tests, 149 SQLite passed / 20 skipped, 15 frontend
tests passed. Source/tests, commands and offline limits are linked in the
[implementation record](../design/005-promotion-policy-hidden-certification.md#post-implementation-record)
and [worked lesson](../system-design-agent-mapping/09-policy-certification-decisions/README.md).
