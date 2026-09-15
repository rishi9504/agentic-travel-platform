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
| 004 | **NEXT** | Evaluation Platform — prompt and companion design note ready for review |
| 005 | PLANNED | Promotion policies and hidden certification |
| 006 | PLANNED | Super Agent runtime |
| 007 | PLANNED | First travel vertical and Maps MCP |

## Next task

Review [`004-evaluation-platform.md`](004-evaluation-platform.md) together with its
[`companion design note`](../docs/design/004-evaluation-platform.md), then run Task
004. Task 003.5 established the React/TypeScript Studio shell and local
developer-auth workflow that Task 004 should extend.

## Important

`codex/003-super-agent-skeleton.md` is deprecated and retained only as historical context. Do not run it. The real Super Agent work belongs to Task 006 after manifest, registry, evaluation and promotion-policy foundations are stable.
