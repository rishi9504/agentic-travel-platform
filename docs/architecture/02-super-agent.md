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
