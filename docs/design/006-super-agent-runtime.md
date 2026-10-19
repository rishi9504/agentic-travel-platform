# Task 006 Design — Bounded, Release-Aware Super Agent Runtime

Status: DONE - bounded local runtime verified 2026-10-19.
Companion: [Codex prompt](../../codex/006-super-agent-runtime.md).
Reviewed against implementation baseline `8abdc9f`, including completed 005.2.
The prerequisite design below is preserved; actual implementation and observed validation follow.

## Problem and boundary

Studio can now certify a version, bind its dependencies and select an eligible release.
A user still needs a runtime that interprets a request and executes that exact allowed
behavior. Searching an ACTIVE descriptor is insufficient: rollout, authority or bindings
can change before invocation, and a canary candidate is not a second ACTIVE descriptor.

Build a deterministic, provider-neutral runtime vertical slice with production-shaped
authority boundaries. The first deployment remains local: fake classifiers, planners,
tools and expert invokers; every result identifies LOCAL_SIMULATED execution.
Real model APIs, Model Context Protocol (MCP) transport, cloud identities, booking/payment,
ticket writes, online evaluation and production traffic control are separate work.
Do not require paid credentials to implement or verify this task.

## Design choices and alternatives

| Choice | Why selected | Alternative and cost |
|---|---|---|
| Typed bounded Python state machine | Makes transitions, budgets and security gates explicit and testable | A free-running model loop hides termination; a graph framework adds dependencies before durable graph requirements exist |
| Retrieval before planning | Keeps the planner candidate set small and eligible | Entire catalog prompts increase cost and exposure; lexical retrieval can miss relevant capabilities |
| Model proposes; deterministic code authorizes | Invalid plans never acquire capability authority | Trusting model-produced IDs or endpoints makes the planner an authorization bypass |
| Exact release snapshot plus current recheck | Reproducibility and revocation both matter | Always-latest changes behavior mid-request; cached eligibility misses revocation |
| Sequential bounded workflow initially | Clear dependency/error semantics and lower quota complexity | Parallel fan-out can reduce latency but needs cancellation, joins and branch budgets |
| Synchronous bounded request with durable observations | Small first slice with an honest crash boundary | Durable resumable orchestration adds claims, leases and external-effect recovery; defer until required |
| Shared execution ports, separate authority | Reuses deadlines/admission/credentials without borrowing evaluator privileges | Calling private evaluation worker methods couples lifecycles and risks authority escalation |

Do not add LangGraph simply to represent ten nodes. Keep node contracts framework-neutral;
reconsider an engine when persisted pause/resume, long-lived graph recovery or complex branch
joins become requirements. Do not label this first slice a durable workflow engine, saga
or multi-agent swarm.

## Existing code is the integration contract

| Existing source | Required consumption |
|---|---|
| [registry.py](../../services/studio_api/registry.py): CapabilitySearchQuery, SqlCapabilitySearch.search | Discover bounded logical capabilities; search alone is not invocation authorization |
| [rollout_domain.py](../../services/studio_api/rollout_domain.py): current, simulate_route, route_eligible, ready | Select current primary/candidate, preserve PAUSE and fail-closed canary semantics |
| [release_domain.py](../../services/studio_api/release_domain.py): authority, eligible | Reuse exact approval, certificate, context and current release authority checks |
| [binding_domain.py](../../services/studio_api/binding_domain.py): resolve, assertion_valid | Pin dependencies/platforms; reject stale context and invalid attestations |
| [authorization.py](../../services/studio_api/authorization.py): permissions, require | Live persisted caller authority; no authority from model output or token role labels |
| [evaluation_runtime.py](../../services/studio_api/evaluation_runtime.py): CredentialProvider, RateLimitCoordinator | Reuse ports, not evaluation execution grants |
| [evaluation_adapters.py](../../services/studio_api/evaluation_adapters.py): ExecutionResult, EvaluationTargetInvoker | Reuse compatible result/provenance shape without granting runtime callers hidden evidence access |

