# Capability Registry and Routing

## Purpose

The Super Agent must discover capabilities without knowing physical service addresses or loading every registered agent description into one prompt.

Studio publishes certified, immutable capabilities into an environment-scoped registry. Runtime consumes the registry through a search abstraction.

## Capability contract

A capability entry should represent the contract needed for discovery and invocation rather than infrastructure placement.

Example:

```yaml
capability: discover_places_along_route

provider:
  type: agent
  id: discovery-agent
  version: 2.4.0

contract:
  input_schema: discovery_request_v3
  output_schema: discovery_response_v2

routing:
  description: Finds worthwhile places near an active route.
  topics:
    - sightseeing
    - road_trip
    - nearby_places
  positive_utterances:
    - Anything worth seeing on my way?
    - Find a historical stop with less than a 15 minute detour.
  negative_utterances:
    - Book a hotel.
  required_entities:
    - route
  optional_entities:
    - interests
    - max_detour_minutes

quality:
  routing_accuracy: 0.963
  task_success: 0.947
  p95_latency_ms: 1800

environment:
  name: prod
  status: healthy
```

## Environment separation

Logical capability identity and physical environment binding are separate.

The same immutable artifact may be certified in multiple environments while resolving to different endpoints, credentials, quotas and mutable state.

```text
maps.search_along_route:v3

UAT     -> UAT deployment / credentials
Staging -> staging deployment / credentials
Prod    -> production deployment / credentials
```

## Routing pipeline

```mermaid
flowchart TB
    Q[User Request] --> N[Normalized Intent / Entities]
    N --> IDX[Capability Search]
    IDX --> K[Top-k Candidates]
    K --> AUTH[Permission / Policy Filter]
    AUTH --> HEALTH[Quality / Health Filter]
    HEALTH --> PLAN[Planner / Router]
    PLAN --> EXEC[Execution]
```

Candidate discovery and final routing are intentionally separate stages.

### Candidate discovery

May eventually combine:

- capability metadata
- topic match
- positive and negative utterance similarity
- required entity availability
- semantic similarity
- permissions
- environment eligibility
- health
- historical routing/task quality

### Final routing

The planner sees only a small candidate set and may choose:

- direct response
- direct MCP/tool invocation
- one expert agent
- multi-step workflow

## Scale principle

Do not increase prompt size linearly with the number of registered agents.

The conceptual flow should remain stable at 1, 10, 100 or 1000+ capabilities by improving candidate retrieval rather than inserting every manifest into the LLM context.

## Publication rule

Production runtime discovers only capabilities that have passed the required promotion path and were explicitly published into the Production registry.

A draft or arbitrary UAT endpoint must never become discoverable by the Production Super Agent merely because it exists.

## Initial implementation

Use PostgreSQL and structured search first. Introduce embeddings/vector or hybrid retrieval only when capability count and measured routing quality justify it.

This keeps the first routing implementation observable and establishes a baseline against which later semantic retrieval can be evaluated.

## Task 003 implementation

### Immutable manifest contract

Manifest schema version 1 contains a description, behavior instructions, abstract
model/provider configuration, stable declared capability keys, builder-reviewable
routing metadata, logical tool and data dependencies, logical input/output contract
references, and permission/risk placeholders. Routing metadata preserves topics,
positive and negative utterances, required and optional entities, and explicit
boundaries. Keys, dependencies, contracts, uniqueness and list contents are
validated. Unknown fields are rejected so accidental behavior configuration cannot
bypass review. Mutable quality and health observations are not valid manifest fields.

Logical dependencies may look like `maps.search_along_route:v3` or `poi-index:v7`.
References containing a URI scheme such as `https://` are rejected because physical
endpoints and credentials belong to later environment bindings.

The API accepts either deprecated `configuration` or `manifest` plus
`manifest_schema_version`, never both. Legacy rows remain readable and explicitly
identified; they are not silently interpreted as manifests. Manifest creation and
mutable updates are audited. Both the general version PATCH and the dedicated
manifest PATCH use the same domain immutability check, so submission freezes every
behavior-editing path.

### Registry records and publication

Each declared capability produces one `CapabilityRegistryEntry` per provider
version/environment. The row snapshots provider identity/version, contract refs and
routing data from the exact frozen manifest. Quality placeholders (`task_success`,
`routing_accuracy`, `p95_latency_ms`, `average_cost`) and health status are separate
mutable observations on the registry entry. No endpoint mutates those observations
until the evaluation/observability policy exists.

