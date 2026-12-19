# Design Notes Index

For one continuous reading page with the full sources and an integrated explanation, use the [architecture and design handbook through 005.1](../handbook-through-005.1.md). It is a pinned checkpoint edition; this index tracks later work too.

Codex prompts specify **what must be implemented**. Companion design notes explain **why the architecture is shaped that way**, which alternatives were rejected, how failures are handled, and how the decision should evolve at scale.

Beginning with Task 004, every implementation prompt must have one same-numbered companion note:

```text
codex/NNN-task-name.md
docs/design/NNN-task-name.md
```

Both files must link to each other. Codex reads the design note before implementation and updates it afterward to record the actual implementation, deviations, trade-offs, operational behavior and known limitations. The prompt remains an executable contract; the design note remains the study/reference document.

Architecture notes in `docs/architecture/` describe cross-task system boundaries. Design notes here are task-specific and may link to those broader documents. Existing Tasks 001–003.5 predate this convention; their implemented architecture is documented in `docs/architecture/00` through `07`.

| Task | Prompt | Companion design note | Status |
|---|---|---|---|
| 004 | [`codex/004-evaluation-platform.md`](../../codex/004-evaluation-platform.md) | [`004-evaluation-platform.md`](004-evaluation-platform.md) | Implemented |
| 004.1 | [`codex/004.1-evaluation-correctness-and-scale-hardening.md`](../../codex/004.1-evaluation-correctness-and-scale-hardening.md) | [`004.1-evaluation-correctness-and-scale-hardening.md`](004.1-evaluation-correctness-and-scale-hardening.md) | Implemented; distributed gaps closed by 004.2 |
| 004.2 | [`codex/004.2-evaluation-distributed-correctness-closure.md`](../../codex/004.2-evaluation-distributed-correctness-closure.md) | [`004.2-evaluation-distributed-correctness-closure.md`](004.2-evaluation-distributed-correctness-closure.md) | Implemented; remaining review findings closed by 004.3 |
| 004.3 | [`codex/004.3-evaluation-closure-verification.md`](../../codex/004.3-evaluation-closure-verification.md) | [`004.3-evaluation-closure-verification.md`](004.3-evaluation-closure-verification.md) | Implemented and locally verified on SQLite/PostgreSQL; frontend and Compose checks passed |
| 005 | [Prompt](../../codex/005-promotion-policies-hidden-certification.md) | [Design](005-promotion-policy-hidden-certification.md) | Done; offline scope, actual results and limits in design record |
| 005.1 | [Prompt](../../codex/005.1-environment-bindings-platform-compatibility.md) | [Design](005.1-environment-bindings-platform-compatibility.md) | Done; binding control-plane and compatibility locally verified |
| 005.2 | [Prompt](../../codex/005.2-environment-release-rollout-rollback.md) | [Design](005.2-environment-release-rollout-rollback.md) | Done; local release, rollout and rollback verified |
| 006 | [Prompt](../../codex/006-super-agent-runtime.md) | [Design](006-super-agent-runtime.md) | Done; bounded release-aware runtime locally and CI verified |
| 006.1 | [Prompt](../../codex/006.1-runtime-workspace.md) | [Design](006.1-runtime-workspace.md) | DONE - local/CI and real-browser acceptance complete |
| 006.2 | [Prompt](../../codex/006.2-evaluation-workspace.md) | [Design](006.2-evaluation-workspace.md) | DONE - local/CI and real-browser acceptance complete |
| 006.3 | [Prompt](../../codex/006.3-governance-workspace.md) | [Design](006.3-governance-workspace.md) | Authored; after prerequisites — not implemented |
| 006.4 | [Prompt](../../codex/006.4-interface-parity-closure.md) | [Design](006.4-interface-parity-closure.md) | Authored; after prerequisites — not implemented |
| 006.5 | [Prompt](../../codex/006.5-portable-agent-transfer.md) | [Design](006.5-portable-agent-transfer.md) | Authored; after prerequisites — not implemented |

| 007.0 | [Prompt](../../codex/007.0-travel-foundation-live-provider.md) | [Design](007.0-travel-foundation-live-provider.md) | Authored; not implemented |
| 007.1 | [Prompt](../../codex/007.1-maps-route-discovery.md) | [Design](007.1-maps-route-discovery.md) | Authored; not implemented |
| 007.2 | [Prompt](../../codex/007.2-trip-state-detour-ranking.md) | [Design](007.2-trip-state-detour-ranking.md) | Authored; not implemented |
| 007.3 | [Prompt](../../codex/007.3-mobile-travel-companion.md) | [Design](007.3-mobile-travel-companion.md) | Authored; not implemented |
| 007.4 | [Prompt](../../codex/007.4-private-deployment-acceptance.md) | [Design](007.4-private-deployment-acceptance.md) | Authored; not implemented |

[December MVP execution and permission preflight](../../codex/007-december-travel-mvp.md)

[Single-page UI overhaul and gap review](006-ui-overhaul-plan.md) · [Endpoint coverage ledger](../frontend-api-coverage.md)

## Required sections for future design notes

- problem and constraints
- requirements and non-goals
- proposed domain/component model
- data ownership and invariants
- request/event/state flows
- security and authorization boundaries
- concurrency, idempotency and failure semantics
- observability and operations
- options considered and rejected
- scale/evolution path
- impact on future tasks
- interview takeaways
- post-implementation deviations and known limitations

The note should contain explicit design rationale, not private hidden chain-of-thought or a generated list of changed files.

## Required learning updates

Every implementation must also satisfy the [learning documentation contract](../learning-documentation-contract.md), update the relevant [system design chapter](../system-design-agent-mapping/README.md), and maintain [decision records](../adrs/README.md). Pair design rationale with actual symbols, exact tests and a worked failure scenario before marking a task complete.
