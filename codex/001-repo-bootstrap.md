# Codex Prompt 001 — Repository Bootstrap

You are implementing a production-oriented learning project named `agentic-travel-platform`.

Read all files under `docs/architecture/` before changing code.

## Goal
Turn the repository into a locally runnable Studio backend while preserving the architecture decisions.

## Tasks
1. Keep Python 3.12+.
2. Build a FastAPI `studio_api`.
3. Add PostgreSQL persistence with SQLAlchemy 2.x and Alembic.
4. Implement persistence for Agent, AgentVersion, PromotionRequest, PromotionDecision and AuditEvent.
5. Keep AgentVersion lifecycle state and PromotionRequest workflow state separate.
6. Once a version is submitted for promotion, behavior-defining fields are immutable.
7. Add REST endpoints for agent/version CRUD, promotion requests, approval/rejection and promotion history.
8. Prevent illegal environment transitions.
9. Add unit and integration tests.
10. Add Docker Compose for PostgreSQL and Studio API.
11. Update README with exact local run commands.

## Non-goals
Do not build AWS infrastructure, HITL, the hidden evaluation engine, frontend UI, or Maps integration yet.

## Quality bar
Put promotion rules in domain services rather than route handlers. Every sensitive transition must create an audit event.