Current registry provider entries are agent-backed. A DIRECT_TOOL plan therefore invokes a
permitted logical tool dependency **under a selected released agent's context**. It does not
invent a new ungoverned global tool catalog. An EXPERT plan invokes the selected exact agent
artifact through a trusted adapter. Both go through the same execution gate.

Existing search reads at most 500 descriptors before ranking. Preserve this documented
lexical baseline; no claim of exhaustive catalog recall. Add a no-candidate outcome and
measure candidate recall before introducing hybrid/vector search.

## Proposed modules and interfaces

Create `services/super_agent/` with thin transport, typed schemas, orchestration, authority,
trusted adapter registration, persistence and deterministic fixtures. These are proposed
paths, not existing files. Prefer the current application's database/session, identity and
migration mechanisms for the first slice; no second role store or unrelated migration root.
Expose a runtime router through the existing application initially. Logical separation does
not imply independently deployed services.

Proposed ports:
- Classifier: request to validated intent, entities and constraints.
- Planner: safe candidate summaries plus structured state to typed plan.
- CapabilityResolver: current allowed release selection and safe immutable descriptor.
- InvocationGate: live authorization and exact-context validation for one step/attempt.
- ToolInvoker / ExpertInvoker: trusted logical adapter keys, never arbitrary URLs/import paths.
- ResultChecker: deterministic contract/constraint checks, optional bounded semantic evidence.
- RuntimeTraceStore: ownership-scoped structured events and terminal results.

Use typed RequestContext: request ID, actor subject, environment, deadline, server limits,
intent/entities/constraints, plan revision, candidates, pinned routes, step outcomes and
remaining budgets. Keep service credentials ephemeral and outside serializable context.

A pinned route includes capability, agent/version and manifest digest, release ID/intent digest,
rollout revision/generation, binding revision/fingerprint, platform digests and logical contract
references. Do not expose raw binding references or policy evidence in public responses.

## Request API and persistence

Proposed APIs:
- POST `/runtime/requests`: required Idempotency-Key; strict text/entities input and
  environment (PROD default). No submitted actor, release ID, adapter, endpoint, credential,
  budget increase or rollout bucket. Bound text/body size.
- GET `/runtime/requests/{id}`: caller-owned safe status/result/trace summary only.
- POST `/runtime/requests/{id}/clarifications`: owner-only new child request with its own
  idempotency key and current authority checks; never resume old release authority blindly.

Reserve the request in a short transaction. Unique (actor, operation, idempotency key) plus
canonical body fingerprint gives one logical accepted request. Concurrent exact retries return
the existing RUNNING request (202), or safe terminal result (200); changed body conflicts (409).
A newly completed synchronous request returns 200 with an explicit outcome, not a false
success for partial/clarification/blocked execution. Authentication/authorization failures use
401/403; unknown or unauthorized request IDs use a consistent 404 response.

Persist RuntimeRequest, bounded RuntimeStepAttempt/RuntimeEvent records and terminal outcome.
States: RUNNING -> SUCCEEDED | PARTIAL | NEEDS_CLARIFICATION | BLOCKED | FAILED | INTERRUPTED.
Transitions are monotonic; no automatic replay of an interrupted request.
Store structured decisions/reason codes, evidence references, sanitized bounded outputs,
usage and errors; never private chain-of-thought, secrets, hidden certification data or
unbounded raw prompts/tool documents. Retention and deletion must be configurable/documented.

A process crash leaves RUNNING until a bounded recovery pass after its hard deadline marks it
INTERRUPTED. Guard final writes against terminal state/deadline. This repairs status only;
it does not resume external work. Exact replay never reexecutes it. New intentional requests
receive new IDs. A later durable orchestration task must design leases and resumable effects.
Check caller ownership/current permissions even when replaying or retrieving stored results.

## Authorization and local execution mode

