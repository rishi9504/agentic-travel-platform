# Super Agent — Runtime Plane

**Status:** Local bounded runtime implemented in Task 006; complete regressions are in progress. Real providers, remote IAM and travel integration remain deferred. Learn the pattern choices in chapter 12.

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

## Task 006 local implementation contract

Implemented locally on 2026-10-19; final regression verification is in progress.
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


Actual package: [services/super_agent](../../services/super_agent/). RuntimeService and
RuntimeAuthority implement the state machine and exact release gates; Contracts registers
concrete fake schemas and read-only operation policy. Store preserves canonical receipts,
stable seeds, owner-only results and monotonic terminal state. CallPool bounds physical
work; an ignoring adapter retains its slot after timeout. The offline harness uses typed
fixture snapshots and ExecutionResult, without any public serving bypass. Recovery and
demo commands, tests and precise guarantees are in the [implementation record](../design/006-super-agent-runtime.md#local-implementation-record---2026-10-19).
