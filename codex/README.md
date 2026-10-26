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
| 006.1 | DONE | [Runtime workspace and shared UI foundation](006.1-runtime-workspace.md) |
| 006.2 | DONE | [Evaluation authoring and evidence workspace](006.2-evaluation-workspace.md) |
| 006.3 | AUTHORED — after prerequisites | [Guided promotion, bindings and release workspaces](006.3-governance-workspace.md) |
| 006.4 | AUTHORED — after prerequisites | [Authoring, operations and complete interface parity](006.4-interface-parity-closure.md) |
| 006.5 | AUTHORED — after prerequisites | [Portable agent export, validated preview and confirmed import](006.5-portable-agent-transfer.md) |
| 007 | PLANNED — after UI/transfer closure | First travel vertical and Maps MCP |

## Next task

006.1 and 006.2 are complete. Continue with [006.3 - Governance workspace](006.3-governance-workspace.md), then 006.4 and 006.5.
in order. See the [source-backed gap review and single-page overhaul plan](../docs/design/006-ui-overhaul-plan.md)
and [API coverage ledger](../docs/frontend-api-coverage.md).
Tasks 001–006 remain DONE within their documented local/offline/simulated boundaries.
READY/AUTHORED describe instructions, not delivered application behavior.
006.5 adds new portable-identity and prepare–confirm transfer backend contracts; it is
not a UI for existing import APIs. The 2026-10-25 plan supersedes the earlier suggestion
to proceed directly to travel 007 and the conversational live-integration numbering.
Real providers, remote authorization, cloud deployment and online evaluation remain deferred.

## Important

`codex/003-super-agent-skeleton.md` is deprecated and retained only as historical context. Do not run it. The real Super Agent work belongs to Task 006 after manifest, registry, evaluation and promotion-policy foundations are stable.

## Learning is part of completion

Follow [the documentation contract](../docs/learning-documentation-contract.md) for every task. Update relevant system design chapters with why the mechanism was selected, benefits/trade-offs, actual source/test references and a failure drill. Review [project context](../docs/project-context.md) before changing the plan. Prompts and passing tests alone do not complete the project's learning requirement.