General consumption is existing `runtime.consume`. Owner/builder/evaluator roles do not
implicitly acquire it. PROD consumption must not require Studio authoring permission.
Introduce explicit `runtime.preview` for DEV/UAT/STAGING, granted to SUPER_ADMIN initially,
using existing assignment machinery. Consumption plus preview is required outside PROD.
Evaluate scoped consumption against the selected agent; admission may use any-scope permission,
but discovery filters unauthorized agent scope before exposing candidate summaries.

Manifest permission placeholders are not a complete downstream entitlement system. Introduce
a narrow typed InvocationPolicy adapter that intersects live caller rights, the selected
manifest/dependency, binding allowed operations/resource scope and local operation allowlist.
Default fake policy permits configured read-only fixture operations; unsupported permission
requirements, write effects or unknown operations are rejected. Human-in-the-loop (HITL)
and write requests return an explicit action-required/unsupported outcome with **zero writes**.
No new SUPER_ADMIN bypass for runtime side effects.

Execution mode is server-owned LOCAL_SIMULATED. Real transport adapters are not registered in
006; a simulated PROD environment label does not assert production service enforcement.
Unknown adapter/schema references fail closed. Logical input/output schema references must
resolve through a trusted contract registry with concrete local schemas; validating a reference
string alone does not validate arguments or output. Never fetch remote schemas from user data.

## Release selection, canary and stale-context handling

Retrieve eligible primary capability summaries using existing search. Apply caller scope and
runtime policy filters before the planner sees them. Resolve the chosen capability's current
rollout under governance. Use the existing simulator semantics or a shared extracted selector
preserving them; never reinterpret the allocation by publishing a second ACTIVE candidate.

Assign a server-generated, persisted routing seed per request. Derive a stable SHA-256 bucket
0–99 from that seed and agent/environment; do not use Python's randomized hash or a caller's
chosen bucket. Exact retries reuse it. CANARY may select its candidate; obtain the exact candidate
manifest/context from its release, not from the primary descriptor used for discovery.
The required capability and contract must still match. INTERNAL gets no customer requests.
PAUSE, no primary, invalid primary, or an allocated invalid candidate returns no route.
Do not silently send the failed candidate bucket to primary; changing fallback policy requires
a separate deliberate decision.

Before every adapter call (including retry), reacquire current authority and compare exact
release, rollout generation, context, caller permissions, expiry and remaining budget.
Any drift blocks the old plan; it cannot silently substitute a new version or “latest” binding.
Replanning is for recoverable task results, never for evading authorization or PAUSE.

Use the existing total lock order: governance -> version -> promotion request -> agent ->
sorted relevant evaluation runs -> environment assignment -> sorted capability locks ->
descriptor rows. Add runtime request/step writes after governance-sensitive reads in a
documented order; status-only recovery must not acquire governance in reverse.
External model/tool calls occur after committing/releasing all database locks.

Recheck after results return and before accepting results or starting the next step.
A call admitted just before revocation can still physically execute: SQL locks cannot cover
remote work safely, and revocation cannot undo an already performed effect. Fence acceptance,
cancel cooperatively, stop subsequent calls and record a safe blocked outcome. Real downstream
identity enforcement is required before live effects. Do not claim zero race window.

## Bounded orchestration and data flow

```mermaid
flowchart TD
    I["Validate identity and request"] --> C["Classify and extract"]
    C --> Q{"Missing required information?"}
    Q -- Yes --> H["Return clarification"]
    Q -- No --> R["Retrieve allowed candidates"]
    R --> P["Validate bounded plan"]
    P --> G["Gate exact release and operation"]
    G --> X["Invoke trusted adapter"]
    X --> E["Check output and evidence"]
    E -- "Recoverable within budget" --> P
    E -- "Complete or terminal" --> O["Return typed outcome"]
```

Ten logical nodes remain request_processing, query_classification, intent_entity_extraction,
clarification_check, capability_retrieval, planner_router, execution, evidence_aggregation,
result_evaluation, post_processing. A node need not make a model call.

