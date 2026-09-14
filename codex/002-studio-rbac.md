# Codex Prompt 002 — Studio RBAC and Approval Foundations

You are extending the existing Studio backend. Read these first:

- `docs/architecture/01-studio.md`
- `docs/architecture/04-promotion-environments.md`
- `docs/architecture/05-rbac.md`
- the current SQLAlchemy models, domain services, migrations and tests

Do not weaken the invariants established by Task 001.

## Goal

Replace the bootstrap `owner/admin/viewer` authorization model with resource-scoped Role-Based Access Control (RBAC), while laying the persistence foundation for multi-stage promotion approvals.

Authentication remains a local adapter for now. Authorization must not be coupled to a future identity provider.

## Roles

Support these platform roles:

- `SUPER_ADMIN`
- `AGENT_OWNER`
- `BUILDER`
- `EVALUATOR`
- `AUTHENTICATED_USER`
- `AUDITOR`

A user may have different roles for different resources. Do not assume one global role string is sufficient.

## Resource scope

Design role assignments so they can be scoped at least to:

- platform
- agent

Keep the schema extensible for future team/project scopes without implementing a complete organization model now.

Examples:

- Alice can be `AGENT_OWNER` of Agent A and only `BUILDER` on Agent B.
- Bob can be an `EVALUATOR` without being allowed to modify Agent A's configuration.
- A `SUPER_ADMIN` has platform-wide authority.
- An `AUDITOR` is read-only.

## Required permissions

### SUPER_ADMIN

Can:
- manage platform authorization
- access all agents and versions
- run/inspect hidden-certification hooks
- approve/reject promotion requests
- perform audited policy overrides
- invoke future rollback hooks

### AGENT_OWNER

For owned/assigned agents can:
- update agent metadata
- create/edit mutable versions
- run visible evaluation hooks
- request promotion
- assign builders if authorized by policy

Cannot:
- approve their own production promotion
- mark hidden certification as passed
- bypass promotion policy

### BUILDER

For assigned agents can:
- create/edit mutable draft versions
- configure tools/data bindings when later supported
- read visible evaluation results

Cannot:
- approve promotion
- access hidden evaluation details
- mutate production state

### EVALUATOR

Can:
- invoke/review certification evaluation hooks
- inspect evaluation evidence needed for review

Cannot by default:
- edit agent behavior/configuration
- approve production solely because they ran an evaluation

### AUTHENTICATED_USER

Can:
- consume production/runtime capabilities only

Studio authoring APIs should not become available merely because a user is authenticated.

### AUDITOR

Can:
- read agent/version metadata
- read promotion history
- read audit events

Cannot mutate resources.

## Promotion approval foundation

The Task 001 model currently allows only one `PromotionDecision` per `PromotionRequest`.
Change this so a promotion request can accumulate multiple approval/review records.

Do not build the full policy engine yet, but design records so future stages can exist, for example:

- evaluation approval
- security approval
- platform/release approval
- compliance approval

Each approval/review record should include at least:

- promotion request ID
- stage/type
- reviewer identity
- outcome
- reason/comment
- timestamp

The promotion request retains its own final workflow status (`PENDING`, `APPROVED`, `REJECTED`, etc.).

Keep these concepts separate:

1. review/approval records
2. final promotion decision/status
3. AgentVersion lifecycle state

Production approval must still enforce separation of duties. The owner/requester must not be able to become the sole independent production approver.

## Authorization architecture

Implement authorization through an explicit policy/authorization service.

Do not scatter checks like `if role == ...` throughout FastAPI route handlers.

Routes may request a permission, but policy evaluation should live in one authorization layer.

Suggested permission vocabulary (adapt as needed):

- `agent.read`
- `agent.update`
- `version.create`
- `version.update`
- `promotion.request`
- `promotion.review`
- `promotion.approve`
- `evaluation.visible.run`
- `evaluation.hidden.run`
- `audit.read`
- `rbac.manage`

## Persistence

Add migrations for role assignments and the approval-model changes.

Constraints should prevent obvious invalid/duplicate role assignments.

Do not store permissions directly inside bearer tokens. The local bearer token adapter should resolve an authenticated identity; authorization must come from persisted assignments/policies.

For development/bootstrap only, provide a safe seed mechanism or documented startup path for creating the first `SUPER_ADMIN` without creating a permanent authorization bypass.

## Audit requirements

Audit at minimum:

- role granted
- role revoked
- promotion requested
- promotion review/approval recorded
- promotion rejected/approved
- policy override

Include actor, resource and relevant scope in audit metadata.

## API requirements

Add minimal APIs needed to:

- list role assignments for an agent
- grant an agent-scoped role
- revoke an agent-scoped role
- view the current user's effective roles/permissions for an agent

RBAC-management APIs require appropriate authorization.

Preserve existing agent/version/promotion APIs, changing authorization behavior as necessary.

## Tests

Add positive and negative tests for:

- same user has different roles on two agents
- builder can edit assigned draft but not unassigned agent
- evaluator cannot mutate behavior
- auditor cannot mutate anything
- authenticated user cannot access Studio authoring APIs
- owner can request promotion
- owner/requester cannot self-approve production
- independent authorized approver can approve production
- Super Admin can access all resources
- grant/revoke changes effective permissions
- role changes are audited
- multiple promotion review records can exist on one request
- final promotion status is not confused with individual review records
- existing immutability and concurrency tests remain green

## CI requirement

Before completing the task:

1. run the complete test suite
2. run the PostgreSQL-backed test suite
3. run `alembic check`
4. ensure `.github/workflows/ci.yml` remains green-compatible

Do not disable tests or weaken assertions to make CI pass.

## Non-goals

Do not implement yet:

- enterprise SSO/OIDC provider integration
- team/project organization hierarchy
- full hidden-evaluation engine
- full promotion policy engine
- Agent Manifest / Capability Registry
- Super Agent runtime
- frontend UI

## Completion note

Update `docs/architecture/05-rbac.md` and README examples if the implemented API differs from the bootstrap API.
Document any architectural decision that materially changes this prompt.
