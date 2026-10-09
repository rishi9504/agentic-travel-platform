# Architecture Decision Records

These records capture choices and consequences, with explicit implementation scope.
Task 005 offline authority and 005.1 binding context are implemented; release execution remains deferred.
Supersede a record explicitly when its choice changes.

- [Evidence production and policy authority](001-evidence-and-policy.md) — Implemented offline authority in 005.
- [Versioned typed rules instead of scattered lifecycle checks](002-versioned-policy-interpreter.md) — Implemented in 005; release/rollback consumers deferred.
- [Immutable certification assertion with current validity](003-certification-snapshot-validity.md) — Implemented OFFLINE_V1 with separate binding context assertions in 005.1.
- [Separate lifecycle approval, environment release and exposure](004-release-and-traffic.md) — Recommended for 005.2; not yet implemented.

- [Immutable environment context and explicit platform selection](005-immutable-environment-context.md) ? Implemented control-plane in 005.1; remote enforcement deferred.
