# Travel Experience — Product Plane

**Status:** Proposed Task 007 product architecture; these services and live integrations are not implemented at this baseline. See the [December MVP execution plan](../../codex/007-december-travel-mvp.md) and task-specific companion designs.

The product continues helping after trip planning is complete.

```mermaid
flowchart TB
    GPS[Location and Route Progress] --> RS[Route State Service]
    RS --> LA[Look-ahead Engine]
    LA --> DISC[Discovery Agent]
    DISC --> GEO[Geo and POI Search]
    DISC --> MAPS[Maps Integration]
    DISC --> KNOW[Travel Knowledge]
    GEO --> C[Candidates]
    MAPS --> C
    KNOW --> C
    C --> DR[Detour and Ranking]
    DR --> REC[Recommendation]
```

Large owned or public data may include OpenStreetMap, Wikidata, Wikipedia-derived knowledge, and trip/evaluation history. Live providers supply routes, traffic, fresh place details, weather, and booking or availability data.

GPS updates must not trigger an LLM call directly. Location updates are reduced deterministically, meaningful route progress is detected, candidates are refreshed, and agent reasoning runs only when the candidate state materially changes.

Initial expert agents:
- Trip Planner
- Discovery Agent
- Route Agent
- Knowledge Agent

## First private MVP (proposed)

Build route/geocode/place tools via one approved provider, durable owner-scoped trip and deterministic route progress, bounded road-detour ranking, a separate mobile web/PWA product surface, and authenticated private deployment. Use existing release-aware Super Agent for model/tool orchestration. GPS is opt-in foreground only; no language model call per GPS fix, no raw location history by default, no live claims offline. Open navigation in a dedicated navigation app; no booking/payment or turn-by-turn driving replacement. Provider data requires provenance, freshness, attribution and explicit missing-data states. Actual live readiness requires credentials/budget, private TLS and phone/restart/fallback acceptance; local simulation is not sufficient.
