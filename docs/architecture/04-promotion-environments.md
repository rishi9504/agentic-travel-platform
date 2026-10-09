# Promotion and Environments

**Status:** Task 005 implements offline policy assessment and certification on the
existing lifecycle. Environment bindings (005.1), releases/traffic (005.2) and
runtime enforcement (006) remain future work. See the
[release design](../design/005.2-environment-release-rollout-rollback.md).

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

## Implemented promotion authority

DRAFT -> DEV_READY freezes the version and requires an explicit authorized review;
no evaluation is required for bootstrap. Typed manifests are validated; legacy JSON
remains supported. UAT_READY/CERTIFIED/STAGING/PRODUCTION requests pin an approved
risk and an explicitly activated policy version. Missing mappings block approval.
Publishing or activating a new policy affects new requests unless an administrator
explicitly revokes the prior policy. Exact selectors prohibit ambiguous fallback.

`domain.decide` remains the single final decision path. It rechecks evidence and
independent reviews, including request-time and current owners. An issued certificate
binds the target digest, policy, evidence fingerprint and OFFLINE_V1 context. Its
expiry/revocation/invalidation blocks subsequent approvals without rewriting an
already approved lifecycle state. Old history never grants a certificate.

Evidence repair changes the aggregate generation under the run lock. Approval
locks the same runs and compares the fingerprint again; a read-only UI decision
cannot establish permission for a later mutation. Invalidation observations and
assessment supersession append history; historical PASS/FAIL remains immutable.
Observations are recorded on authorized status/detail reads, not by workers or
background traffic controllers. See [the lock and recovery record](../design/005-promotion-policy-hidden-certification.md#post-implementation-record).


## Binding-aware authority (Task 005.1)

BOUND_V1 policies pin an environment selection revision. Agent-specific activation avoids
replacing another agent's context policy. Current compatibility and attestation evidence are
included in the assessment fingerprint; STAGING/PRODUCTION approval additionally requires a
currently valid separate context assertion. Selecting a new binding/platform revision or
revoking assurance makes the old approval stale. Historical offline policies/certificates
remain usable only within their explicitly offline claim; lifecycle approval still does not
deploy or grant remote access. 005.2 must consume context validity for release intent.
The [binding record](../design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record)
explains exact run locking, snapshot preservation and the conservative generation rule.
