# Codex Task 006 — Bounded, Release-Aware Super Agent Runtime

Status: DONE - bounded local runtime verified 2026-10-19.
Companion: [006 design](../docs/design/006-super-agent-runtime.md).
Prerequisites: 005, 005.1 and 005.2 DONE. Do not run deprecated 003-super-agent-skeleton.

## Read before editing

Read repository AGENTS.md files if present, [project context](../docs/project-context.md),
[learning contract](../docs/learning-documentation-contract.md), the companion design,
[005.2 runtime consumption contract](../docs/design/005.2-environment-release-rollout-rollback.md#expiry-revocation-and-task-006-contract),
[runtime architecture](../docs/architecture/02-super-agent.md),
[chapter 12](../docs/system-design-agent-mapping/12-agentic-runtime-travel-patterns/README.md)
and [ADR 006](../docs/adrs/006-bounded-release-aware-runtime.md).

Inspect registry.py, rollout_domain.py, release_domain.py, binding_domain.py,
authorization.py, evaluation_adapters.py, evaluation_runtime.py, evaluation_worker.py,
current migrations, OpenAPI/frontend contract checks and release/binding/evaluation tests.
Resolve discrepancies using current code for implementation facts. Record design deviations.

## Goal and scope

Deliver a deterministic local runtime vertical slice that consumes current eligible releases,
interprets requests, selects the simplest sufficient path and returns typed, traceable results.
Implement the companion's bounded Python state machine and trusted fake adapters.
No real provider keys or remote network integration is needed. LOCAL_SIMULATED must be explicit.

Keep ten typed logical nodes: request_processing, query_classification,
intent_entity_extraction, clarification_check, capability_retrieval, planner_router,
execution, evidence_aggregation, result_evaluation and post_processing.
Do not equate a node with a model call.

## Ordered implementation checkpoints

### 1. Contracts, storage and safe request lifecycle

Create services/super_agent with provider-neutral typed ports and strict schemas.
Use the existing identity/database/migration infrastructure and a thin runtime router;
do not fork authorization or import private worker internals.
Implement the design's request/read/clarification APIs, owner-scoped safe traces,
canonical idempotency and monotonic request outcomes. Concurrent identical submissions
must execute once logically; conflicting bodies return 409.
Implement deadline-based INTERRUPTED recovery without automatic work replay.
Start with fake classification and direct-response/clarification paths.

### 2. Release selection and execution authority

Implement scoped capability discovery and exact primary/candidate selection behind a resolver.
Inspect simulate_route: INTERNAL receives no customer traffic; PAUSE/no primary/invalid primary
or an allocated invalid candidate means no route. Do not silently fall back.
Persist a server-generated stable routing seed; pin the actual selected release's manifest,
bindings, rollout generation and platform context, including canary candidates.

Use runtime.consume plus explicit runtime.preview for nonproduction (SUPER_ADMIN initially).
Owners/builders/evaluators gain no implicit consumption authority.
Add the narrow typed invocation policy described in the design: intersect caller permission,
manifest, binding operation/resource scope and trusted local operation allowlist.
Unsupported permissions, writes, unknown adapters and unknown schemas fail closed.
DIRECT_TOOL uses a dependency of an eligible released agent, not a free-floating endpoint.

Recheck live authority before every physical attempt and after results return.
Use current release/binding/policy functions under the documented lock order.
No database transaction spans an external call. Drift blocks old plans, with no silent repinning.
Add PostgreSQL barrier tests here before expanding orchestration.

### 3. Planning and bounded execution

Implement DIRECT_RESPONSE, DIRECT_TOOL, EXPERT and sequential acyclic WORKFLOW.
Validate candidate handles, contracts, argument schemas, prerequisites and step mappings.
Tool text cannot change policy, capabilities or budgets.
Use concrete trusted schemas, not merely matching schema-reference strings.

Enforce server defaults from the design: 60-second request deadline, 5 candidates,
4 executable steps, 1 replan, 1 safe retry per logical step, 8 total physical adapter calls,
10-second per-call cap bounded by remaining time. Configuration may lower limits;
clients cannot raise them. Preserve total counters across replan/refresh/retry.
Reuse applicable credential/admission/deadline/cancellation ports without borrowing evaluation
grants. Count every physical model/tool/judge request, including safe authentication retry.
Do not replay completed steps or retry uncertain effects.
Return honest partial, blocked, clarification and failure outcomes.

### 4. Observability, evaluation and reproducible demonstrations

Persist bounded structured decisions, evidence/provenance, usage and sanitized failure codes.
No secrets, raw hidden evidence, private reasoning traces or unbounded payload logs.
Provide owner-scoped reads and safe low-cardinality aggregate metrics.
Implement an explicit offline test harness using typed nodes/result contracts; it must not
require a serving release to evaluate an unpublished candidate, and must never create a public
request flag that bypasses release authorization.
Create repeatable explicit local demos using existing release fixtures and fake adapters:
direct tool, expert, two-step workflow, clarification, canary, PAUSE and stale-context rejection.
Do not grant roles or activate releases on application startup.

### 5. Verification and learning closure

Implement every invariant in the companion's planned test matrix, using its names where useful.
Cover request replay races; caller scope; stable canary; stale bindings; pause/rollback;
policy/certificate/attestation/role revocation and expiry; deprecation; unknown schemas;
planner injection; budget exhaustion; failed result checker; cooperative and ignoring adapters;
interrupt recovery; trace ownership/redaction; and evaluation-versus-runtime authority isolation.

Run full SQLite and PostgreSQL tests, migration upgrade/downgrade/model drift with populated
legacy state, frontend tests/typecheck/build, Compose validation and diff checks.
Preserve existing 004–005.2 tests without weakening their assertions. Verify API contract drift.
Do not write “passed” for commands not completed.

Update the companion implementation record, chapter 12, ADR 006, architecture, README,
task/design indexes and project ledger with actual symbols, test names, commands/results,
deviations, one failure drill, alternatives and guarantee boundaries.
Only mark 006 DONE when the full acceptance and learning gates pass.

## Non-goals

No paid/live models, live MCP transport, cloud deployment, production identity provisioning,
real ticket/booking/payment writes, durable HITL console, persistent personal memory,
parallel multi-agent swarm, online evals, Jev integration or travel UI.
HITL remains a typed action-required hook with zero effect.
Framework adoption, cloud permissions or paid integration requiring a new product decision
must be raised explicitly; routine local implementation choices should proceed autonomously.

## Completion report

Report delivered behavior, concrete source/test references, observed checks, recovery command,
remaining limits and the next justified task. Do not equate LOCAL_SIMULATED releases or calls
with verified production traffic. The local runtime is implemented and verified; LOCAL_SIMULATED remains explicit.


## Completion - 2026-10-19

Implemented the full ordered local slice in services/super_agent: canonical idempotency,
owner-only reads/clarification, exact current release admission, concrete read-only schemas,
bounded shared calls, safe traces/metrics, interruption recovery, offline harness and repeatable
demos. Final implementation CI passed 307 PostgreSQL tests, 273 SQLite tests / 34 skips,
all 24 frontend tests, production build, migrations/drift and Compose. Local full/focused
runs and exact counts are in the [validation record](../docs/design/006-super-agent-runtime.md#final-validation).
Chapter 12, canonical ADR 006, architecture, indexes and project ledger are synchronized.
Recovery: `python -m services.super_agent.recovery`; no work is replayed.
Next is Task 007 design/implementation; paid/live integrations require their own decisions.