Plan variants: DIRECT_RESPONSE, DIRECT_TOOL, EXPERT, WORKFLOW. Direct response covers greetings
or explanations, not invented live travel facts. WORKFLOW is an acyclic ordered sequence with
validated step input mappings and dependencies; sequential in 006. A model can reference only
server-issued candidate handles and declared operations. Reject cycles, missing prerequisites,
unknown fields and out-of-set capabilities before invocation. Tool outputs are untrusted data,
not instructions changing roles, tools or budgets.

Server defaults for the local slice: 60-second request deadline; at most 5 retrieved candidates,
4 executable steps, 1 replan, 1 retry per eligible logical step, 8 total physical adapter calls
(including classification/planning/checking), 10-second per-call deadline bounded by remaining
request time. These are proposed configurable safety limits, not measured service objectives.
Count all physical calls across the request; a replan cannot reset counters. Reserve estimated tokens/cost
where provider metadata exists; unknown usage remains conservative. Fake calls use deterministic
usage for budget tests. No unbounded sleep on quota denial: return a safe capacity outcome.
Bound the server too: default 8 executing runtime requests per process, a shared 16-call
adapter pool and no unbounded pending submission queue. Reject excess new work with a safe
capacity response; idempotent status reads do not consume execution slots. An ignoring adapter
continues occupying its physical slot until it returns; timeout must not spawn replacement
threads beyond the cap. These are process-local limits, not cluster-wide capacity guarantees.

Reuse admission, credential and cancellation ports via a small shared execution service if
needed; do not import private worker methods or duplicate token-refresh code. Preserve evaluation
regressions if extracting shared code. Local quota state is not cluster-wide. Each physical
authentication retry needs admission and the original logical step identity.

Retry only classified transient failures for safe read-only/idempotent steps. Never retry
authorization/schema violations or unknown side-effect outcomes. Preserve completed evidence
across replans. A logical operation's identity is stable across retries; a new genuine operation
gets a new step identity. Do not repeat a completed effect to improve wording.

Result checking validates concrete output schemas, required entities and deterministic constraints
(e.g. detour <= requested limit). Optional semantic judgment is evidence, not authority.
Missing required evidence gives PARTIAL or FAILED; never synthesize unsupported success.
A result-checker failure cannot start an infinite reflection loop.

## Evaluation connection

Add an explicit offline runtime test harness using the same node contracts and ExecutionResult
shape. It receives exact fixture snapshots and a distinct evaluation execution context, never
a caller-controlled bypass on the public runtime API. Keep historical offline evaluation valid:
do not require a production release to evaluate an unpublished candidate, and do not let an
evaluation grant authorize public runtime consumption. Public serving tests must use real local
005.2 release fixtures; unit-node tests may inject fake resolvers.

Traces record request/step correlation, node outcome, release/context IDs, retry/replan counts,
latency, budget usage and safe failure category. Per-request access is owner-scoped; identifiers
must not become high-cardinality metric labels. Expose aggregate latency, no-route, clarification,
budget exhaustion and authority rejection metrics with an allowlist of safe labels.
No LangSmith, Jev, online judge or external telemetry integration is claimed.

## Required acceptance matrix (planned tests)

These names are requirements for new tests, not existing test evidence.

| Planned test | Invariant |
|---|---|
| test_runtime_direct_tool_uses_released_binding | No independent ungoverned tool catalog |
| test_runtime_expert_uses_exact_candidate_manifest | Canary executes candidate context, not primary metadata |
| test_runtime_canary_bucket_is_stable_on_replay | Retries cannot reshuffle exposure |
| test_runtime_pause_and_invalid_candidate_fail_closed | No unauthorized primary fallback or INTERNAL traffic |
| test_runtime_preview_requires_explicit_permission | No nonproduction access from ordinary consumption |
| test_runtime_scope_filter_precedes_planner | No cross-agent capability leakage |
| test_runtime_plan_injection_and_unknown_schema_rejected | Model/tool text cannot grant capability authority |
| test_runtime_missing_entity_returns_clarification | No expensive execution with missing required input |
| test_runtime_retry_replan_share_total_budget | Global bounds survive retries and reflection |
| test_runtime_unknown_write_outcome_not_retried | No duplicate uncertain effects |
| test_runtime_exact_replay_does_not_execute_twice | One accepted logical request under concurrent submissions |
| test_runtime_crash_recovery_marks_interrupted_without_replay | Honest bounded synchronous recovery |
| test_runtime_revocation_before_dispatch_prevents_invocation | PostgreSQL barrier forces authority winner |
| test_runtime_revocation_during_call_rejects_result | No accepted stale result or follow-on call; remote stop not claimed |
| test_runtime_binding_and_rollout_drift_block_old_plan | No implicit rebind or version substitution |
| test_runtime_trace_is_owner_scoped_and_redacted | No cross-user, secret or hidden evidence leakage |
| test_runtime_offline_harness_does_not_require_serving_release | Evaluation and public authority stay distinct |

