# Decision 4 — Discover Capabilities Before Asking a Model to Route

## The intuition

Putting every agent description into every prompt works for ten agents and collapses
at hundreds or thousands. Prompt cost and latency grow with catalog size, irrelevant
capabilities distract the model, and environment safety becomes difficult to prove.

The Capability Registry stores published logical contracts. Search retrieves a
small candidate set before policy, quality, health and model reasoning choose the
execution path.

```mermaid
flowchart LR
    Q["Request"] --> S["Capability search"]
    S --> K["Top-k candidates"]
    K --> F["Policy and health filters"]
    F --> R["Planner / router"]
```

## The invariant

Discovery returns only capabilities published for the requested environment. A
logical capability remains separate from its physical endpoint, secret and runtime
retry policy.

## Failure avoided

Hard-coded endpoints couple the orchestrator to every provider deployment. Sending
the entire registry to a model makes routing cost linear in catalog size and can
expose non-production capabilities.

## Evolution path

Start with PostgreSQL lexical retrieval because it is understandable and measurable.
Add embeddings, hybrid search or reranking only when routing-quality measurements
show that lexical retrieval is the bottleneck.

## Interview framing

Describe retrieval as candidate generation, not final authority. The model may rank
or plan within an already authorized and environment-safe candidate set.
