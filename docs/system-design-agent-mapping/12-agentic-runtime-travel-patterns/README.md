# Decision 12 — Choose Agentic Patterns by the Work They Solve

**Status:** Task 006 local bounded runtime implemented; final regressions passed. Real provider/travel integration remains future work. This chapter preserves the project design-pattern discussion; it does
not claim to summarize or validate every chapter of the referenced book.

## Begin with one trip request

"Find a quiet stop along my route with a detour under 15 minutes." A deterministic route
service can calculate the route and candidate detours. A model may help interpret
"quiet" and explain options. Turning the detour calculation into another autonomous agent
would add uncertain behavior to an exact calculation.

The planned Super Agent holds structured request state, retrieves authorized capabilities
and chooses the simplest sufficient path: direct response, tool, specialist or workflow.

| Pattern | Project use and benefit | Cost / when to avoid |
|---|---|---|
| Routing | Select an allowed capability from a small candidate set | Misrouting; retrieval recall limits the planner |
| Planning | Decompose a request whose next action depends on results | Extra calls and fragile plans; fixed flows suit known sequences |
| Tool use | Invoke route/search operations with typed inputs | Validate output, identity, timeout and side effects |
| Specialist agents | Give genuinely distinct subtasks focused context/tools | Coordination and handoff loss; not every API needs an agent |
| Parallelization | Independent hotel/route lookups can overlap | Quota contention and partial failure; dependent steps cannot overlap safely |
| Bounded reflection | Check whether a result satisfies constraints and revise | Latency/cost and repeated mistakes; define a stop budget |
| Human-in-the-loop | Explicit approval for an action requiring human authority | Durable waiting, expiry and changed context; an interface hook is not a complete system |
| Retrieval-Augmented Generation (RAG) | Supply relevant travel knowledge with provenance | Retrieval freshness/authorization and unsupported synthesis |
| Memory | Retain consented session/trip preferences with scope and expiry | Stale or cross-user context; prefer explicit trip state when enough |
| Guardrails and evaluation | Validate arguments, permissions and outcomes | Imperfect semantic checks; deterministic policy remains authoritative |

Model Context Protocol (MCP) supplies an integration boundary; it does not by itself
provide planner correctness, downstream permissions or safety. Trace structured decisions,
tool arguments/results and provenance; do not require private model reasoning traces.

## A bounded runtime flow

1. Parse the request and capture constraints.
2. Ask clarification if destination/route or a required entity is missing.
3. Retrieve candidates through environment/authorization constraints.
4. Select tool, expert or a bounded plan.
5. Execute with a deadline, invocation identity and per-provider admission.
6. Aggregate evidence and check constraints; revise only within the budget.
7. Return supported recommendations or an explicit partial/failure response.

A supervisor can simplify coordination but become a latency bottleneck and a central failure
point. Independent branches can run concurrently; prerequisite results cannot. Preserve
typed state and partial results instead of asking each agent to reinterpret a long chat.

## Travel event flow: why GPS should not call the model

Global Positioning System (GPS) updates can arrive much more frequently than meaningful
recommendation changes. Use deterministic state reduction, route progress thresholds,
deduplication and hysteresis to avoid repeated recommendations around a boundary. Refresh
candidate points of interest when the route window changes; reason when new candidates
or user constraints justify it.

For example, an unchanged location jitter must not launch ten discovery calls. A significant
route deviation invalidates the prior route window. A "shown recommendation" identity stops
the same stop being repeatedly offered. Numeric distance/time thresholds are future
configuration to measure, not existing product guarantees.

## Judge optimization belongs to an experiment

Deterministic checks handle exact schema/tool constraints. A bounded classifier/decision
model such as the discussed Jev candidate could supply semantic evidence; a larger judge
could handle uncertain cases. The adapter exists as a design seam, but no real Jev
integration or vendor benchmark is verified here.

A cascade needs labeled calibration data and a held-out test split. Tune thresholds only
on the calibration split; report false negatives/positives, escalation rate, latency and
total cost on held-out data. Confidently wrong decisions and correlated judges can defeat
a cascade. Include agent generation, retries and escalation cost in the comparison.

## Exercises and implementation handoff

Read [runtime architecture](../../architecture/02-super-agent.md),
[travel architecture](../../architecture/03-travel-experience.md) and
[Task 006](../../../codex/006-super-agent-runtime.md). The implemented runtime links and tests are below.

For the route-stop request, decide which steps are exact computations and which benefit
from semantic reasoning. Then remove the model entirely: which useful behavior survives?
Expected: route progress, detour filtering, authorization, deduplication and typed tool calls.

Inject unavailable Maps data and define a useful partial response. Inject a successful
tool response violating the detour limit and explain why transport success is insufficient.
The implementation and bounded failure exercises below connect these patterns to code.

