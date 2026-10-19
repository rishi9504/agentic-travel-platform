# Task 006 - Super Agent runtime

Status: IN PROGRESS - 2026-10-19. Companion: [prompt](../../codex/006-super-agent-runtime.md).

## Design before implementation

Use a typed RequestContext and ten explicit nodes, with injectable classification,
extraction, planning, execution, evaluation and trace interfaces. Deterministic local
providers demonstrate direct response, direct read-only dependency, specialist and
sequential workflow choices. No hard-coded agent catalog: bounded registry search
provides approved candidates. Fake execution is explicitly LOCAL_SIMULATED.

PROD is the default and only environment for runtime-only callers. Non-production
requires runtime.consume plus scoped registry.read for each provider. Retrieve via
CapabilitySearch, then independently validate every result against SQL release authority
so an injected retriever cannot grant permissions. Resolve current primary/candidate
using a stable request bucket and rollout.simulate_route. Recheck rollout, current
certificate/policy/evidence/binding authority, health and caller permission immediately
before each invocation and before accepting its result. Invocation envelope pins exact
release, version, context fingerprint/revision, logical dependency, identity and deadline.
Governance precedes existing version/request/agent/run locks. Never hold SQL locks
across provider work. Revocation after admission cannot cancel remote effects: this
skeleton admits only read-only contexts and fake adapters. Remote destination enforcement
and credential resolution remain future work.

Budgets: at most 20 retrieved candidates, 3 sequential plan steps, 2 attempts per step,
1 replan, 2 evaluation passes and a 30-second cooperative deadline. A provider must
honor its envelope; Python cannot forcibly stop an arbitrary synchronous adapter.
No automatic retry of writes, booking/payment or human actions. HITL and ticketing are
protocol hooks only. Validate all provider outputs and step targets; reject invented
IDs, unsupported operations or capability permission requirements. Manifest permissions
must use an explicit supported required_permissions list (legacy placeholder tolerated);
unknown declarations fail closed. No raw physical references reach providers.

Persist structured run outcome and append-only node observations, safe error codes,
plan kind and exact release provenance. Do not persist raw prompts/entities, provider
outputs, credentials or private reasoning. The response carries bounded simulated evidence;
trace detail is visible only to the requester or platform administrator with current
runtime permission. A process crash leaves RUNNING, not a false success; durable replay
is deferred because this synchronous skeleton performs no external writes.

Routing plus bounded sequential planning is chosen over an autonomous agent loop.
Explicit budgets make failure understandable and protect latency/cost. A durable graph
engine becomes preferable when requests must survive restarts or wait for humans;
measure completion latency, retries and interrupted requests first. Parallel fan-out,
memory, real MCP/LLM agents, online evaluation and travel UI remain deferred.

## Post-implementation record

The local skeleton is implemented; complete regressions are running. Source:
[runtime_contracts.py](../../services/studio_api/runtime_contracts.py),
[runtime_authority.py](../../services/studio_api/runtime_authority.py),
[super_agent.py](../../services/studio_api/super_agent.py), and
[runtime_api.py](../../services/studio_api/runtime_api.py).

### Request and transaction boundaries

POST `/runtime/requests` accepts only query, environment and bounded string entities.
`RuntimeService.run` validates caller runtime.consume under governance, commits a
RuntimeRun, then executes the ten named nodes. `node` validates elapsed cooperative
budgets and commits a RuntimeTrace for each completed or failed stage. Optional trace
sink failure cannot break the SQL trace. GET `/runtime/requests/{id}` requires current
runtime permission and either the requester identity or platform administration.
No list endpoint exposes other callers. A response is typed RuntimeOutput and always
marks LOCAL_SIMULATED assurance. There is no conversation store or chain-of-thought log.

