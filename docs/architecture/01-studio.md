# Studio control plane

## Current status and historical scope

Tasks 001–004.3 implement Studio, registry and durable evaluation foundations. The bootstrap decisions below describe the original lifecycle model; policy-driven certification and environment release records are specified in Tasks 005–005.2. Follow the [task index](../../codex/README.md) for current implementation status.


The Studio control plane is a Python 3.12+ FastAPI service backed by PostgreSQL,
SQLAlchemy 2.x and Alembic. Routes validate HTTP inputs; `domain.py` owns promotion,
immutability, ownership and approval rules. Each request uses one database
transaction so a state change and its audit event commit or roll back together.

## Bootstrap decisions

- Agent metadata holds name, description and owner. Version `configuration` holds
  all behavior-defining data: prompts, model settings, tools, data bindings and
  routing metadata. Runtime configuration must never be stored in agent metadata.
- Version numbers are allocated under a parent-agent row lock. Submission and
  decisions lock the version, serializing concurrent promotion attempts.
- The explicit state sequence is DRAFT -> DEV_READY -> UAT_READY -> CERTIFIED ->
  STAGING -> PRODUCTION -> DEPRECATED. CERTIFIED is a manual admin attestation in
  this bootstrap; the evaluation engine was not part of Task 001. Task 004 subsequently implemented evidence production; automated certification policy remains Task 005.
- First submission permanently freezes configuration, even after rejection,
  cancellation or expiration. A new version is required for behavioral changes.
- Requests move from PENDING to one terminal workflow status; the version moves
  only on approval. A rejected attempt can be retried with a new request.
- A configured admin decides approvals, rejections and explicit expiration.
  Requesters may cancel their own pending requests. Production approval must be
  by an admin who is neither the agent owner nor the requester.
- Agent deletion archives the record. Only never-submitted versions can be
  deleted. Promotion decisions and audit events have no update/delete API.
- Lifecycle state represents promotion eligibility in this bootstrap. Publishing
  environment bindings and certified manifests belongs to the later registry work;
  approval here does not deploy an agent or invoke a runtime.

## Current identity boundary (Task 002)

`STUDIO_API_TOKENS` maps bearer tokens to names only. Persisted, resource-scoped
assignments supply authority through `authorization.py`. Names in tokens do not
automatically grant access to Studio. Compose supplies local demonstration tokens
on loopback ports; a one-shot CLI seeds the first administrator explicitly.

Stage reviews are distinct from final decisions. See [RBAC](05-rbac.md) for the
implemented role matrix, migration path, review policy and separation of duties.
Task 003 adds validated Agent Manifests and registry publication while preserving
this authorization boundary. Task 004 subsequently adds evaluation execution and evidence. Automated promotion policy/expiry belongs to 005; Super Agent runtime execution remains deferred.

## Agent version content (Task 003)

`Agent` and `AgentVersion` remain authoritative for identity, version number,
lifecycle, frozen state, ownership and timestamps. A version now has an explicit
`content_format`. Existing rows remain `LEGACY_CONFIGURATION` and preserve their
opaque JSON verbatim. They can continue through the existing promotion workflow,
but cannot be published to a capability registry.

New authoring should use `AGENT_MANIFEST`. Its behavior document is stored in the
one-to-one `agent_manifests` table with an independent schema version. Version 1 is
validated by the provider-neutral Pydantic contract in `manifest.py`; unknown
schema versions and physical dependency URLs are rejected. API manifest responses
compose the authoritative agent/version identity and lifecycle with this document,
so conflicting identity or state copies are never persisted in the manifest.


## Environment context (Task 005.1)

Physical dependency references live in privileged immutable `EnvironmentBindingVersion`
records, outside manifests. Agent/environment-scoped binding sets and independently pinned
Studio/runtime `PlatformRelease` digests are selected through generation-checked revisions.
`binding_domain.resolve` checks exact logical dependencies, supported ranges/capabilities,
governed risk, operation/data scopes and current recorded assurance. Evaluations pin safe
snapshots through the existing invocation envelope; the local fake adapter simulates allowed
operations and bounded write counts. It does not resolve secrets or call a remote service.

`CertificationContextAssertion` consumes the existing certificate plus context-bound evidence.
BOUND_V1 promotion approval rechecks it in the governance/version/run transaction; OFFLINE_V1
history remains explicitly offline. Binding views omit physical references, while detail
reads and administration have separate permissions. There is no tenant/project model;
existing agent scope is the isolation boundary. See the [implementation and lock record](../design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record)
and [worked binding lesson](../system-design-agent-mapping/10-environment-bindings-compatibility/README.md).
Local release reconciliation and rollout are implemented in Task 005.2; remote
authorization and traffic enforcement need external adapters.


## Environment releases and exposure (Task 005.2)

Studio preserves immutable environment release intent and separate observed work,
context-pinned simulated smoke, generation-checked rollout revisions and descriptor
activation history. The environment matrix and ReleasePanel show safe blockers,
primary/candidate allocation, cancellation and authorized pause/rollback. READY means
LOCAL_SIMULATED readiness. Release callbacks cannot activate traffic; INTERNAL/CANARY/
FULL are explicit actions. Reconciliation persists leases/fences before adapter work
and rechecks authority before accepting observations.

Current selection requires exact current policy, evidence, bindings, certificate and
roles. Legacy descriptors retain history but migrate LEGACY_UNVERIFIED and are excluded
from serving search. Rollback reuses descriptor IDs and revalidates the old release;
PAUSE records no-route when no fallback is eligible. The [release implementation record](../design/005.2-environment-release-rollout-rollback.md#post-implementation-record)
explains migration, total lock order, recovery and the Task 006 consumption contract.
