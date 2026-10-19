# System Overview

**Status:** This diagram is the target architecture. Studio/registry/evaluation foundations, offline policy certification and environment context and local release/rollout reconciliation exist through 005.2; a local bounded runtime skeleton is implemented in 006 with completed local/CI verification. Real deployment/provider execution, online evaluation and travel integration remain planned. See the task index for status.

```mermaid
flowchart LR
    B[Builders] --> S[Studio / Control Plane]
    S -->|Certified capability manifests| R[(Production Registry)]
    U[End User] --> T[Travel Experience]
    T --> SA[Super Agent / Runtime Plane]
    SA --> R
    SA --> A1[Expert Agents]
    SA --> M[MCP Tools]
    SA --> D[Data Sources]
    A1 --> M
    A1 --> D
    SA --> O[Online Evaluation + Observability]
    O --> S
```

## Studio
Control plane for authoring, versioning, evaluating, certifying and promoting agents, MCP tools and data sources.

## Super Agent
Runtime orchestrator. It discovers certified capabilities and decides between direct response, direct tool use, one expert agent, or a multi-step workflow.

## Travel Experience
End-user product providing trip planning and a live journey companion.

## Control-plane/runtime-plane contract

Studio publishes immutable, certified capability manifests into an environment-specific registry. Runtime components resolve capabilities through the registry rather than embedding physical endpoints.
