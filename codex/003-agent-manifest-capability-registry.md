# Codex Prompt 003 — Agent Manifest and Capability Registry

This task runs after Studio RBAC is complete.

Read first:

- `docs/architecture/00-system-overview.md`
- `docs/architecture/01-studio.md`
- `docs/architecture/04-promotion-environments.md`
- `docs/architecture/06-capability-registry-routing.md`
- current Studio models/domain services/migrations/tests

Preserve all Task 001 and Task 002 invariants.

## Goal

Replace the opaque agent-version configuration concept with a validated, versioned Agent Manifest and introduce an environment-scoped Capability Registry that can later be consumed by the Super Agent.

Do not implement the Super Agent runtime in this task.

## Agent Manifest

An AgentVersion must expose a typed/validated manifest containing at least:

- agent identity and version
- description
- system prompt / behavior instructions
- model configuration abstraction
- declared capabilities
- routing metadata
- MCP/tool dependencies
- data-source dependencies
- input schema reference
- output schema reference
- permissions / risk metadata placeholders

Routing metadata should support:

- topics
- positive utterances
- negative utterances
- required entities
- optional entities
- explicit non-capabilities / boundaries

Keep routing metadata builder-reviewable. Do not assume generated metadata is automatically trustworthy.

## Dependency references

Tool and data-source dependencies should be logical/versioned references, not hard-coded physical URLs.

Example:

```text
maps.search_along_route:v3
poi-index:v7
```

Environment-specific endpoint/credential bindings belong outside the immutable behavior manifest.

## Capability Registry

Add persistence/domain APIs for environment-scoped certified capability entries.

A registry entry should identify at least:

- capability name
- provider type (`agent` initially; extensible to tool/workflow)
- provider ID
- immutable provider version
- environment
- input/output contract references
- routing metadata needed for discovery
- quality metadata placeholders
- health/status metadata placeholder
- publication timestamp

Only versions whose lifecycle/promotion state makes them eligible may be published to an environment registry.

Do not allow a mutable draft to appear in the Production registry.

## Registry operations

Implement domain operations/APIs to:

- publish an eligible agent version to an environment registry
- supersede/unpublish/deprecate a registry entry without deleting audit history
- list/search capabilities by environment
- fetch a capability/provider by stable identifiers

The publication operation must be idempotent for the same immutable version/environment combination.

## Search abstraction

Create a provider-neutral capability-search interface so the later Super Agent does not query SQL directly.

For this task a PostgreSQL implementation is enough.

Support basic filtering/search using structured metadata. Do not add a vector database yet unless justified by measured need.

The interface should later allow hybrid/semantic retrieval without changing Super Agent contracts.

## Quality metadata

Model placeholders for runtime/evaluation signals such as:

- task success
- routing accuracy
- p95 latency
- average cost
- health

Do not build the evaluation engine yet.

## Immutability and provenance

Once a version is frozen/submitted, its behavior-defining manifest remains immutable.

Registry publication must point to the exact immutable version that passed promotion.

Changing prompt/model/tool/data/routing configuration requires a new AgentVersion.

## Audit

Audit:

- manifest creation/update while mutable
- registry publication
- supersede/unpublish/deprecate
- any administrative override

## Tests

Cover at least:

- typed manifest validation
- positive/negative utterance persistence
- logical tool/data references
- frozen manifest cannot be mutated
- draft cannot publish to Production registry
- eligible version can publish
- publication is idempotent
- previous registry history is not erased when a version is superseded
- registry is environment scoped
- search interface returns only eligible entries for requested environment
- RBAC from Task 002 is enforced

## CI requirement

Before completion:

- run the full SQLite test suite
- run PostgreSQL-backed tests
- run migrations and `alembic check`
- keep `.github/workflows/ci.yml` green-compatible

Do not disable existing tests or bypass RBAC/promotion rules.

## Non-goals

Do not implement yet:

- LLM-generated routing metadata
- vector/embedding capability search
- evaluation engine
- hidden evaluation policy
- Super Agent runtime
- MCP runtime deployment
- frontend UI

## Task 003 clarifications added after RBAC

### Keep one source of truth

`Agent` and `AgentVersion` remain authoritative for agent ID, version number, lifecycle state, frozen state, ownership and timestamps. The manifest is the behavior/configuration document associated one-to-one with an AgentVersion. API responses may compose version identity with manifest content, but do not persist conflicting copies of lifecycle/version state inside the manifest.

Add an independent `manifest_schema_version` so future manifest formats can evolve without changing historical immutable manifests. Reject unknown schema versions explicitly.

### Stable capability identifiers

Declared capabilities need stable machine keys such as `discover_places_along_route` plus human-readable descriptions. Prefer one registry entry per declared capability/provider-version/environment so capabilities can later be discovered independently.

### Exact registry eligibility

Use this exact initial lifecycle mapping rather than fuzzy ordering:

```text
DEV      <- DEV_READY
UAT      <- UAT_READY
STAGING  <- STAGING
PROD     <- PRODUCTION
```

`CERTIFIED` is a lifecycle gate, not a registry environment. DRAFT, CERTIFIED-only, DEPRECATED or mismatched lifecycle/environment combinations cannot be newly published.

### Registry history and current state

For a given `(environment, capability key)`, allow at most one ACTIVE entry. Publishing a newer eligible provider/version atomically supersedes the previous ACTIVE entry while preserving the old row and audit history. Re-publishing the exact same immutable capability/version/environment is idempotent.

Do not hard-delete registry history. Distinguish ACTIVE, SUPERSEDED and DEPRECATED states clearly.

### Registry authorization

For Task 003, registry mutation is a privileged operation. Agent Owners and Builders may not directly publish to PROD simply because they own the agent. Use a dedicated registry permission or SUPER_ADMIN-only mutation initially. Later a deployment controller can automate publication after promotion.

### Search contract

The registry search interface should return typed result objects, not SQLAlchemy rows. It should accept at least environment, optional capability/text criteria, optional topics/provider type, active-only (default true), and bounded result count. Keep the interface implementation-neutral so semantic or hybrid retrieval can replace PostgreSQL search later without changing the Super Agent contract.

### Mutable quality versus immutable manifest

Runtime quality and health values are mutable observations and must not be stored as behavior-defining fields that force a new AgentVersion whenever latency, cost or success rate changes. Keep measured quality/health logically separate from the immutable manifest.

### Legacy configuration migration

Task 001/002 persisted opaque `AgentVersion.configuration` JSON. Do not silently reinterpret arbitrary legacy JSON as a valid manifest. Existing rows must remain readable, but either validate/migrate compatible rows deliberately or retain an explicit legacy representation. Document that compatibility path and keep all existing RBAC/promotion/audit guarantees green.

### Additional tests

Also cover:

- unknown manifest schema version is rejected
- manifest cannot bypass AgentVersion immutability through a separate endpoint
- exact lifecycle-to-environment mapping is enforced
- Agent Owner/Builder cannot directly publish to PROD
- only one ACTIVE registry entry exists for an environment/capability
- concurrent PostgreSQL publication cannot create two ACTIVE entries
- search defaults to active entries and never leaks across environments
- existing Task 001/002 tests remain green