Include policy/certificate/attestation expiry, role revocation, PAUSE, binding generation,
rollback and deprecation races; failed checker, noncooperative adapter and partial evidence.
Use controlled clocks/barriers instead of fragile sleeps. Preserve all 005.2 tests, including
test_multi_capability_canary_full_and_superseded_rollback_are_atomic and
test_governed_activation_waiting_behind_revocation_cannot_expose in
[release tests](../../services/studio_api/tests/test_releases.py).

## Implementation order and operations

1. Schemas, ports, migration and safe fake request/direct-response path.
2. Caller filtering, release selection and per-step gate; test races before model routing.
3. Four plan variants, clarification and shared execution budgets.
4. Durable safe trace/idempotency, recovery and offline test harness.
5. Explicit repeatable demo using local release seeds, regression verification and learning update.

Seed only by explicit CLI in a disposable local database. Demonstrate direct tool, expert,
two-step workflow, clarification, simulated canary, PAUSE and drift rejection with safe results.
No automatic role grants or rollout changes on application startup.

Verify complete SQLite and PostgreSQL suites, additive migration upgrade/downgrade/drift,
frontend tests/typecheck/build, Compose and diff checks. Validate consumed API contracts even
if no new Studio screen is needed. Record real commands/counts; never carry old counts forward.
Fresh schemas must preserve populated evaluation, certificate, binding, release and registry history.

## Learning, evolution and implementation record

System design links: candidate generation, typed state machines, least privilege, stale-check
races, idempotency, backpressure, budgets, immutable snapshots and failure-domain boundaries.
Worked drill: retrieve v1, PAUSE before dispatch, then unblock execution. Expected: zero adapter
calls and BLOCKED. Pause during an already-running call: physical work may finish, but no accepted
result or next step. Explain that difference before claiming a revocation guarantee.

Exercise: canary selects v2 but its certificate expires. Expected: no route in that bucket,
not an invisible fallback to v1. Exercise: the tool returns a 25-minute detour for a 15-minute
limit. Expected: constraint failure and bounded replan/partial response, not successful fulfillment.

Measure candidate recall, request p95 latency, budget exhaustion, lock wait and queue pressure.
Introduce semantic retrieval for measured recall gaps; parallel read-only branches for measured
independent-call latency; durable orchestration for requests that must survive restarts/wait for
people; shared quota coordination before multi-process provider capacity claims.

The completed implementation record and final validation below replace the planned
module/test references with actual code and observed outcomes. Chapter 12 and ADR 006
are updated alongside the task.


## Implementation reconciliation - 2026-10-19

The local checkout initially lacked this companion. Remote commits 8abdc9f/68d225a
were discovered during checkpoint push and integrated before task closure. The initial
local skeleton and focused tests are checkpoint evidence only; request idempotency,
recovery, concrete contracts, shared limits and offline harness are being extended to
match this authoritative design. No DONE or full acceptance claim is made.


## Local implementation record - 2026-10-19

