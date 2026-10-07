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

## Current code and learning drill

**Status:** Structured SQL capability retrieval implemented; semantic ranking and the runtime planner remain proposed.

Read [registry.py](../../../services/studio_api/registry.py), especially SqlCapabilitySearch.search and publish.
Inspect the relevant scenarios in [verification source](../../../services/studio_api/tests/test_manifest_registry.py).

**Exercise:** Inspect whether unauthorized environments/providers are excluded before a bounded candidate list is selected. Explain what happens if the correct agent is never retrieved.

**Expected reasoning:** Candidate retrieval bounds prompt size but cannot guarantee routing recall. Current search is structured/lexical baseline behavior, not a vector database or approximate-nearest-neighbor index.

**Alternative and evolution:** A full catalog prompt is simple for a tiny catalog. Measure candidate recall and end-to-end routing quality before introducing embeddings, hybrid search or a reranker.

After changing this component, record the exact new test names and the observed result here.

Existing test to inspect: `test_registry_search_is_typed_structured_and_environment_scoped`. This documentation update did not rerun it.
