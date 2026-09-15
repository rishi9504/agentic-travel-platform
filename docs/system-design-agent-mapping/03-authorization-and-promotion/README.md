# Decision 3 — Separate Identity, Authority and Approval Workflow

## The intuition

Authentication answers **who are you?** Authorization answers **what may you do to
this resource?** Promotion workflow answers **has the required independent review
happened?** Combining them creates hidden privilege.

Our tokens resolve an identity. Persisted, resource-scoped Role-Based Access Control
(RBAC) assignments provide authority. Promotion requests and reviews record workflow
state separately from the AgentVersion lifecycle.

## The invariant

- A token does not carry permanent platform authority.
- Agent ownership does not imply global administration.
- A passing evaluation does not grant permission to promote.
- Rejection changes the request, not the immutable version.
- Sensitive mutation and its audit record commit atomically.

## Failure avoided

If the version state itself were changed to `REJECTED`, one failed request could
corrupt the resource lifecycle and make a later corrected request ambiguous. If the
creator could certify and publish alone, the platform would have no separation of
duties.

## Best-practice mapping

| Platform mechanism | General pattern |
|---|---|
| platform and agent scopes | least privilege and resource-scoped authorization |
| independent production approval | separation of duties |
| append-only audit | forensic accountability |
| request state separate from resource state | workflow/resource separation |
| backend-filtered hidden evidence | authorization at the data boundary |

## Interview framing

Walk through one forbidden action. Identify the principal, resource, scope,
permission, policy decision and audit event. Security becomes concrete when every
decision has a resource boundary.
