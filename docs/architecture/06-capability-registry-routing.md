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