Historical Task 003 publication used this mapping (superseded for serving by 005.2 below):

| Registry environment | Required current lifecycle |
|---|---|
| DEV | DEV_READY |
| UAT | UAT_READY |
| STAGING | STAGING |
| PROD | PRODUCTION |

`CERTIFIED` is a gate and has no registry. Draft, legacy, archived, unfrozen,
deprecated and mismatched versions cannot create entries. Repeating an exact prior
publication returns the existing rows without new audit events, even after lifecycle
advancement; this is idempotent retrieval and cannot introduce a new capability.

The `(environment, capability key, version ID)` constraint prevents duplicate
publications. A nullable active-slot constraint permits only one ACTIVE row for an
environment/key while retaining unlimited history. Publishing a newer eligible
version atomically marks the prior row SUPERSEDED, links it to its replacement and
audits both events. PostgreSQL transaction advisory locks serialize the stable
environment/key across different providers; row constraints remain the final guard.
Entries may be UNPUBLISHED or DEPRECATED without deletion. Terminal actions are
idempotent when repeated with the same status and are audited once. Promoting a
provider version to DEPRECATED retires all of its ACTIVE entries atomically. An
agent cannot be archived while it still provides an ACTIVE entry; the registry
must first be unpublished, deprecated or superseded.

Registry mutation requires `registry.publish` or `registry.update`, currently held
only by platform `SUPER_ADMIN`. Agent ownership and builder assignment never imply
publication authority. Scoped owners/auditors can inspect entries for agents they
can read. `AUTHENTICATED_USER` can search/fetch only ACTIVE PROD capabilities and
cannot request inactive history. Registry actions use agent-scoped audit events.

### Search boundary

`CapabilitySearch` is an implementation-neutral protocol taking a typed
`CapabilitySearchQuery` and returning `CapabilitySearchResult` values rather than
ORM rows. The initial SQLAlchemy implementation filters by environment, capability,
provider type, topics, text, status and bounded result count. Positive utterances,
descriptions and topics contribute discoverable text; exact negative utterances and
boundaries exclude a structured text match. This is an observable lexical baseline,
not semantic routing. The later Super Agent can depend on this contract while a
hybrid/vector provider replaces the implementation.

Current APIs:

| Endpoint | Purpose |
|---|---|
| GET/PATCH `/versions/{id}/manifest` | Read composed manifest identity or update while mutable |
| POST `/versions/{id}/registry/{environment}` | Idempotently publish all declared capabilities |
| GET `/registry/capabilities` | Structured environment-scoped search/list |
| GET `/registry/capabilities/{environment}/{key}` | Fetch the active stable capability |
| GET `/registry/entries/{id}` | Fetch an authorized historical/provider entry |
| POST `/registry/entries/{id}/status` | Unpublish or deprecate without deletion |

Task 003 did not add runtime endpoints, endpoint/credential bindings, semantic
retrieval, generated routing metadata, quality ingestion or deployment automation.


## Current release serving contract (Task 005.2)

The earlier exact-retry rule is tightened: POST registry publication only returns a
currently eligible full environment release activation. Lifecycle equality is replaced
by exact approved environment milestone plus current binding/policy/certificate authority.
Rollback reuses the unique descriptor and appends RegistryActivation history. All
registry writers and current eligibility reads share governance; full activation takes
sorted capability locks and replaces complete bundles in one transaction.

Existing descriptor rows migrate LEGACY_UNVERIFIED without invented certification.
Authorized history retains them, but active search and runtime-only PROD entry reads
exclude them. VERIFIED identifies local release authority; health remains LOCAL_SIMULATED.
Removing one capability or displacing a bundle makes the old primary ineligible. There
is one ACTIVE registry primary; canary allocation belongs to RolloutRevision and the
local simulator, not a second ACTIVE row.

Task 006 must select the eligible primary/candidate under the current revision, honor
PAUSE and recheck live authority at invocation. Cached ACTIVE alone is insufficient.
SQL discovery is lexical; runtime execution, semantic retrieval and remote enforcement
remain deferred. See [migration and runtime contract](../design/005.2-environment-release-rollout-rollback.md#post-implementation-record).