`RuntimeAuthority.retrieve` calls the existing CapabilitySearch interface with a bounded
query (20 candidates, SQL's existing 500-row scan ceiling). It ignores retriever claims
of authority and loads each descriptor from SQL. Current bundle eligibility, health,
caller scope, rollout bucket, manifest permission declarations and every binding's
read-only search scope are checked. Runtime-only callers cannot select DEV/UAT/STAGING;
privileged non-production inspection requires registry.read for the selected agent.
Capabilities with unsupported permission declarations fail closed. Legacy empty
permissions and the existing exact future-policy placeholder imply no extra permission;
required_permissions is an explicit list of known permissions checked against caller
roles. This is a local admission policy, not tenant-aware downstream IAM.

`RuntimeAuthority.candidate` resolves `rollout.simulate_route` with the request's stable
bucket. A selected canary uses its own exact version/release/binding context rather than
the primary descriptor's artifact. `check` compares the whole Candidate snapshot before
and after invocation. `Invocation` pins stable per-step identity (same identity for a
retry), actor, exact release/version/revision/fingerprint, logical dependency, read-only
operation, deadline and bounded prior summaries. No endpoint, secret or binding document
is passed to adapters. Expert invocation is a fake focused read, not an autonomous agent
with inherited arbitrary tools. Simple requests bypass an expert via the selected
manifest's logical tool dependency; direct tools never bypass release admission.

### Budgets and result authority

The engine has at most two plans and two evaluation passes. Each plan has up to three
sequential steps and two attempts per step; the physical invocation ceiling is twelve.
Failure excludes a capability before the single replan. Direct responses are allowed
only for GENERAL classification; a planner cannot invent a target or arbitrary tool.
Required classifier entities produce early clarification; manifest-specific entities
are checked again before execution. Workflow steps receive prior structured evidence.
There is no parallel fan-out or durable human waiting. Human/ticket requests return an
explicit HUMAN_REQUIRED result and call neither protocol hook.

Every accepted evidence item retains its original Candidate admission snapshot even
across a replan. Final deterministic post-processing revalidates all such snapshots,
even if the provider deadline is exhausted. If authority was lost, evidence and
provenance are removed and the response fails. A deadline does not waive authorization.
This final SQL safety check may extend response latency beyond the 30-second cooperative
provider budget; no hard end-to-end timeout or forced thread termination is claimed.
Policy can still change after the final SQL commit; a real destination needs live
admission/revocation enforcement. This skeleton performs no remote side effects.

### Persistence, crash recovery and migration

Migration `006_runtime` adds runtime_runs and runtime_traces without altering existing
release authority. Run outcomes persist plan mode, counts, safe allowlisted error codes,
provenance and simulation assurance. Trace rows persist stage, elapsed time, status and
safe code. Query, entities, raw output, summaries and private reasoning are not stored.
API error messages cannot include arbitrary adapter exception text. A malformed or
failing provider returns structured failure with the failing stage. Earlier successful,
still-authorized evidence may be returned as PARTIAL; it is not silently labeled success.

This is synchronous request execution. A process crash can leave a run RUNNING and
without a terminal observation. Inspect its durable trace; retry as a new read-only
request. No worker claims/replays runtime runs, and no idempotent write recovery is
implied. A future durable orchestrator must add leases, delivery, cancellation and
human-wait state before supporting external writes. Existing evaluation workers keep
their separate grants/admission/fencing; the runtime never gains promotion authority.

### Enforcing tests and worked failure

Tests: [test_super_agent.py](../../services/studio_api/tests/test_super_agent.py).
`test_simple_request_uses_direct_tool_and_all_ten_nodes` checks stage order and minimal
persistence. `test_multi_step_execution_passes_structured_prior_evidence` checks dependent
handoff. `test_executor_failure_retries_and_replans_are_bounded_and_traced` and
`test_evaluator_failure_is_bounded` check stop budgets. `test_runtime_canary_uses_selected_exact_candidate_and_pause_blocks`
checks the release contract. `test_production_consumer_uses_only_current_bound_release`
uses actual BOUND policy/evaluation/certificate/context fixtures, then revokes policy.
`test_manifest_permission_is_filtered_before_planning` and
`test_write_capability_requires_future_human_workflow_and_cannot_execute` check policy.
`test_injected_search_cannot_bypass_environment_or_local_authority` checks the retrieval
trust boundary. `test_runtime_api_permissions_privacy_and_strict_input` checks the API.
`test_postgres_pause_commits_while_provider_is_inflight` forces an actual concurrent
withdrawal; `test_replan_or_deadline_cannot_return_obsolete_evidence` checks the final
safety boundary after both replan and timeout. Migration tests retain base round-trip,
legacy ownership/decisions/audits and model drift on both engines.

Worked failure: maps read succeeds, but evaluation rejects the result and the operator
pauses its release. Replan has no route. Returning the old evidence as PARTIAL would
leak a result after authority was lost. The final snapshot check instead removes it,
returns FAILED, and records post_processing/RUNTIME_RESULT_AUTHORITY_LOST. Exercise:
repeat the pause while the fake provider is blocked. Expected: pause commits without
waiting for the provider; its late result is rejected and no evidence is returned.
The PostgreSQL barrier test enforces this, proving SQL locks do not span adapter work.

### Alternatives, deviations and evolution

Explicit routing and sequential composition keep this skeleton understandable and
bounded. A free-running supervisor would add calls without a defensible termination
rule. Fake lexical classification is deliberately replaceable and not a claim of
semantic travel quality. Measure routing recall, outcome quality, p95 latency and
retry rate on labeled requests before choosing a real classifier/planner or embeddings.
The existing registry scan ceiling may reduce recall; measure missed candidates before
changing its index/retrieval strategy. Memory and parallel agents have not been added.

Destination credential resolution, per-provider distributed quota admission, schema
registries for real tool arguments, remote IAM, signed deployment trust, actual MCP/LLM
providers and external tracing export remain future integrations. The present envelope
and policy gates do not replace them. A durable graph engine/outbox is justified when
requests must survive process restarts or await human decisions; measure interrupted
RUNNING requests and end-to-end latency first. Bookings/payments, travel UI, Jev and
online evaluation remain outside this task.

## Validation

Initial runtime/migration checks: SQLite 21 passed; PostgreSQL 21 passed. Final initial
runtime/OpenAPI additions: SQLite 25 passed. Full-suite and final hardening results
are pending; these checkpoint counts do not establish task closure.
