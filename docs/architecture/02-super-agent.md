# Super Agent — Runtime Plane

**Status:** Task 006 implements a local synchronous runtime skeleton with deterministic fake providers; final regression verification is in progress. Real MCP/LLM invocation, travel integration and remote IAM remain deferred.

```mermaid
flowchart TB
    U[User Request] --> RP[Request Processing]
    RP --> QC[Query Classification]
    QC --> IE[Intent and Entity Extraction]
    IE --> CC[Clarification Check]
    CC --> CR[Capability Retrieval]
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


## Local implementation

POST `/runtime/requests` accepts query, optional bounded entities and environment (default
PROD). GET `/runtime/requests/{id}` returns requester-private structured stage traces;
platform administrators may inspect with current runtime permission. RuntimeService
executes all ten nodes with injectable typed classification, extraction, planning,
execution, evaluation and trace contracts. The response is explicitly LOCAL_SIMULATED.

RuntimeAuthority calls CapabilitySearch, resolves the eligible primary/candidate, and
checks current policy/certificate/bindings, health, manifest-required permissions and
read-only scope. Direct tools come from that selected manifest, never an arbitrary
caller URL or catalog. Each invocation pins exact context, actor, stable per-step
identity and a cooperative deadline. SQL locks never span adapter work; result admission
and final evidence checks honor intervening pause/revocation.

There are two plans, three steps per plan, two attempts per step, two evaluations and
a 30-second provider budget. Final deterministic authorization checks run even after
that budget. Clarification stops without execution; HITL/ticket protocols are hooks only.
Minimal SQL records retain safe decisions, provenance and stage outcomes, excluding raw
conversation, provider output and private reasoning. Crash recovery is inspection plus
a new read-only request, not automatic durable replay. See the [006 design and tests](../design/006-super-agent-runtime.md)
and [worked failure exercises](../system-design-agent-mapping/12-agentic-runtime-travel-patterns/README.md).
