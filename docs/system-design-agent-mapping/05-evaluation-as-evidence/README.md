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

## Current code and learning drill

**Status:** Implemented evaluation resources and QualityObservations; Task 005 now
consumes their authoritative metrics through versioned deterministic policy decisions.

Read [evaluation_worker.py](../../../services/studio_api/evaluation_worker.py), especially _aggregate and _finish_if_ready.
Inspect the relevant scenarios in [verification source](../../../services/studio_api/tests/test_evaluation.py).

**Exercise:** Compare 95 correct plus five wrong answers with 95 correct plus five judge failures. Locate the stored sample counts and error categories.

**Expected reasoning:** Wrong answers can be valid measured failures; missing judge results are incomplete evidence. QualityObservations are controlled projections and may be withdrawn/rebuilt by repair; provenance identity alone is insufficient for stale approval detection.

**Alternative and evolution:** A single scalar is easy to display but conceals missingness and risk. Keep dimensions separate and derive aggregate policy decisions under a versioned rule.

After changing this component, record the exact new test names and the observed result here.

Tests to inspect: `test_target_failure_retries_are_bounded_and_partial_denominator_is_explicit`,
`test_pure_policy_boundaries` and `test_noncompleted_authoritative_runs_cannot_pass`.
The latter lives in [promotion closure tests](../../../services/studio_api/tests/test_promotion_closure.py).
Task 005's full run passed 169 PostgreSQL tests and 149 SQLite tests (20 skipped).
Repair increments `EvaluationRun.evidence_revision`; approval also fingerprints the
metric content/provenance so a stable run ID cannot hide replacement. The reason,
lock cost, alternative and repair dry run are in [chapter 9](../09-policy-certification-decisions/README.md).
