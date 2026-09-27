# Separate lifecycle approval, environment release and exposure

Date: 2026-09-27
Status: Recommended for 005.2; not yet implemented.

## Context
One version state cannot describe different deployed versions per environment or a production candidate at zero traffic.

## Decision
Preserve lifecycle approvals; introduce exact environment release intents, observed readiness and separate traffic revisions. Keep one primary ACTIVE registry descriptor.

## Alternatives
Deploying inside the approval request is fragile across timeouts. Treating a feature flag as an environment boundary does not isolate credentials or side effects.

## Consequences
Recoverable rollout and explicit rollback; desired/observed disagreement, callback fencing and registry migration add complexity.

## Verification and limits
Rollback creates new activation history for a still-eligible old release. Cloud controller trust/signing stays deferred.

Details: [task design](../design/005.2-environment-release-rollout-rollback.md). After implementation, add the actual enforcing symbols and tests; do not change this record's status merely because a prompt was written.