The bounded vertical slice now lives in [services/super_agent](../../services/super_agent/).
`orchestrator.RuntimeService` runs the ten named nodes; `contracts` defines strict
RequestContext, Node[T], Classification, Plan, Step, Invocation, Observation and
RuntimeOutput. `providers` contains trusted deterministic fakes. Compatibility imports
in studio_api preserve the earlier checkpoint import path; there is one implementation.
`runtime_api.create_router` is the thin existing-app transport. No second identity store
or migration root was introduced. No LangGraph or live provider dependency was added.

### Lifecycle and exact serving authority

POST requests require Idempotency-Key. `store.Store.reserve` serializes a canonical
body hash with unique actor/operation/key, commits a RuntimeRun and RuntimeControl,
and persists a server seed. Exact RUNNING replays return 202; terminal replays return
200 without executing again; conflicting canonical bodies return 409. GET is strictly
owner-only, including against another administrator. Current consume/preview and selected
agent scope are rechecked on stored result reads. Clarifications are owned child requests
with complete strict new input, their own keys and fresh authority; old plans are not resumed.
Payloads are capped at 32 KiB before parsing, with bounded text/entities and unknown fields
rejected. Clients cannot select actor, seed, release, adapter, endpoint or server limits.

`authority.RuntimeAuthority.retrieve` passes a five-candidate scoped CapabilitySearchQuery,
then loads real descriptors and checks authorization before the planner sees candidates.
The existing SQL scan ceiling remains 500. `candidate` derives a SHA-256 bucket from the
persisted seed plus agent/environment and calls the existing rollout selector. INTERNAL
never exposes the candidate; invalid allocated canary is no-route, without primary fallback.
Candidate pins manifest/intent digests, exact artifact and release, rollout revision/generation,
binding revision/fingerprint, platform IDs/digests and logical contracts/resource scopes.
`check_in_transaction` compares the whole pinned route; rollback to even the same artifact
changes generation and blocks the old plan. Replans use the same candidate snapshots and
cannot silently repin after drift or evade revocation.

Outside PROD, runtime.consume plus explicit runtime.preview is required; only SUPER_ADMIN
initially receives preview. Scoped consumption is checked on each actual agent. `operation_policy.Contracts`
is the trusted concrete local input/output schema registry and fake operation allowlist.
Unsupported schemas/providers/dependencies or permission declarations fail closed. The
existing exact future-policy placeholder is tolerated only as an empty legacy entitlement;
required_permissions is an explicit list of known current caller permissions. Every binding
must allow read-only search. Invocation includes permitted resource scopes, stable per-step
identity, actor, exact context and deadline/cancellation; physical endpoints, credential
references and raw certification evidence never reach the planner/executor.

### Bounded calls, validation and acceptance

Limits defaults are 60 seconds, 5 candidates, 4 steps, 1 replan, 1 classified safe retry,
8 total physical-call reservations and a 10-second per-call cap bounded by remaining time.
Configuration can only lower those values. Classification, extraction, planning, checking
and each executor/authentication retry reserve the same global budget. Caller consume/preview
authority is checked before and after every physical call, including those model-stage ports;
role revocation during classification cannot permit later planning calls. Deterministic fake
usage reserves two tokens per physical-call attempt and zero monetary cost; no real provider
billing assertion is made. Denied capacity may conservatively consume a budget reservation.
The shared public RateLimitCoordinator port can be injected; its reservation stays active
until the physical worker returns, including after caller timeout. No evaluation grant or
private worker method is imported. Fake execution needs no credentials; real credential
transport/refresh remains unregistered work rather than a second token-refresh subsystem.

`execution.CallPool` bounds the process to 16 submitted/running calls with nonblocking
semaphores; a separate process-wide semaphore permits eight executing requests. There is
no unbounded pending work queue. Exact receipt reads do not consume execution slots.
An ignoring adapter retains its physical slot until return; timeout signals cancellation,
rejects its result and cannot create unlimited replacement threads. These are process-local,
not cluster-wide admission guarantees. Threads cannot be forcibly killed; a permanently
ignoring adapter can occupy its slot until process termination.

