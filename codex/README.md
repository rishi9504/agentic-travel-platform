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
| 005.2 | DONE - local release/rollout/rollback verified | [Environment release, rollout and rollback](005.2-environment-release-rollout-rollback.md) |
| 006 | DONE - bounded local runtime verified | [Super Agent runtime](006-super-agent-runtime.md) |
| 007 | PLANNED | First travel vertical and Maps MCP |

## Next task

Tasks 005, 005.1, 005.2 and 006 are complete within their documented offline/control-plane
and local simulated boundaries. Next is Task 007 for the travel
vertical and Maps integration; author its prompt and companion design before implementation.
Task 006 provides exact release-aware routing, canonical receipts, bounded fake adapters,
owner-only traces, clarification and interruption recovery. Read the
[implementation and validation record](../docs/design/006-super-agent-runtime.md#final-validation)
and [ADR 006](../docs/adrs/006-bounded-release-aware-runtime.md).
Real provider/MCP transport, remote IAM, writes, cloud deployment and online evaluation
remain absent. READY means authored instructions, not implementation of subsequent tasks.

## Important

`codex/003-super-agent-skeleton.md` is deprecated and retained only as historical context. Do not run it. The real Super Agent work belongs to Task 006 after manifest, registry, evaluation and promotion-policy foundations are stable.

## Learning is part of completion

Follow [the documentation contract](../docs/learning-documentation-contract.md) for every task. Update relevant system design chapters with why the mechanism was selected, benefits/trade-offs, actual source/test references and a failure drill. Review [project context](../docs/project-context.md) before changing the plan. Prompts and passing tests alone do not complete the project's learning requirement.
