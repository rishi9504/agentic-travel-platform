# Decision 12 — Choose Agentic Patterns by the Work They Solve

**Status:** proposed runtime/travel architecture for Tasks 006/007, not implemented at
this baseline. This chapter preserves the project design-pattern discussion; it does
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
[Task 006](../../../codex/006-super-agent-runtime.md). These are plans, not code links.

For the route-stop request, decide which steps are exact computations and which benefit
from semantic reasoning. Then remove the model entirely: which useful behavior survives?
Expected: route progress, detour filtering, authorization, deduplication and typed tool calls.

Inject unavailable Maps data and define a useful partial response. Inject a successful
tool response violating the detour limit and explain why transport success is insufficient.
Task 006 must add actual node/adapter/test references and explicit budgets before completion.
