# RBAC

RBAC means Role-Based Access Control.

Initial roles:

| Role | Key permissions |
|---|---|
| Super Admin | platform policy, hidden evaluations, approve/reject promotion, rollback, audited override |
| Agent Owner | manage owned agent, create versions, visible evaluations, request promotion |
| Builder / Editor | develop agents, tools and data bindings in allowed non-production scopes |
| Evaluator / Reviewer | certification and evaluation permissions |
| Authenticated User | consume production capabilities |
| Viewer / Auditor | read-only configuration, evaluation and history access |

An Agent Owner may request promotion but should not be the sole production approver. Hidden certification suites are platform-owned. Sensitive transitions must be audited, and promotion history is retained rather than overwritten.
