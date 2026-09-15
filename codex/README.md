# Codex Task Index

Run tasks in order. A later task must preserve all invariants and tests established by earlier tasks.

| Task | Status | Purpose |
|---|---|---|
| 001 | DONE | Studio backend bootstrap, persistence, lifecycle and audit foundation |
| 002 | DONE | Persisted resource-scoped RBAC and promotion approval foundations |
| 003 | DONE | Typed Agent Manifest and environment-scoped Capability Registry |
| 003.5 | DONE | Studio Developer Console, Swagger Bearer auth ergonomics and local demo identities |
| 004 | **NEXT** | Evaluation Platform |
| 005 | PLANNED | Promotion policies and hidden certification |
| 006 | PLANNED | Super Agent runtime |
| 007 | PLANNED | First travel vertical and Maps MCP |

## Next task

Review and run the Task 004 Evaluation Platform prompt next. Task 003.5 established
the React/TypeScript Studio shell and local developer-auth workflow that Task 004
should extend.

## Important

`codex/003-super-agent-skeleton.md` is deprecated and retained only as historical context. Do not run it. The real Super Agent work belongs to Task 006 after manifest, registry, evaluation and promotion-policy foundations are stable.
