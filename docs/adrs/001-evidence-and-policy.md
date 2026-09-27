# Evidence production and policy authority

Date: 2026-09-27
Status: Implemented evidence boundary; policy extension ready for Task 005.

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

Details: [task design](../design/005-promotion-policy-hidden-certification.md). After implementation, add the actual enforcing symbols and tests; do not change this record's status merely because a prompt was written.
