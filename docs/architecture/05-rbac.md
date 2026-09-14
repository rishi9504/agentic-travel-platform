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
