# Codex Task Index

Run tasks in order. A later task must preserve all invariants and tests established by earlier tasks.

Beginning with Task 004, each executable prompt has a same-numbered companion in
[`docs/design/`](../docs/design/README.md). Read the design note before running the
prompt; after implementation, update it with the actual architecture, deviations,
trade-offs and known limitations.

| Task | Status | Purpose |
|---|---|---|
| 001 | DONE | Studio backend bootstrap, persistence, lifecycle and audit foundation |
| 002 | DONE | Persisted resource-scoped RBAC and promotion approval foundations |
| 003 | DONE | Typed Agent Manifest and environment-scoped Capability Registry |
| 003.5 | DONE | Studio Developer Console, Swagger Bearer auth ergonomics and local demo identities |
| 004 | DONE | Evaluation Platform with immutable evidence, deterministic workers and Studio UI |
| 004.1 | DONE | Evaluation correctness, durable credentials, large datasets and provider throttling |
| 004.2 | DONE | Distributed mechanisms implemented; remaining adversarial review findings closed by 004.3 |
| 004.3 | DONE | Physical-call admission, evaluator contracts, runnable scheduling, incremental completion and repair verified locally on SQLite and PostgreSQL |
| 005 | DONE — offline promotion policy and certification verified | [Promotion policies and hidden certification](005-promotion-policies-hidden-certification.md) |
| 005.1 | DONE - binding context and compatibility locally verified | [Environment bindings and platform compatibility](005.1-environment-bindings-platform-compatibility.md) |
| 005.2 | IN PROGRESS - release reconciliation foundation | [Environment release, rollout and rollback](005.2-environment-release-rollout-rollback.md) |
| 006 | PLANNED | Super Agent runtime |
| 007 | PLANNED | First travel vertical and Maps MCP |

## Next task

Task 005 and Task 005.1 are complete for offline certification and environment context.
Start [Task 005.2](005.2-environment-release-rollout-rollback.md) for environment release,
rollout and rollback; read its companion design and chapter 11 before implementation.
See the [005.1 validation record](../docs/design/005.1-environment-bindings-platform-compatibility.md#final-local-validation).
Real remote authorization/deployment and runtime traffic enforcement remain absent.
005.2 is an independently verified checkpoint before Task 006. READY means a prompt
is authored, not implemented. Do not skip the release checkpoint.

## Important

`codex/003-super-agent-skeleton.md` is deprecated and retained only as historical context. Do not run it. The real Super Agent work belongs to Task 006 after manifest, registry, evaluation and promotion-policy foundations are stable.

## Learning is part of completion

Follow [the documentation contract](../docs/learning-documentation-contract.md) for every task. Update relevant system design chapters with why the mechanism was selected, benefits/trade-offs, actual source/test references and a failure drill. Review [project context](../docs/project-context.md) before changing the plan. Prompts and passing tests alone do not complete the project's learning requirement.
