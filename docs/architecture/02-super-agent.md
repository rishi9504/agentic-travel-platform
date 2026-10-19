# Super Agent — Runtime Plane

**Status:** Target architecture for Task 006; runtime execution is not implemented at this documentation baseline. Learn the pattern choices in chapter 12 of the system design mapping.

```mermaid
flowchart TB
    U[User Request] --> RP[Request Processing]
    RP --> QC[Query Classification]
    QC --> IE[Intent and Entity Extraction]
    IE --> CR[Capability Retrieval]
    CR --> P[Planner and Router]
    P --> X[Execution Engine]
    X --> E[Evidence Aggregation]
    E --> RE[Result Evaluation]
    RE --> PP[Post Processing]
    PP --> U2[User Response]
```

The Super Agent maintains a structured request context containing the original query, query type, intent, entities, constraints, candidate capabilities, execution plan, evidence, errors, and final response.

It may choose a direct response, direct tool use, a single expert agent, or a multi-step workflow.

Routing must scale through candidate retrieval. The runtime should not place descriptions of every registered agent into one prompt. Instead it retrieves a small candidate set and then applies planning, policy, health, and quality filters.

## Task 006 implementation-ready contract

Status: design/prompt ready on 2026-10-19; runtime code is not implemented.
Read the [complete design](../design/006-super-agent-runtime.md), [prompt](../../codex/006-super-agent-runtime.md)
and [ADR 006](../adrs/006-bounded-release-aware-runtime.md).

Use a typed bounded Python state machine and fake adapters initially. Each node is a logical
contract, not necessarily a model call. Four paths are direct response, a tool under a released
agent's binding, an exact expert version, and a sequential acyclic workflow.
Clarification is a terminal response followed by an explicitly authorized child request.

Current eligible primary/candidate selection, exact pinned context and live invocation checks
are mandatory. PAUSE and invalid allocated canary return no route; planner output never overrides
authority. External calls occur outside database locks. Before/after-call checks bound accepted
work but cannot undo a remote effect. Real writes and unknown permissions are blocked in 006.

The local router shares existing identity/database infrastructure; independently deployed serving
is future work. Bounded synchronous requests persist safe observations and idempotency; crash
recovery marks INTERRUPTED without automatic replay. Long-lived durable workflows remain deferred.
