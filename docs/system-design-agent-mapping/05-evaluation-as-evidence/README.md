# Decision 5 — Evaluation Produces Evidence, Not Releases

## The intuition

Measurement and decision-making have different responsibilities. An evaluator can
report correctness, safety, latency and cost. It should not decide that a version may
enter production.

```mermaid
flowchart LR
    T["Exact target"] --> E["Evaluation run"]
    E --> O["Quality observations"]
    O --> P["Promotion policy"]
    P --> A["Independent approval"]
```

## The invariant

Evaluation may append provenance-bearing evidence. It cannot certify, promote,
publish, deploy or mutate the AgentVersion lifecycle.

## Why quality is multidimensional

A single `quality_score` hides trade-offs. The platform retains task success, safety,
routing accuracy, latency, token usage and cost independently. A promotion policy may
combine them differently for a travel-planning agent and a high-risk transaction
agent.

## Hidden evaluation boundary

Certification cases are protected by backend authorization. Unauthorized clients
receive a restricted result shape; secret prompts and references are never sent and
then merely hidden in the frontend.

## Failure avoided

An unavailable judge is an evaluator failure, not proof of poor target quality. A
target timeout is not equivalent to an incorrect answer. Structured failure
categories stop infrastructure incidents from corrupting quality evidence.

## Interview framing

Explain the complete provenance tuple and how policy treats missing or partial
evidence. Reproducibility and failure semantics matter more than the name of the
evaluation vendor.
