# Travel Experience — Product Plane

**Status:** Proposed Task 007 product architecture; these services and live integrations are not implemented at this baseline.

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
