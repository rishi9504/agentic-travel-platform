# Immutable certification assertion with current validity

Date: 2026-09-27
Status: Recommended for 005 and 005.1; not yet implemented.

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

Details: [task design](../design/005.1-environment-bindings-platform-compatibility.md). After implementation, add the actual enforcing symbols and tests; do not change this record's status merely because a prompt was written.
