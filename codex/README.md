# Codex Task Index

Run tasks in the active sequence below. A later task must preserve all invariants and tests established by earlier tasks.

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
| 006.3 | AUTHORED — deferred until travel checkpoint | [Guided promotion, bindings and release workspaces](006.3-governance-workspace.md) |
| 006.4 | AUTHORED — deferred until travel checkpoint | [Authoring, operations and complete interface parity](006.4-interface-parity-closure.md) |
| 006.5 | AUTHORED — deferred until travel checkpoint | [Portable agent export, validated preview and confirmed import](006.5-portable-agent-transfer.md) |
| 007 | AUTHORED — December private MVP fast path | [Master execution and permission preflight](007-december-travel-mvp.md) |
| 007.0 | AUTHORED — not implemented | [Foundation hardening and live provider boundary](007.0-travel-foundation-live-provider.md) |
| 007.1 | AUTHORED — not implemented | [Real routes, Maps MCP and places discovery](007.1-maps-route-discovery.md) |
| 007.2 | AUTHORED — not implemented | [Durable trip state and route-aware recommendations](007.2-trip-state-detour-ranking.md) |
| 007.3 | AUTHORED — not implemented | [Mobile travel experience and Super Agent integration](007.3-mobile-travel-companion.md) |
| 007.4 | AUTHORED — not implemented | [Private deployment readiness and field acceptance](007.4-private-deployment-acceptance.md) |

## Active next task — December 2026

006.1 and 006.2 are complete. The owner has prioritized the private travel product before remaining Studio UI/transfer tasks. Start with the [007 master execution prompt](007-december-travel-mvp.md), including consolidated permissions preflight, then 007.0 → 007.1 → 007.2 → 007.3 → 007.4. Implement on reviewable stacked branches; continue locally when only live credentials or explicit deployment approval are unavailable. No automatic merge or live deployment. The final aggregate PR targets main for owner review.

006.3, 006.4 and 006.5 remain authored and deferred, not removed or completed; resume in order after MVP. The previous [UI plan](../docs/design/006-ui-overhaul-plan.md) and [API coverage ledger](../docs/frontend-api-coverage.md) remain requirements for that later track. 006.5 still adds backend portable-identity and prepare–confirm import contracts, not just UI. Tasks 001–006 remain DONE within their documented local/offline/simulated boundaries. Real provider and private deployment implementation is now targeted in 007; remote/cloud guarantees, online evaluation and broader hardening are not established. READY/AUTHORED mean instructions, not implemented features.

## Important

`codex/003-super-agent-skeleton.md` is deprecated and retained only as historical context. Do not run it. The real Super Agent work belongs to Task 006 after manifest, registry, evaluation and promotion-policy foundations are stable.

## Learning is part of completion

Follow [the documentation contract](../docs/learning-documentation-contract.md) for every task. Update relevant system design chapters with why the mechanism was selected, benefits/trade-offs, actual source/test references and a failure drill. Review [project context](../docs/project-context.md) before changing the plan. Prompts and passing tests alone do not complete the project's learning requirement.
