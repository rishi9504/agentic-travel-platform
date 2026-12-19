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

## Learn while building

**Read everything through Task 005.1 in one place:** [Architecture and design handbook](docs/handbook-through-005.1.md). Includes the integrated explanation, design choices, trade-offs, failure drills and full checkpoint source documents. This is a pinned learning edition; the live task status below includes later work.

Start at the [documentation and learning map](docs/README.md). The [system design chapters](docs/system-design-agent-mapping/README.md) connect each pattern to its problem, benefits, trade-offs, source code, tests and failure exercises. The [learning documentation contract](docs/learning-documentation-contract.md) makes these updates part of task completion. [Decision records](docs/adrs/README.md) and the [discussion ledger](docs/project-context.md) preserve rationale and project continuity.

## Architecture docs

- [System Overview](docs/architecture/00-system-overview.md)
- [Studio](docs/architecture/01-studio.md)
- [Super Agent](docs/architecture/02-super-agent.md)
- [Travel Experience](docs/architecture/03-travel-experience.md)
- [Promotion & Environments](docs/architecture/04-promotion-environments.md)
- [RBAC](docs/architecture/05-rbac.md)
- [Capability Registry & Routing](docs/architecture/06-capability-registry-routing.md)
- [Roadmap](docs/architecture/07-roadmap.md)
- [System Design Through an Agent Platform](docs/system-design-agent-mapping/README.md)

The diagrams are stored as Mermaid source so GitHub renders them directly and they remain easy to edit.

## Promotion policies and certification (Task 005)

Studio now assesses stored evaluation evidence against immutable, activated policy
versions. Final approval rechecks policy, evidence, time and independent reviewers;
CERTIFIED approval issues its certificate in the same transaction. Workers cannot
promote a version. STAGING/PRODUCTION require a currently valid certificate, but
these lifecycle approvals do not deploy code or authorize production bindings.

After migrations and the administrator/demo-role seeds below, explicitly create the
seven deterministic promotion examples (no paid provider calls):

```powershell
docker compose exec -T studio_api python -m services.studio_api.seed_promotion --admin-subject reviewer
# Or with the local Python environment and DATABASE_URL configured:
.venv/Scripts/python.exe -m services.studio_api.seed_promotion --admin-subject reviewer
```

Run one form, not both. The command is repeatable and resumes an interrupted setup.
Passing and hidden examples reach PRODUCTION; missing, failed, expired and revoked
policy examples remain blocked. The exception example approves UAT using an actual
time-bounded soft exception while preserving its historical FAIL. Demo policies
activate platform selectors and are intended for a disposable local database.
Expired/revoked assertions are not renewed by rerunning the seed; create a new
candidate/version to demonstrate fresh certification.

In Studio version detail, approve the frozen version's governed risk, publish and
activate a policy before requesting a governed transition, assess its evidence,
record the required independent reviews, and check approval readiness. Builders
see only coarse hidden status; evaluators/admins can inspect permitted evidence
and history. Repaired evidence requires a fresh assessment; rejected requests
retain their history. See the [implementation/operations record](docs/design/005-promotion-policy-hidden-certification.md)
and [worked policy lesson](docs/system-design-agent-mapping/09-policy-certification-decisions/README.md).
Task 005.1 adds immutable environment bindings, independently selected Studio/runtime
releases, compatibility checks, pinned evaluation context and separate certification context
assertions. Studio version detail provides logical views and privileged management controls.
Physical references remain restricted, and the local adapter only simulates operations.
See the [binding implementation and learning record](docs/design/005.1-environment-bindings-platform-compatibility.md)
and [ADR 005](docs/adrs/005-immutable-environment-context.md).

To create the five repeatable local binding scenarios after migrations/role seeding:

```powershell
.venv/Scripts/python.exe -m services.studio_api.seed_bindings --admin-subject reviewer
```

