# Architecture Decision Records

For one continuous reading page with the full sources and an integrated explanation, use the [architecture and design handbook through 005.1](../handbook-through-005.1.md). It is a pinned checkpoint edition; this index tracks later work too.

These records capture choices and consequences, with explicit implementation scope.
Task 005 offline authority and 005.1 binding context are implemented; local release reconciliation and rollout are implemented in 005.2; real deployment remains deferred.
Supersede a record explicitly when its choice changes.

- [Evidence production and policy authority](001-evidence-and-policy.md) — Implemented offline authority in 005.
- [Versioned typed rules instead of scattered lifecycle checks](002-versioned-policy-interpreter.md) — Implemented in 005; local release/rollback consumers implemented in 005.2.
- [Immutable certification assertion with current validity](003-certification-snapshot-validity.md) — Implemented OFFLINE_V1 with separate binding context assertions in 005.1.
- [Separate lifecycle approval, environment release and exposure](004-release-and-traffic.md) — Implemented local reconciliation and rollout in 005.2; cloud deferred.

- [Immutable environment context and explicit platform selection](005-immutable-environment-context.md) - Implemented control-plane in 005.1; remote enforcement deferred.

- [Bounded orchestration over current release authority](006-bounded-release-aware-runtime.md) — Implemented local bounded runtime in 006; local/CI verification complete.

- [006.1: Server-owned workspace observation](0061-server-owned-workspace-observation.md) - bounded projections, identity isolation and exact-intent recovery.