## Task 006 decisions and local implementation

Read [the companion design](../../design/006-super-agent-runtime.md) and
[ADR 006](../../adrs/006-bounded-release-aware-runtime.md). These describe the local implementation and its remaining guarantee boundaries.

The first slice selects routing, typed tool use, exact expert invocation and bounded sequential
planning. It defers parallel swarms, durable human waits and personal memory. A plain Python state
machine makes budget and authorization transitions inspectable; a framework remains an option
when persistent joins or human waits justify it. See the design for the concrete server limits.

System-design lesson: immutable identity and live authority solve different problems. Pinning v1
explains what executed; checking release eligibility again prevents a stale plan from invoking it
after PAUSE. Neither implies that a remote effect already underway can be undone.
Canary selection must read rollout authority; the candidate is not another ACTIVE descriptor.

Exercise: a planner emits a tool that was not retrieved, or an endpoint inside tool output.
Expected: schema/capability validation rejects it before any call. Prompt text cannot mint authority.
Exercise: retry a request whose process died during a call. Expected: return existing status,
eventually INTERRUPTED; no automatic effect replay. Durable recovery is a later design decision.

Existing implementation anchors to inspect are current/simulate_route in
[rollout_domain.py](../../../services/studio_api/rollout_domain.py), authority/eligible in
[release_domain.py](../../../services/studio_api/release_domain.py), and search in
[registry.py](../../../services/studio_api/registry.py).
Existing regression: test_multi_capability_canary_full_and_superseded_rollback_are_atomic in
[release tests](../../../services/studio_api/tests/test_releases.py).
Actual runtime tests and observed results are linked in the implementation section below.


## Walk through the implemented request

`RuntimeService.run` in [orchestrator.py](../../../services/super_agent/orchestrator.py)
reserves a canonical request receipt, runs ten named typed/traced nodes, and commits a
monotonic outcome. `RequestContext`, Node[T], Classification, Plan, Invocation and
RuntimeOutput are in [contracts.py](../../../services/super_agent/contracts.py).
`providers.py` implements deterministic fakes behind classifier, extractor, planner,
executor and evaluator protocols. A node is an explicit state transition, not a requirement
for a separate LLM call. The runtime result remains LOCAL_SIMULATED.

"Calculate distance" uses a direct read-only dependency under a released agent, while
"Find a quiet stop" chooses a registry expert. "Find a stop then explain it" passes
validated structured prior evidence to the next sequential step. Missing route asks
clarification. The owner can submit a child request, which rechecks current authority;
it never resumes a stale plan blindly. Four executable plan variants plus a nonexecuting
human-action hook avoid turning every step into an autonomous agent.

The server bounds candidates to five, steps to four, plans to two, retries to one safe
retry per logical step, all physical-call reservations to eight, provider call duration
to ten seconds and request work to sixty seconds. Completed operations are cached and
not replayed to improve wording. Every classifier/planner/checker/executor call shares
the same budget. Explicit limits cost occasional partial/failure responses, but make
latency and failure explainable. `test_runtime_retry_replan_share_total_budget` and
`test_runtime_completed_steps_are_not_replayed_to_improve_result` enforce that boundary.

## Discovery, admission and the failure window

`RuntimeAuthority` in [authority.py](../../../services/super_agent/authority.py) scopes
registry discovery before planning and resolves the current primary/candidate using the
persisted server seed. Each candidate pins exact manifest/intent, rollout generation,
binding revision/fingerprint, platform digests and permitted resources. A planner can
only refer to issued handles. `operation_policy.Contracts` validates concrete local
schemas, typed argument mappings and read-only search scope. Unknown schema, operation,
permission or adapter cannot become authority by appearing in a tool's text.

Worked failure: retrieve v1, block planning, then PAUSE. The PostgreSQL barrier in
`test_runtime_revocation_before_dispatch_prevents_invocation` proves zero executor calls.
Now PAUSE during an admitted call: physical work may finish, but its result and next
step are rejected. `test_postgres_pause_commits_while_provider_is_inflight` proves that
SQL locks do not span adapter execution. Pinning explains what was selected; live
checks explain whether it may still execute. Neither can undo a remote effect.

Exercise: accept one read, reject its evaluation, then revoke its release before replan.
Expected: final checks against original admitted snapshots remove obsolete evidence,
even after the provider deadline expires. `test_replan_or_deadline_cannot_return_obsolete_evidence`
enforces this. `Store.finish` repeats admission and terminal persistence in one governance
transaction; status-only recovery cannot revive the request or replay its work.

## Backpressure, observability and evolution

`execution.CallPool` retains a slot while an ignoring adapter remains active, even after
caller timeout. Sixteen call slots and eight request slots bound this process; there is
no unbounded queue. The public RateLimitCoordinator port is reusable without borrowing
evaluation execution grants. Cancellation is cooperative, not forced thread termination.
`test_runtime_ignoring_or_cooperative_adapter_cannot_overflow_pool` tests both behaviors.

