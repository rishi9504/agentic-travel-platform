# RBAC

RBAC means Role-Based Access Control.

## Design principle

Authentication answers **who is the caller?** Authorization answers **what may this caller do to this resource?**

Studio authorization must not be coupled to one identity provider. The local bearer-token adapter is only a bootstrap authentication mechanism; effective permissions come from persisted assignments and policy.

## Roles

| Role | Key permissions |
|---|---|
| Super Admin | platform policy, hidden evaluations, approve/reject promotion, rollback, audited override |
| Agent Owner | manage assigned agent, create versions, visible evaluations, request promotion |
| Builder / Editor | develop agents, tools and data bindings in assigned non-production scopes |
| Evaluator / Reviewer | certification/evaluation permissions without behavior-authoring rights by default |
| Authenticated User | consume production/runtime capabilities only |
| Viewer / Auditor | read-only configuration, evaluation, promotion and audit history |

## Scope

Roles are not only global labels.

A user may be:

```text
Agent A -> AGENT_OWNER
Agent B -> BUILDER
Platform -> no administrative role
```

Initial scope levels are:

- platform
- agent

The model should remain extensible to team/project scope later.

## Separation of duties

An Agent Owner may request promotion but must not be the sole independent approver of their own production release.

Builders must not gain hidden-evaluation or production-deployment authority merely because they can edit an agent.

Authenticated users must not gain Studio authoring permissions merely because they can consume production agents.

## Promotion reviews versus final state

A promotion request may eventually require multiple review stages:

```text
Evaluation Review  -> APPROVED
Security Review    -> APPROVED
Platform Review    -> APPROVED
Compliance Review  -> PENDING

Promotion Request  -> still PENDING
```

Therefore keep three concepts separate:

1. individual review/approval records
2. the PromotionRequest final workflow status
3. the AgentVersion lifecycle state

A rejection remains part of immutable promotion history; it is never erased by resetting the version to a generic draft state.

## Permission model

Prefer explicit permissions evaluated by a centralized authorization service, for example:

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

FastAPI handlers should request permissions rather than embedding role-condition logic throughout the routes.

## Audit

Sensitive authorization and release actions are append-only audit events, including:

- role granted
- role revoked
- promotion requested
- review/approval recorded
- promotion approved/rejected
- policy override
- rollback

Every event records the actor, resource, scope and relevant metadata.

## Task 002 implementation

`authorization.py` is the identity-provider-neutral policy service. The immutable
`Principal` contains only a subject name. Each permission check reads persisted
`RoleAssignment` rows; tokens never contain authority, and revocation takes effect
on subsequent requests without issuing new tokens. Routes request permissions;
domain mutations also enforce them so non-HTTP callers cannot skip authorization.

Assignments have subject, role, scope type, scope ID, optional agent foreign key,
and creation timestamp. Platform scope uses the non-null ID `*`; agent scope must
match an existing agent ID. Check constraints reject unknown roles, blank subjects,
inconsistent scopes and agent-scoped Super Admin grants. A composite unique
constraint rejects duplicate grants. New scope types require an explicit migration
and policy implementation; unknown future scopes never grant access accidentally.

Platform assignments normally apply across agents. One deliberate exception is
platform `AGENT_OWNER`: it grants permission to create agents, not ownership of
every existing agent. Creating an agent grants its creator an audited agent-scoped
`AGENT_OWNER` assignment. Agent-scoped owners cannot create unrelated agents.
The legacy `Agent.owner` field is retained as creator provenance and for separation
of duties, but is no longer an authorization bypass after a role is revoked.

### Effective authority

| Role | Implemented authority |
|---|---|
| SUPER_ADMIN | All permissions, platform role management, final decisions, all review stages, explicit overrides; never bypasses frozen versions or production independence |
| AGENT_OWNER | Assigned metadata and mutable versions, visible evaluation hooks, promotion requests/cancellation, scoped history/audit, builder delegation |
| BUILDER | Assigned mutable draft versions and visible metadata/results; no promotion, hidden evaluation, metadata edits or role management |
| EVALUATOR | Assigned evaluation-stage reviews and certification hooks; no configuration changes or final approval |
| AUTHENTICATED_USER | Reserved `runtime.consume` permission only; Studio reads and writes are denied |
| AUDITOR | Read metadata, promotion history, role assignments and audit events in scope; no mutations |

Owners may grant/revoke only agent-scoped `BUILDER` assignments. Super Admins
manage all other assignments. Granting another owner does not change creator
provenance. Owners are snapshotted on submission; final production approval excludes
the requester, creator, snapshotted owners and current owners, even if the caller is
now a Super Admin. Neither role revocation nor policy overrides bypass this rule.

List endpoints filter scope before pagination. Audit events have explicit scope
columns as well as scope metadata, so an agent-scoped reader cannot inspect another
agent's events or platform authorization events. Assignment listing and effective
permissions are also authorized. Hidden hook responses contain no evaluation
evidence and never mark certification as passed.

### Approval persistence decision

`PromotionReview` is a new append-only, many-to-one table containing request ID,
stage, reviewer identity, outcome, reason and timestamp. Stages are EVALUATION,
SECURITY, PLATFORM and COMPLIANCE; outcomes are APPROVED, REJECTED and ABSTAINED.
Evaluators may record EVALUATION reviews; other stages require Super Admin authority.
Review records can accumulate while a request is PENDING. They do not advance
the lifecycle or finalize the request. Resolved requests cannot gain more reviews.

