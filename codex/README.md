# Codex Task Index

Run tasks in order. A later task must preserve all invariants and tests established by earlier tasks.

| Task | Status | Purpose |
|---|---|---|
| 001 | DONE | Studio backend bootstrap, persistence, lifecycle and audit foundation |
| 002 | DONE | Persisted resource-scoped RBAC and promotion approval foundations |
| 003 | DONE | Typed Agent Manifest and environment-scoped Capability Registry |
| 003.5 | **NEXT** | Studio Developer Console, Swagger Bearer auth ergonomics and local demo identities |
| 004 | PLANNED | Evaluation Platform |
| 005 | PLANNED | Promotion policies and hidden certification |
| 006 | PLANNED | Super Agent runtime |
| 007 | PLANNED | First travel vertical and Maps MCP |

## Next task

Run:

`codex/003.5-studio-ui-dev-auth.md`

Task 003.5 intentionally comes before the Evaluation Platform. Its purpose is to make the control plane built in Tasks 001–003 directly usable and testable by a developer through a thin React/TypeScript Studio UI.

It must not implement evaluation logic early.

## Important

`codex/003-super-agent-skeleton.md` is deprecated and retained only as historical context. Do not run it. The real Super Agent work belongs to Task 006 after manifest, registry, evaluation and promotion-policy foundations are stable.
