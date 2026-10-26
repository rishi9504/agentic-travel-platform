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

## Preparing and reading evidence in Evaluate (006.2)

The authoring flow is dataset -> draft version -> append cases -> publish, then
evaluator definition -> immutable evaluator version -> immutable suite version.
A new version corrects published content; there is no browser-only case editing.
EvaluationAssets.tsx pages definitions, versions and cases separately. The evaluator
form is generated from evaluator_metadata.metadata; validate rejects plugin imports,
unknown fields and malformed types before publishing. A plugin extension must add a
trusted adapter and explicit metadata; old stored versions are not rewritten.

EvaluationLaunch binds one exact frozen target, dataset, suite, optional baseline
and optional context revision. Server compatibility errors are authoritative.
EvaluationSummary separates reported sample counts/units from operational failures and
policy eligibility. A PARTIAL run with metric=1 and n=1 out of 25 is not automatically
good evidence. POLICY_ASSESSMENT_REQUIRED is a deliberate boundary: observation
publication is not approval. Restricted certification removes counts, asset references,
metrics and publication flags at run_summary before serialization, including list views.
Artifact URLs never expose storage keys; authenticated reads check current authority.

Failure drill: revoke permission during active observation. RunDetail replaces the
whole view with the current read error and stops polling; old cached case data must
disappear. The frontend test "removes cached evidence on permission revocation while
polling" and backend test test_workspace_run_scope_hidden_summary_and_current_revocation
exercise these boundaries. The real browser test "restricted certification removes
hidden data from real network responses and DOM" checks both transport and display.

Exercise: should filtering hidden fields with CSS suffice? No: the response must omit
them. Benefit: one safe projection serves all consumers. Cost: projection/schema tests
must evolve with each added field. A different design becomes preferable if measured
page navigation repeatedly exceeds five pages, motivating bounded server search.
See ADR 006.1 and the 006.2 implementation record for actual verification and limits.

Source and test links: [ADR 006.1](../../adrs/0061-server-owned-workspace-observation.md#repository-links). Final verification: [006.2 implementation record](../../design/006.2-evaluation-workspace.md#final-source-ci).