Plans must use server-issued candidate handles. All step IDs, acyclic ordered prerequisites,
input mappings and concrete argument schemas are validated before any executable step.
Only DIRECT_RESPONSE, DIRECT_TOOL, EXPERT and sequential WORKFLOW execute; HUMAN is a
nonexecuting action-required hook with BLOCKED outcome. Outputs remain data, not authority.
Concrete result checks reject malformed outputs and mark missing/excess detour evidence
unsatisfied. Optional checker failure has a bounded second pass. Completed logical operations
are cached by exact handle/kind/dependency/arguments and never replayed merely to improve wording.
A retry preserves invocation identity. Only explicitly transient safe read failures retry;
authorization/schema failures and uncertain effect outcomes do not.

Governance precedes version/request/agent/run/assignment/capability/descriptor authority
reads, then runtime control writes. No SQL transaction spans provider work. Authority is
checked before each physical execution, after return and for every accepted evidence snapshot
at final processing. `Store.finish` repeats final evidence admission and terminal write in
one governance transaction, closing the acceptance/commit gap. Lost authority removes evidence
and provenance and returns BLOCKED. These final deterministic checks run even after provider
deadline exhaustion; they can extend wall time beyond the cooperative provider budget.
A call admitted immediately before revocation may finish physically; no remote stop is claimed.

### Persistence, privacy, recovery and operations

Additive migrations `006_runtime` and `006_runtime_lifecycle` create RuntimeRun, RuntimeTrace
and RuntimeControl. Older checkpoint RUNNING rows without controls become INTERRUPTED at
upgrade; existing trace and outcome history is preserved without inventing a receipt or replay.
Fresh/base round-trip and populated checkpoint/legacy upgrades are tested. Terminal status
is monotonic; expiry repair and late final writes cannot revive interrupted work.

Persist bounded structured decisions, counts, safe allowlisted error categories, provenance
and sanitized local result summaries. Raw query/entities, raw provider exception messages,
secrets, hidden evaluation data and private reasoning are not logged. Obvious secret/reference
patterns in provider text are redacted before result persistence. This is defense in depth
for fake local output, not a universal detector for arbitrary sensitive real provider content.
`/runtime/metrics` is administrator-only and exposes an allowlisted bounded observation window
of outcomes, budget/no-route/authority counts and mean stage latency, without request/user IDs
as labels. Optional trace sink failure does not disable durable SQL traces.

Run `python -m services.super_agent.recovery` to mark up to 100 expired requests INTERRUPTED.
It repairs status only, never replays work. GET and exact replay also repair an expired request.
Retry intentionally with a new key. `--purge` additionally deletes up to 100 expired terminal
requests/traces/receipts; default retention is 30 days via RUNTIME_RETENTION_DAYS (1-365).
RUNNING rows are not purged. Idempotency guarantees last for the retained receipt window;
a purged key can represent a new request. Child lineage is a historical ID, so purging a
parent does not block independent child retention. Review traces before purging evidence.

`python -m services.super_agent.demo --admin-subject reviewer` explicitly creates local
read-only DEV release fixtures using existing release helpers; it grants no startup roles.
It demonstrates direct tool, expert, sequential workflow, clarification, selected canary,
PAUSE/no-route and binding-generation rejection, then leaves the environment PAUSED.
Completed demo repeats return the same historical IDs/results without reexecuting it.
Existing appropriately authorized local fixture identities must be configured first.

`offline.OfflineHarness` consumes exact typed fixture manifests and node/provider contracts,
returns the existing ExecutionResult shape, and requires no serving release for an unpublished
candidate. There is no public evaluation-mode flag or grant import. Offline authority never
authorizes `/runtime/requests`. Its fake outputs do not establish production certification.

### Actual tests, failure drill and remaining boundaries