Use a disposable local database configured through DATABASE_URL. The examples cover sandbox
tickets, authorized shared retrieval, changed operation scope, expired equivalence and an
incompatible runtime. Attestations are fixture evidence, not actual remote authorization.
The current agent is the scope boundary; remote identity/secret resolution and deployment
adapters remain absent.

## Run Studio locally

Requires Docker Desktop with its Linux engine running. From the repository root:

```powershell
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8000/health
docker compose exec -T studio_api python -m services.studio_api.seed --subject reviewer
docker compose exec -T studio_api python -m services.studio_api.seed_demo --admin-subject reviewer
```

The API applies Alembic migrations before starting. Run the seed command only once:
it records the first Super Admin grant and refuses repeats. Open
http://localhost:8000/docs for endpoint schemas. PostgreSQL data survives container
restarts in `studio_data`. The demo-role seed is safe to repeat: it creates only
missing grants through the normal policy and audit layer, and refuses to run until
the first administrator exists. Stop with `docker compose down` to preserve the data volume.
When upgrading an existing bootstrap installation, first stop the old API with
`docker compose stop studio_api`, then run the commands above. Existing agent owners
are migrated to scoped assignments; legacy token roles are not imported.

For a Python development server (Python 3.12+):

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
docker compose up -d postgres
$env:DATABASE_URL = 'postgresql+psycopg://studio:studio@127.0.0.1:5432/studio?connect_timeout=5'
$env:STUDIO_API_TOKENS = '{"local-admin-token":{"name":"reviewer"},"local-owner-token":{"name":"builder"},"local-evaluator-token":{"name":"evaluator"},"local-auditor-token":{"name":"auditor"},"local-user-token":{"name":"consumer"}}'
$env:STUDIO_CORS_ORIGINS = '["http://localhost:5173","http://127.0.0.1:5173"]'
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m services.studio_api.seed --subject reviewer
.venv/Scripts/python.exe -m services.studio_api.seed_demo --admin-subject reviewer
.venv/Scripts/python.exe -m uvicorn services.studio_api.main:app --reload
```

Skip the seed command if this database already has an administrator. These tokens
and database credentials are local demo values. Tokens identify users only;
persisted assignments govern access. See [RBAC](docs/architecture/05-rbac.md).

Start Studio Web in another terminal:

```powershell
Set-Location apps/studio_web
npm.cmd ci
npm.cmd run dev
```

Open http://localhost:5173 and select **Super Admin / reviewer**, **Agent Owner /
builder**, **Evaluator / evaluator**, **Auditor / auditor**, or **Runtime User /
consumer**. The selector loads only in Vite development when
`VITE_ENABLE_DEV_AUTH=true`. Production builds contain neither the chooser nor its
local token values. The selected identity remains in session storage until you use
**Switch**; HTTP 401/403 responses stay visible and never change it.

For Swagger, open http://localhost:8000/docs, select **Authorize**, enter the token
alone (for example `local-admin-token`), and select **Authorize** again. Swagger adds
the `Bearer` prefix. Tokens identify users only; persisted assignments authorize them.

| Local token | Identity | Assignment after bootstrap |
|---|---|---|
| `local-admin-token` | `reviewer` | platform `SUPER_ADMIN` from the one-shot seed |
| `local-owner-token` | `builder` | platform `AGENT_OWNER` |
| `local-evaluator-token` | `evaluator` | platform `EVALUATOR` |
| `local-auditor-token` | `auditor` | platform `AUDITOR` |
| `local-user-token` | `consumer` | platform `AUTHENTICATED_USER` |

## Run deterministic evaluations

Create the sample versioned dataset, deterministic evaluators and suite, then start
one or more asynchronous workers:

```powershell
docker compose exec -T studio_api python -m services.studio_api.seed_evaluation
docker compose --profile evaluation up --build -d --scale evaluation_worker=2 evaluation_worker
docker compose ps
```

In Studio, open an Agent Version that is already immutable. The Evaluation panel
lists published datasets and compatible suites. Select an optional compatible
baseline, submit the run, and inspect progress, case evidence, quality/cost/latency
metrics and comparison deltas. Hidden certification runs expose only restricted
status to builders.

For a host-based worker instead of Compose:

```powershell
$env:DATABASE_URL = 'postgresql+psycopg://studio:studio@127.0.0.1:5432/studio?connect_timeout=5'
.venv/Scripts/python.exe -m services.studio_api.seed_evaluation
.venv/Scripts/python.exe -m services.studio_api.evaluation_worker --concurrency 4
```

Worker IDs are unique by default. If a worker stops after claiming a case, another
worker reclaims it after the 60-second lease expires; fencing rejects a late result
from the original worker. Workers renew leases during bounded target/evaluator calls,
materialize large datasets in batches, and run reconciliation while idle. Use
`--once` for a bounded drain or run an explicit repair pass with:

```powershell
.venv/Scripts/python.exe -m services.studio_api.evaluation_worker --reconcile-once
```

Tasks 004.2 and 004.3 added persisted least-recently-served dispatch, fenced
materialization, due-driven reconciliation and hierarchical provider admission.
Task 004.3 closed the remaining identified gaps: saturated or invalid older runs do
not block runnable work; each physical target or provider-backed evaluator request,
including authentication refresh, obtains admission; and repair batching cannot
publish stale aggregates. Targets and provider-backed evaluators receive a deadline,
stable logical invocation ID and cooperative cancellation signal. The quota
coordinator and credential cache remain process-local adapters; independent worker
processes require shared coordination for cluster-wide limits.

Accepted runs use a durable, non-secret execution grant and continue after logout or
browser closure. A Super Admin can revoke that authority through
`POST /evaluation-runs/{run_id}/execution-grant/revoke`. Current RBAC is always
rechecked for reads, comparisons, cancellation and artifact retrieval.

## Exercise the Studio API

In another PowerShell terminal:

```powershell
$owner = @{Authorization = 'Bearer local-owner-token'}
$admin = @{Authorization = 'Bearer local-admin-token'}
$agent = Invoke-RestMethod http://localhost:8000/agents -Method Post -Headers $owner -ContentType 'application/json' -Body '{"name":"Trip Planner","description":"Plans trips"}'
$manifest = @{
  manifest_schema_version = 1
  manifest = @{
    description = 'Plans trips and explains route choices.'
    system_prompt = 'Create practical trip plans using declared logical dependencies.'
    model = @{ provider = 'provider-neutral'; model = 'reasoning-medium'; parameters = @{} }
    capabilities = @(@{ key = 'plan_trip'; description = 'Creates a trip plan from traveler constraints.' })
    routing = @{
      topics = @('trip_planning'); positive_utterances = @('Plan a weekend trip')
      negative_utterances = @('Book this hotel'); required_entities = @('destination')
      optional_entities = @('budget'); boundaries = @('Does not complete bookings')
    }
    tool_dependencies = @('maps.route:v3'); data_source_dependencies = @('travel-knowledge:v1')
    input_schema_ref = 'trip_request:v1'; output_schema_ref = 'trip_plan:v1'
    permissions = @{}; risk = @{ level = 'medium' }
  }
} | ConvertTo-Json -Depth 10
$version = Invoke-RestMethod "http://localhost:8000/agents/$($agent.id)/versions" -Method Post -Headers $owner -ContentType 'application/json' -Body $manifest
$promotion = Invoke-RestMethod "http://localhost:8000/versions/$($version.id)/promotions" -Method Post -Headers $owner -ContentType 'application/json' -Body '{"target":"DEV_READY"}'
Invoke-RestMethod "http://localhost:8000/promotions/$($promotion.id)/decision" -Method Post -Headers $admin -ContentType 'application/json' -Body '{"outcome":"APPROVED","reason":"Configuration reviewed"}'
Invoke-RestMethod "http://localhost:8000/versions/$($version.id)/promotions" -Headers $owner
Invoke-RestMethod http://localhost:8000/audit-events -Headers $admin
Invoke-RestMethod "http://localhost:8000/versions/$($version.id)/registry/DEV" -Method Post -Headers $admin
Invoke-RestMethod 'http://localhost:8000/registry/capabilities?environment=DEV&topics=trip_planning' -Headers $owner
```

Agent CRUD uses `/agents` and `/agents/{id}`; version creation/listing uses `/agents/{id}/versions`, and version read/update/delete uses `/versions/{id}`. New versions should send a validated manifest as above. Existing opaque `configuration` payloads remain readable legacy versions but cannot be published. Submitted versions are immutable. Promotion workflow state remains separate from AgentVersion lifecycle state. The DEV publication example succeeds after the shown DEV_READY approval; UAT, STAGING and PROD require exact matching lifecycle states.

The demo bootstrap's platform AGENT_OWNER grant enables creating agents; it does not give
access to other users' agents. Repeating an existing grant returns 409.
Creating an agent grants scoped ownership automatically. To delegate a builder:

```powershell
$grant = Invoke-RestMethod "http://localhost:8000/agents/$($agent.id)/roles" -Method Post -Headers $owner -ContentType 'application/json' -Body '{"subject":"alice","role":"BUILDER"}'
Invoke-RestMethod "http://localhost:8000/agents/$($agent.id)/roles" -Headers $owner
Invoke-RestMethod "http://localhost:8000/agents/$($agent.id)/permissions/me" -Headers $owner
Invoke-RestMethod "http://localhost:8000/agents/$($agent.id)/roles/$($grant.id)" -Method Delete -Headers $owner
```

An Alice token must separately map to `{"name":"alice"}` in STUDIO_API_TOKENS;
granting a role does not create credentials. Only Super Admins grant other roles.
Stage reviews can be posted to `/promotions/{id}/reviews` with
`{"stage":"EVALUATION","outcome":"APPROVED","reason":"Evidence reviewed"}`
while a request is pending. They do not finalize a request; the existing decision
endpoint does. A rejected review requires a Super Admin's explicit
`override_reason` to approve, and production independence still applies.

## Tests and migration checks

Fast tests use temporary SQLite databases:

```powershell
.venv/Scripts/python.exe -m pytest -q
```

Run the suite with PostgreSQL-specific concurrency behavior enabled:

```powershell
docker compose up -d postgres
$env:TEST_DATABASE_URL = 'postgresql+psycopg://studio:studio@127.0.0.1:5432/studio?connect_timeout=5'
.venv/Scripts/python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
```

Check migration drift and Docker Compose configuration:

```powershell
.venv/Scripts/python.exe -m alembic check
docker compose config --quiet
```

## Continuous Integration (CI)

GitHub Actions is configured in `.github/workflows/ci.yml` and runs on pushes and pull requests targeting `main`.

CI intentionally has three jobs:

1. **Studio Web build and tests** — installs the committed npm lockfile, typechecks and builds the production bundle, and runs Vitest.
2. **Fast tests (SQLite)** — installs the project, runs the complete fast test suite, and validates `compose.yaml`.
3. **PostgreSQL integration and migrations** — starts PostgreSQL 17, applies Alembic migrations, checks migration drift, and runs the test suite with `TEST_DATABASE_URL` so PostgreSQL locking/concurrency tests execute.

This matters because SQLite is useful for fast feedback but does not validate PostgreSQL row-locking semantics used by the promotion workflow.

Future Codex tasks must keep both jobs green. They must not disable tests, reduce assertions, or remove PostgreSQL coverage merely to satisfy CI.

## Implementation order

The current task sequence is:

```text
001    Studio bootstrap                         DONE
002    Studio RBAC + approval foundations       DONE
003    Agent Manifest + Capability Registry     DONE
003.5  Studio Developer Console + Dev Auth      DONE
004    Evaluation Platform                      DONE
004.1  Evaluation correctness + scale hardening DONE
004.2  Evaluation distributed correctness       DONE
004.3  Evaluation closure verification          DONE
005    Promotion policies + hidden certification DONE (offline)
005.1  Environment bindings + compatibility      DONE (control-plane)
005.2  Environment release + rollout/rollback    DONE (local)
006    Super Agent runtime                       DONE (local simulated)
006.1  Runtime workspace + shared UI foundation   DONE (local/simulated)
006.2  Evaluation workspace                      DONE (local/simulated)
006.3  Governance workspace                      authored, deferred
006.4  Interface parity closure                  authored, deferred
006.5  Portable agent transfer                   authored, deferred
007.0  Foundation + real provider boundary       authored — next
007.1  Routes/places + Maps MCP                   authored
007.2  Durable trip + detour discovery            authored
007.3  Mobile travel companion + runtime          authored
007.4  Private deployment + acceptance            authored
```

Task 005 is complete for offline policy-driven promotion and hidden certification.
Task 004 workers still cannot certify, promote, deploy or publish an AgentVersion.
Task 005.1 is complete for environment bindings and platform compatibility. Task 005.2
is complete for local environment release, rollout and rollback. Task 006 is complete for the local runtime; Tasks 006.1 and 006.2 are complete; the December 007 fast path is next. See `codex/README.md` for the canonical task index and
`docs/architecture/07-roadmap.md` for scope.
The old `codex/003-super-agent-skeleton.md` file is retained only as a deprecation pointer; do not run it.


### Local release reconciliation and rollout (Task 005.2)

Release intent, observed readiness and exposure are separate. Studio's ReleasePanel
shows four environments, safe blockers, initial zero allocation, candidate/primary,
rollout history and permission-gated actions. Legacy registry rows remain historical
but LEGACY_UNVERIFIED and cannot serve through active search. The old publication
endpoint requires current eligible full activation, including exact retries.

With the API database configured and migrations at head:

```powershell
python -m services.studio_api.release_worker
python -m services.studio_api.release_worker --once
python -m services.studio_api.seed_release --admin-subject reviewer
```

The worker drains due local fake DEPLOY/SMOKE steps. Schedule another poll after
persisted retry delay; restart resumes leases, and stale results are fenced. The
explicit demo creates real local evaluation/approval/context fixtures, then v1 full,
v2 failed smoke at zero, successful simulated canary/full, rollback, revocation and
PAUSE. Completed demo repeats preserve IDs/history. It performs no cloud deployment
or customer traffic. If interrupted after deliberate revocation, inspect and PAUSE
manually. See the [release implementation, recovery and runtime consumption contract](docs/design/005.2-environment-release-rollout-rollback.md#post-implementation-record).

## Local Super Agent runtime (Task 006)

The local bounded runtime is implemented and verified. It consumes
current released capabilities, selects direct response/tool/expert/sequential workflow,
asks clarification, and returns explicitly LOCAL_SIMULATED typed results. Real provider
transport, remote IAM, writes, durable human workflows and travel UI remain deferred.
Read the [design and recovery record](docs/design/006-super-agent-runtime.md#local-implementation-record---2026-10-19),
[learning walkthrough](docs/system-design-agent-mapping/12-agentic-runtime-travel-patterns/README.md),
and [ADR 006](docs/adrs/006-bounded-release-aware-runtime.md).

Public endpoints use existing bearer identities and persisted roles:

- POST `/runtime/requests` requires `Idempotency-Key`; exact replay returns the same
  RUNNING receipt (202) or terminal result (200), changed input returns 409.
- GET `/runtime/requests/{id}` returns only the current caller's safe result/trace.
- POST `/runtime/requests/{id}/clarifications` creates an owned child with new complete
  input and an idempotency key; it rechecks current release authority.
- GET `/runtime/metrics` exposes bounded administrator aggregates without user/request labels.

A configured AUTHENTICATED_USER can consume PROD. Other environments additionally
require `runtime.preview` (SUPER_ADMIN initially). Owners/builders/evaluators receive
no implicit consumption rights. Runtime bodies cannot choose roles, releases, adapters,
seeds, endpoints or increased budgets. A minimal request body is `{"query":"Hello"}`.
Route discovery additionally supplies `{"entities":{"route":"local-route"}}`.

After applying migrations and configuring existing authorized fixture identities:

```powershell
python -m services.super_agent.demo --admin-subject reviewer
python -m services.super_agent.recovery
python -m services.super_agent.recovery --purge
```

The explicit demo creates read-only local DEV release fixtures and demonstrates direct
tool, expert, workflow, clarification, canary, PAUSE and stale-context rejection. Completed
demo repeats preserve historical IDs/results and leave the environment PAUSED. It is not
run at startup and performs no network calls or real customer traffic.

Recovery marks expired RUNNING requests INTERRUPTED without replaying adapter work.
Retry intentionally with a new key. Retention defaults to 30 days via `RUNTIME_RETENTION_DAYS`
(1-365); `--purge` deletes up to 100 expired terminal receipts/traces per invocation.
Idempotency lasts while the receipt is retained. Eight request slots and sixteen physical
call slots bound the process; a timed-out ignoring adapter occupies its slot until return.
See the design for cooperative deadline, revocation and interrupted-work limits.


Task 006 verification: full final CI passed 307 PostgreSQL tests, 273 SQLite tests with
34 PostgreSQL-only skips, all 24 frontend tests, production build, migrations/drift and
Compose checks. See [exact runs and boundaries](docs/design/006-super-agent-runtime.md#final-validation).
Tasks 006.1 and 006.2 are complete; 007 is now the next priority; live integrations and real side effects were not part of this local slice.


## Frontend overhaul plan — 2026-10-25

Read the [single-page gap review and UI plan](docs/design/006-ui-overhaul-plan.md).
The existing frontend covers core Studio operations and governance panels; it lacks a
runtime workspace, evaluation asset authoring and several guided/operational workflows.
[Tasks 006.1–006.5](codex/README.md) close these gaps and add validated agent transfer.
The [API inventory](docs/frontend-api-coverage.md) tracks screen coverage and required tests.
Prompts/designs are authored; application implementation has not started in this update.

Workspace verification (2026-10-26): owner-scoped Run and paginated Evaluate authoring/
evidence are implemented. Full CI passed 314 PostgreSQL tests, 280 SQLite tests / 34 skips,
42 frontend tests/build and 6 real-browser journeys. The final guided runtime forms pass
44 local frontend tests/build and the same six browser journeys. See the
[006.1 record](docs/design/006.1-runtime-workspace.md#final-validation-and-closure---2026-10-26),
[006.2 record](docs/design/006.2-evaluation-workspace.md#final-validation-and-closure---2026-10-26)
and [CI](https://github.com/rishi9504/agentic-travel-platform/actions/runs/40324197960).
Run browser acceptance with `npm run test:browser` in apps/studio_web after
`npx playwright install chromium`; it uses a disposable database and local adapters.

## December private travel MVP — 2026-12-20

Start with the [master Codex execution prompt](codex/007-december-travel-mvp.md). It specifies a consolidated permission preflight, five task prompts with companion designs, continued local work when credentials/deployment are blocked, and stacked PRs plus a final batch-review PR (no automated merge or deployment). This supersedes the preceding *ordering* of remaining Studio work, not the guarantees or eventual scope. 006.3–006.5 are deferred and remain authored. All 007 milestones are proposed until verified; the travel product is not yet ready for live use.
