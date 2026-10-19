# Decision 12 — Choose Agentic Patterns by the Work They Solve

**Status:** Task 006 local bounded runtime skeleton implemented; full regression
verification in progress. Travel integration and real providers remain Task 007/future work. This chapter preserves the project design-pattern discussion; it does
not claim to summarize or validate every chapter of the referenced book.

## Begin with one trip request

"Find a quiet stop along my route with a detour under 15 minutes." A deterministic route
service can calculate the route and candidate detours. A model may help interpret
"quiet" and explain options. Turning the detour calculation into another autonomous agent
would add uncertain behavior to an exact calculation.

The local Super Agent holds structured request state, retrieves authorized capabilities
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
[Task 006](../../../codex/006-super-agent-runtime.md). The actual runtime symbols and tests are linked below.

For the route-stop request, decide which steps are exact computations and which benefit
from semantic reasoning. Then remove the model entirely: which useful behavior survives?
Expected: route progress, detour filtering, authorization, deduplication and typed tool calls.

Inject unavailable Maps data and define a useful partial response. Inject a successful
tool response violating the detour limit and explain why transport success is insufficient.
Task 006 must add actual node/adapter/test references and explicit budgets before completion.


## Implemented local runtime - 2026-10-19

`RuntimeService.run` in [super_agent.py](../../../services/studio_api/super_agent.py)
executes request_processing, query_classification, intent_entity_extraction,
clarification_check, capability_retrieval, planner_router, execution,
evidence_aggregation, result_evaluation and post_processing. `RequestContext`, `Node[T]`,
Classification, Plan, Invocation and Observation live in
[runtime_contracts.py](../../../services/studio_api/runtime_contracts.py).
Provider protocols cover classifier, extractor, planner, executor, evaluator and trace
sink; deterministic fake implementations demonstrate the contracts without claiming
real semantic quality or making network calls.

### Routing and composition: the simplest sufficient path

For "Calculate distance", FakePlanner selects a logical read-only tool from the
retrieved manifest, avoiding a specialist handoff. "Find a quiet stop" chooses an
expert capability, and "Find a stop then explain it" composes two sequential steps.
A GENERAL request can return directly. Missing route returns clarification without
invocation; additional manifest-required entities are checked before each step.
This is bounded routing/composition, not an autonomous swarm or durable graph engine.
Two plans, three steps per plan and two attempts per step cap physical calls at twelve.
There are at most two evaluation passes; failure cannot create an infinite reflection
loop. Bounded refinement costs another read and can return a truthful partial outcome.
HITL and Ticketing protocols are hooks; HUMAN_REQUIRED performs no approval or ticket.

Tests in [test_super_agent.py](../../../services/studio_api/tests/test_super_agent.py):
`test_simple_request_uses_direct_tool_and_all_ten_nodes`,
`test_discovery_selects_registry_expert`,
`test_multi_step_execution_passes_structured_prior_evidence`,
`test_missing_required_entity_returns_clarification_without_execution`,
`test_executor_failure_retries_and_replans_are_bounded_and_traced`, and
`test_evaluator_failure_is_bounded`. Run these to observe routing, handoff and stop
budgets rather than inferring quality from a model name.

### Admission differs from discovery

`RuntimeAuthority.retrieve` in [runtime_authority.py](../../../services/studio_api/runtime_authority.py)
uses CapabilitySearch, then verifies each descriptor through live SQL release authority.
The primary or canary selected for a stable request bucket pins its own exact artifact
and binding context. Runtime-only callers can use PROD; non-production requires scoped
registry read authority as well. Health, declared required permissions and read-only
search bindings are deterministic gates. Neither a planner's chosen ID nor a retriever's
DTO grants permission. Invocation carries logical identity/context and a deadline, never
physical endpoint or secret references. Admission and result checks take governance;
provider work holds no SQL locks.

Exercise: make the provider wait, then PAUSE its environment in another transaction.
Expected: pause commits, the late response is rejected, and no evidence is returned.
`test_postgres_pause_commits_while_provider_is_inflight` enforces that order. Now let
one read succeed, reject its evaluation, and pause before replan. The old evidence
must not be returned merely because it succeeded earlier.
`test_replan_or_deadline_cannot_return_obsolete_evidence` checks both replan and expired
provider deadline. Final post-processing retains original admission snapshots and
revalidates them even when the provider budget has expired. This may extend response
latency; it prevents deadline exhaustion from becoming an authorization bypass.

### Observability without storing the conversation

`RuntimeRun` and `RuntimeTrace` preserve status, structured plan mode, invocation counts,
exact provenance, stage duration and safe allowlisted failure codes. Raw query/entities,
provider summaries, credentials and private reasoning are not persisted. The API exposes
requester-private traces and platform-admin inspection with current runtime permission.
A trace sink failure does not disable the durable SQL trace. A crash can leave RUNNING;
there is no background replay or external-write recovery. Retry as a new read request.

Exercise: throw an adapter exception containing a fake credential. Expected: response
and SQL trace contain RUNTIME_PROVIDER_FAILED at execution, without exception text.
The bounded executor failure and API privacy tests cover this. Use stage duration,
retry counts and labeled outcome quality to decide whether real models, better retrieval,
parallel reads or a durable orchestrator justify their operating costs.

Real MCP/LLM invocation, destination IAM, quota coordination, semantic schema validation,
memory, cloud deployment, Jev and online evaluation remain deferred. The cooperative
30-second provider envelope does not forcibly kill arbitrary Python code. Database
checks cannot guarantee that an external side effect stopped after revocation; writes
are excluded here. Read the [implementation/recovery record and validation outcomes](../../design/006-super-agent-runtime.md#post-implementation-record)
for the exact local guarantee scope.
