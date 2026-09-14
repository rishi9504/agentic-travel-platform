# Agentic Travel Platform

A production-oriented learning project with three major components:

1. **Studio — Control Plane**: builders create/version agents, MCP tools and data sources; run evaluations; use RBAC; and promote immutable versions.
2. **Super Agent — Runtime Plane**: classifies requests, extracts intent/entities, retrieves capabilities, plans/routes, executes agents/tools, aggregates evidence and evaluates results.
3. **Travel Experience — Product Plane**: trip planning plus a live journey companion with along-route discovery and detour-aware recommendations.

## Guiding principles

- Promote immutable artifacts; change environment bindings.
- Studio decides what may exist in production.
- Super Agent decides what to use at runtime.
- Rejected promotion attempts remain auditable; versions are not silently reset to draft.
- Production agents consume certified capabilities, not hard-coded endpoints.
- Routing metadata is versioned and evaluated.
- Logical enterprise boundaries are modeled even when the learning deployment collapses infrastructure to reduce cost.

## Repository layout

```text
docs/
  architecture/
  diagrams/
  adrs/
codex/
services/
  studio_api/
  super_agent/
  travel_api/
packages/
  contracts/
```

## Architecture docs

- [System Overview](docs/architecture/00-system-overview.md)
- [Studio](docs/architecture/01-studio.md)
- [Super Agent](docs/architecture/02-super-agent.md)
- [Travel Experience](docs/architecture/03-travel-experience.md)
- [Promotion & Environments](docs/architecture/04-promotion-environments.md)
- [RBAC](docs/architecture/05-rbac.md)
- [Capability Registry & Routing](docs/architecture/06-capability-registry-routing.md)
- [Roadmap](docs/architecture/07-roadmap.md)

The diagrams are stored as Mermaid source so GitHub renders them directly and they remain easy to edit.
