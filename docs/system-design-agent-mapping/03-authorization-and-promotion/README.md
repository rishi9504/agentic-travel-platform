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

## Current code and learning drill

**Status:** Implemented scoped roles and independently approved offline certification.
Certification is issued atomically with final approval, never automatically by workers.

Read [authorization.py](../../../services/studio_api/authorization.py), especially assignment_permissions and require_independent_approver.
Inspect the relevant scenarios in [verification source](../../../services/studio_api/tests/test_rbac.py).

**Exercise:** Give an identity a platform AGENT_OWNER role. Does it own every agent? Then remove a grant between page load and approval.

**Expected reasoning:** Platform owner permits creating agents, not global ownership. Each mutation must check current authority. Backend enforcement is essential because a hidden button is not authorization.

**Alternative and evolution:** Role claims in long-lived tokens simplify checks but delay revocation and resource-scope changes. Persisted checks add database dependency; cache only with explicit invalidation bounds.

After changing this component, record the exact new test names and the observed result here.

Tests to inspect: `test_same_identity_different_scopes_and_revocation` and
`test_production_exception_requires_two_independent_current_authorities` in
[promotion closure tests](../../../services/studio_api/tests/test_promotion_closure.py).
The Task 005 full run passed 169 PostgreSQL tests and 149 SQLite tests (20 skipped),
including current-role rechecks and owner/requester separation. See
[chapter 9](../09-policy-certification-decisions/README.md) for the exception exercise,
exact transaction boundary and the cost of serialized governance.
