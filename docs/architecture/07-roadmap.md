# Roadmap

## Current sequence

```text
001  Studio backend bootstrap                     DONE
002  Scoped RBAC + approval foundations           DONE
003  Agent Manifest + Capability Registry         DONE
003.5 Studio Developer Console + Dev Auth         NEXT
004  Evaluation Platform                          PLANNED
005  Promotion Policies + Hidden Certification    PLANNED
006  Super Agent Runtime                          PLANNED
007  Travel Vertical + Maps MCP                   PLANNED
```

## Why Task 003.5 exists

The backend now contains enough control-plane behavior that continuing to validate it only through raw API calls creates unnecessary friction.

Task 003.5 builds a thin Studio UI and a safe local-development identity flow before the Evaluation Platform is added.

The UI is not a detour from the architecture. Future evaluation, promotion and observability features will use the same Studio shell.

## Task 003.5 scope

- React + TypeScript + Vite Studio application
- developer identity selector enabled only in explicit dev mode
- proper FastAPI/OpenAPI Bearer authentication UX
- local demo identities and explicit demo-role bootstrap
- Agents list/detail
- Agent Version / Manifest create, read and mutable-edit flows
- effective RBAC and agent-scoped role views
- promotion request/history/review/decision flows
- Capability Registry browser and privileged publication/retirement actions
- audit viewer
- frontend CI checks

It explicitly does **not** implement the Evaluation Platform, production Single Sign-On, MCP builder, data-source builder, Super Agent, or travel consumer UI.

## Task 004 — Evaluation Platform

Task 004 starts only after Task 003.5 is accepted. The Evaluation Platform should integrate with:

- immutable AgentVersion identity
- validated Agent Manifest
- Task 002 RBAC
- promotion/review history
- Capability Registry quality metadata
- the Studio UI shell established in Task 003.5

The evaluation design must distinguish development-visible evaluations, certification/holdout evaluations and later production/online signals. Full requirements belong in the Task 004 prompt and should be reviewed before implementation.

## Task 005 — Promotion Policies

Convert evaluation and review evidence into policy-driven promotion gates, hidden certification rules, overrides, rollout requirements and risk-dependent approval policy.

## Task 006 — Super Agent Runtime

Consume the certified Capability Registry through the provider-neutral search interface. Implement query processing, classification, intent/entity extraction, candidate retrieval, planning, execution, evidence aggregation, result evaluation and response post-processing.

## Task 007 — Travel Vertical

Build the first real product vertical using the platform: travel discovery, Maps MCP integration, route-aware POI discovery and journey simulation/load testing.
