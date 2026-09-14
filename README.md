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

The diagrams are stored as Mermaid source so GitHub renders them directly and they remain easy to edit.

## Run Studio locally

Requires Docker Desktop with its Linux engine running. From the repository root:

```powershell
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8000/health
```

The API applies Alembic migrations before starting. Open http://localhost:8000/docs
for endpoint schemas. PostgreSQL data survives container restarts in `studio_data`.
Stop with `docker compose down` (this preserves the data volume).

For a Python development server (Python 3.12+):

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
docker compose up -d postgres
$env:DATABASE_URL = 'postgresql+psycopg://studio:studio@127.0.0.1:5432/studio?connect_timeout=5'
$env:STUDIO_API_TOKENS = '{"local-owner-token":{"name":"builder","role":"owner"},"local-admin-token":{"name":"reviewer","role":"admin"}}'
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn services.studio_api.main:app --reload
```

These tokens and database credentials are local demo values. The app uses
server-configured bearer identities, not caller-provided role headers. See
[Studio decisions](docs/architecture/01-studio.md) for the bootstrap scope.

## Exercise the API

In another PowerShell terminal:

```powershell
$owner = @{Authorization = 'Bearer local-owner-token'}
$admin = @{Authorization = 'Bearer local-admin-token'}
$agent = Invoke-RestMethod http://localhost:8000/agents -Method Post -Headers $owner -ContentType 'application/json' -Body '{"name":"Trip Planner","description":"Plans trips"}'
$version = Invoke-RestMethod "http://localhost:8000/agents/$($agent.id)/versions" -Method Post -Headers $owner -ContentType 'application/json' -Body '{"configuration":{"prompt":"Plan a trip","model":"fake","tools":[],"routing":{"tags":["travel"]}}}'
$promotion = Invoke-RestMethod "http://localhost:8000/versions/$($version.id)/promotions" -Method Post -Headers $owner -ContentType 'application/json' -Body '{"target":"DEV_READY"}'
Invoke-RestMethod "http://localhost:8000/promotions/$($promotion.id)/decision" -Method Post -Headers $admin -ContentType 'application/json' -Body '{"outcome":"APPROVED","reason":"Configuration reviewed"}'
Invoke-RestMethod "http://localhost:8000/versions/$($version.id)/promotions" -Headers $owner
Invoke-RestMethod http://localhost:8000/audit-events -Headers $admin
```

Agent CRUD uses `/agents` and `/agents/{id}`; version creation/listing uses
`/agents/{id}/versions`, and version read/update/delete uses `/versions/{id}`.
Agent PATCH replaces the name and description; version PATCH replaces the entire
configuration. DELETE archives agents and removes only never-submitted versions.
Promotion decisions support APPROVED, REJECTED, CANCELLED and EXPIRED, with a
required reason. Illegal transitions and immutable edits return 409; authorization
failures return 401/403; missing records return 404; invalid input returns 422.

## Tests and migration checks

Fast tests run against temporary SQLite databases built from the actual migration:

```powershell
.venv/Scripts/python.exe -m pytest -q
```

Run the same suite plus PostgreSQL concurrency checks against local PostgreSQL:

```powershell
docker compose up -d postgres
$env:TEST_DATABASE_URL = 'postgresql+psycopg://studio:studio@127.0.0.1:5432/studio?connect_timeout=5'
.venv/Scripts/python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
```

PostgreSQL tests create and remove a uniquely named schema per test; the database
user must have schema creation permission. SQLite does not validate PostgreSQL row
locking. Check the running database schema with:

```powershell
.venv/Scripts/python.exe -m alembic check
docker compose config --quiet
```

The next supplied prompt is `codex/003-super-agent-skeleton.md`; runtime and product
implementation are intentionally deferred.