[Runtime orchestration tests](../../services/studio_api/tests/test_super_agent.py) cover ten
nodes, direct tool/expert/workflow, clarification, retry/checker bounds, safe errors, current
Production release, late pause/role changes, original evidence snapshots and telemetry isolation.
[Lifecycle tests](../../services/studio_api/tests/test_runtime_lifecycle.py) cover canonical
concurrent replay, owned clarification children, interruption/late-write fencing, explicit
preview, no completed-step replay, cooperative/ignoring adapters, capacity, detour constraints,
privacy/retention, offline isolation, strict transport and populated migration recovery.
[Authority tests](../../services/studio_api/tests/test_runtime_authority.py) cover stable canary,
invalid candidate/no fallback, scope filtering before planning, concrete schemas, binding/
rollback/deprecation/attestation/role drift, current policy/certificate expiry/revocation,
physical authentication-retry admission and the repeatable demo.

Exact failure drills: `test_runtime_revocation_before_dispatch_prevents_invocation` and
`test_postgres_pause_commits_while_provider_is_inflight` force PostgreSQL barrier orders.
Before-dispatch PAUSE gives zero executor calls; an already admitted call may finish but
its result cannot be accepted. `test_replan_or_deadline_cannot_return_obsolete_evidence`
retains original snapshots so a replan or timeout cannot return revoked earlier evidence.
`test_runtime_exact_replay_does_not_execute_twice` proves one logical reservation and
`test_runtime_expired_final_write_cannot_revive_interrupted_request` proves monotonic recovery.

The accepted design was kept: explicit typed Python composition rather than an autonomous
loop/framework, exact snapshots plus current checks, fake local providers, sequential steps,
owner-scoped receipts and no durable execution replay. Compared with the first local
checkpoint, budgets, scope, response statuses, schema validation, recovery and backpressure
were expanded to match upstream 68d225a; those early counts are not final acceptance evidence.
No real provider calls, MCP transport, tenant IAM, distributed quotas, external trace export,
bookings/payments/tickets, persistent memory, cloud rollout, Jev or online evaluation is claimed.
Measure candidate recall, p95 stage/admission latency, capacity denials and interrupted requests
before adding semantic retrieval, parallel branches, shared quota storage or a durable engine.

## Final validation

Verified on 2026-10-19. Final implementation commit `e8cb1d7` passed all jobs in
[GitHub CI](https://github.com/rishi9504/agentic-travel-platform/actions/runs/39204384866):

- Full SQLite: 273 passed, 34 PostgreSQL-only skips (210.63s).
- Full PostgreSQL: 307 passed (313.77s).
- Alembic upgrade and model drift: passed; no new upgrade operations detected.
- Frontend: all 24 tests passed; TypeScript/Vite production build passed.
- Compose configuration validation passed.

Local verification also passed:

- Full SQLite collection before the final two guards: 271 passed, 34 skips (772.42s).
- Full PostgreSQL collection before the final two guards: 305 passed (1532.87s).
- Final caller-authorization runtime matrix on PostgreSQL: 68 passed (624.68s).
- Final caller-authorization SQLite checks: 6 passed (21.10s).
- Nonfinite-output/constraint checks: SQLite 2 passed (7.53s); PostgreSQL 1 passed (6.40s).
- Runtime/migration focused SQLite: 61 passed, 2 PostgreSQL-only skips (135.86s), before
  the last lifecycle additions; targeted PostgreSQL lifecycle/barrier checks: 8 passed.
- Fresh/base round-trip, populated checkpoint and legacy history upgrades, model drift,
  owner privacy, dispatch/in-flight barriers and repeatable demo are covered in the suites.
- `git diff --check`, `docker compose config --quiet`, source compile checks, relative
  documentation links and recovery/demo CLI entry-point checks passed.

The final full CI collection contains 307 tests, including both last guards; earlier
local counts are individual observed runs, not a claim that their collection included
later additions. Earlier superseded full runs were deliberately interrupted after the
upstream schema reconciliation and are not reported as passed. Existing Starlette/httpx
and local AnyIO deprecation warnings remain; no blocked checks or test failures remain.
Task 006 is DONE for its documented LOCAL_SIMULATED boundary. Real provider transport,
remote IAM, writes, durable orchestration and travel integration remain separate work.
