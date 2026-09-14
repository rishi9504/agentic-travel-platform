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