RuntimeRun/RuntimeTrace/RuntimeControl preserve bounded outcomes, usage, provenance and
safe stage codes. Owner-only reads and low-cardinality administrator aggregates avoid
turning trace IDs into metric labels. Query/entities, credentials, private reasoning and
hidden evaluation evidence are not logged. Output text is bounded and sensitive patterns
are redacted. A process crash becomes INTERRUPTED after its deadline; recovery never
replays adapters. Explicit retention/purge also bounds the idempotency receipt window.

Exercise: return a 25-minute detour under a 15-minute limit. Expected: unsatisfied evidence
and bounded PARTIAL, rather than success based only on transport status. Run
`test_runtime_result_constraint_rejects_excess_detour`. Then use
`offline.OfflineHarness` to evaluate a typed unpublished snapshot: it returns ExecutionResult
without a serving release, but cannot authorize any public runtime request.

Routing, typed tool use, exact specialist invocation and bounded sequential composition
are implemented. Durable human waits, parallel swarms, memory, real MCP/LLM transports,
remote IAM and online evaluation remain deferred. Measure labeled routing recall, p95
stage/admission latency, capacity denials and interrupted requests before adding semantic
retrieval, parallel branches, shared quota storage or a durable graph engine. Actual test
paths and final observed checks are in the [implementation record](../../design/006-super-agent-runtime.md#local-implementation-record---2026-10-19).


## Observed verification - 2026-10-19

Final implementation CI passed 307 PostgreSQL tests, 273 SQLite tests with 34 PostgreSQL-only
skips, all 24 frontend tests, production build, migration upgrade/drift and Compose checks.
Local full suites passed 305 PostgreSQL and 271 SQLite / 34 skips before the last two guards;
final runtime hardening passed additional focused checks on both engines. See
[exact counts and scope](../../design/006-super-agent-runtime.md#final-validation).
These prove deterministic local behavior and authority boundaries, not real cloud traffic.

## Observing runtime execution from the browser (006.1 checkpoint)

A lost POST response is ambiguous: the server may have completed the request. A
fresh key could repeat physical work. `components/useIntent.ts::useIntent` retains
the exact cloned input/key in memory; intentional retry reads the canonical receipt.
Unlike localStorage, this does not persist query text across identities or refresh.
The operating cost is re-entry after reload. Durable encrypted drafts would become
preferable only if measured abandoned clarification/recovery sessions exceed 5%.

The request is synchronous until its response supplies an ID. Runtime.tsx shows
submitting/processing, then polls only RUNNING detail every two seconds, stops on
terminal or read errors, and renders actual ordered trace events. An absent node
means not observed, not skipped. This avoids a second frontend orchestration model.
Streaming is deferred until observed polling load or p95 observation delay exceeds
the two-second UI target enough to justify protocol and reconnect complexity.

`services/studio_api/runtime_views.py::history/detail` authorize under the same
governance transaction as safe projection. `Store.read_in_transaction` keeps owner
isolation and current selected-agent permissions. Administrator status cannot read
someone else's request. The new history index bounds the owner scan; an empty
authorized page can still have next_offset because revoked rows are omitted.

Failure drill: submit Hello, lose the response, switch identity, then let the old
response arrive. The remounted identity boundary ignores completion and clears drafts.
Tests `runtime.test.tsx` ("retains exact key and body", "discards late submit
completion") and `test_runtime_workspace.py::test_owner_history_detail_pagination_and_current_permissions`
exercise these boundaries. Exercise: should logout cancel the server? Answer: no;
only observation stops. No cancellation endpoint or remote-stop guarantee is added.
Implemented local projections and UI; browser acceptance was outstanding at the first checkpoint and is completed below.

## Workspace acceptance closure (2026-10-26)

The real-browser fallback now passes six journeys against disposable local services,
including repeated stage events, complete clarification, exact lost-response recovery,
mobile keyboard interaction and late submit/read identity isolation. RuntimeComposer
provides ordinary entity fields from reported missing names; optional advanced JSON
round-trips all supported values. Raw original input must still be re-entered after a
reload. The test "guided clarification fields round-trip optional advanced entities
without dropping values" protects that distinction.

Full e3072d7 CI passed 314 PostgreSQL tests and 280 SQLite tests / 34 skips, 42 frontend
tests/build and six browser journeys. Final guided/validation follow-up passed 44 local
frontend tests/build and the same six journeys. The design records distinguish those
observations from historical counts and from remote guarantees. See
[ADR 006.1](../../adrs/0061-server-owned-workspace-observation.md) for server-owned
observation, manual asset reconciliation, failure drills and measurable alternatives.