The existing unique `PromotionDecision` remains the final decision record. Keeping
it separate instead of overloading it with stage reviews preserves the bootstrap
history response's `decision` field and the one-terminal-decision invariant.
History now also includes a `reviews` array. All old decisions remain untouched.

Any REJECTED stage review blocks approval. Task 005 governed transitions require
a new request after rejection; the legacy `override_reason` is retained only for
bootstrap/administrative review handling and cannot waive governed policy gates.
An authorized explicit APPROVED review remains mandatory for DEV bootstrap.
Configured stages require distinct, currently authorized independent reviewers.
CERTIFIED, STAGING and PRODUCTION final approvers cannot be the requester, any
request-time owner or a current owner, even if they also hold SUPER_ADMIN.

Version/request row locks serialize submissions, reviews and final decisions.
Reviews, final decisions, role mutations and their audit events commit atomically.

### APIs

| Endpoint | Purpose |
|---|---|
| GET/POST `/agents/{id}/roles` | List/grant agent assignments |
| DELETE `/agents/{id}/roles/{assignment_id}` | Revoke an assignment in exactly that scope |
| GET `/agents/{id}/permissions/me` | Current identity's effective roles and permissions |
| GET/POST `/role-assignments` | Super Admin platform assignments |
| DELETE `/role-assignments/{id}` | Revoke a platform assignment |
| GET/POST `/promotions/{id}/reviews` | Read/append stage reviews |
| POST `/promotions/{id}/decision` | Existing final decision API; optional `override_reason` |
| POST `/versions/{id}/evaluations/{kind}` | Permission-checked visible/certification/hidden hooks returning NOT_IMPLEMENTED |

Rollback permission is reserved for a future implementation. Legacy evaluation
hooks still return NOT_IMPLEMENTED. Task 005 uses the asynchronous evaluation
runner and deterministic evidence assessment; no request can supply a passing score.

### Task 005 permissions and hidden boundaries

SUPER_ADMIN manages policy/risk, exceptions and certificate revocation. EVALUATOR
may assess policy and submit hidden runs, but cannot issue the final approval.
`promotion.policy.read`, `promotion.assess`, `promotion.policy.manage`,
`promotion.exception.manage`, `certification.read` and `certification.revoke`
are centralized in `authorization.py`. Existing resource scopes still apply.

Soft exceptions bind an assessment, exact gates, fingerprint and expiry. Production
requires a second currently authorized identity independent of the issuer,
requester and owners. Missing evidence, stale provenance, authorization and safety
failures cannot be waived. Exception grants are rechecked at final approval.

Hidden submissions are limited across all identities and versions of an agent:
three accepted launches per rolling day by default. Privileged configuration is
audited; a replayed idempotency key consumes no new attempt. New policy/assessment/
certificate summaries omit scores, thresholds, counts and evidence identities;
detail and exception expansions require explicit privileged authority. New audit
payloads contain scope/classification only. Studio also discards query caches and
detail state when changing identities.

### First administrator and upgrades

Run migrations, then explicitly run `python -m services.studio_api.seed --subject
reviewer` once using database-administrator access. This records the first grant
and writes a singleton bootstrap marker in one transaction. Concurrent or repeated
attempts fail, including after that grant is revoked. Startup and authentication
never seed authority. Subsequent administration goes through authorized APIs.
Keep an active administrator; losing all admin grants requires deliberate database
operator recovery, not re-running the seed command.

The migration creates scoped owner assignments for existing agents and audits
those grants. Historical event scope is backfilled where the resource still exists;
unresolvable deleted-resource events remain platform-scoped. Token role strings
are not imported and now fail configuration validation. Update local token maps
to names only before restarting. The migration performs a data backfill and must
run online; stop old API writers while applying it. Downgrade removes the new RBAC
and review tables, so back up their data before intentionally rolling back.


## Release authority (Task 005.2)

Agent-readable roles receive scoped `release.read` for safe status and history.
Only SUPER_ADMIN currently receives `release.manage`, `release.cancel` and existing
`rollback.invoke`; ownership alone cannot request deployment or activate a rollout.
Governed UAT/STAGING/PROD additionally require requester/activation authorizers and
original approvers to remain independent of current and request-time owners. Current
role revocation invalidates authority at selection, not just at creation. Strict API
bodies never accept a deployment adapter, URL or callback. Runtime-only users can read
eligible ACTIVE PROD descriptors but cannot inspect legacy or revoked history.

`test_governed_release_rechecks_current_owner_independence` and
`test_release_rbac_and_body_cannot_inject_controller_or_exposure` in
[test_releases.py](../../services/studio_api/tests/test_releases.py) enforce these
boundaries. PAUSE requires release management but needs no eligible fallback;
rollback permission never overrides current hard gates.


## Runtime consumption and preview (Task 006)

General `runtime.consume` remains separate from authoring and evaluation authority.
Only SUPER_ADMIN initially gains `runtime.preview` for DEV/UAT/STAGING; both consume and
preview are required outside PROD, with selected-agent scope checked before planning
and before invocation. Runtime-only Production consumption does not require Studio read
permissions. Owner-only receipts do not grant another administrator access to a private
trace. Aggregate metrics require platform administration and contain no request/user IDs.
Manifest required_permissions and binding read-only resource/operation scope intersect
caller authority; a planner, tool output or evaluation grant cannot expand that scope.
See [runtime authority tests](../../services/studio_api/tests/test_runtime_authority.py)
and [lifecycle/privacy tests](../../services/studio_api/tests/test_runtime_lifecycle.py).
