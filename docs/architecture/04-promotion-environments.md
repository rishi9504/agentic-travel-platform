# Promotion and Environments

Logical lifecycle:

```text
DRAFT -> DEV -> UAT -> STAGING -> PRODUCTION -> DEPRECATED
```

Staging is production-equivalent, not necessarily a literal production clone.

Agent lifecycle state and promotion workflow state are separate.

Agent version states:
- DRAFT
- DEV_READY
- UAT_READY
- CERTIFIED
- STAGING
- PRODUCTION
- DEPRECATED

Promotion request states:
- PENDING
- APPROVED
- REJECTED
- CANCELLED
- EXPIRED

A rejected promotion does not silently reset the same version to DRAFT. The rejected attempt remains visible in promotion history. If behavior-defining configuration changes, create a new version.
