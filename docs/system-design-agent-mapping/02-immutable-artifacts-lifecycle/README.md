# Decision 2 — Promote Immutable Artifacts

## The intuition

An evaluation result is meaningful only if the tested behavior cannot change behind
the same identity. Therefore an AgentVersion becomes immutable when submitted. A
behavior change creates another version.

```mermaid
flowchart LR
    D["Mutable draft"] --> V["Frozen version"]
    V --> E["Evaluation evidence"]
    E --> P["Promotion decision"]
    P --> B["Environment binding"]
```

## The invariant

Evidence always identifies the exact target version, dataset version, suite version,
evaluator versions and execution configuration.

Promotion changes eligibility or an environment binding; it does not rewrite the
artifact that was reviewed.

## Failure avoided

Without immutable versions, Agent v7 could pass certification on Monday and be
silently edited on Tuesday while retaining Monday's approval. The audit trail would
look valid while referring to different behavior.

## Trade-off

Immutable records increase version count and require cleanup/retention policy. That
storage cost is usually much smaller than the operational cost of evidence that
cannot be reproduced.

## General pattern

This is the same principle used by container image digests, release artifacts,
schema migrations, signed packages and model registries.

## Interview framing

Do not say only that immutability is safer. Explain the chain of evidence and why a
stable identity is required for rollback, audit, comparison and incident analysis.

## Current code and learning drill

**Status:** Implemented freeze-on-submission and exact evaluation snapshots; environment release pointers are planned.

Read [domain.py](../../../services/studio_api/domain.py), especially request_promotion and edit_version.
Inspect the relevant scenarios in [verification source](../../../services/studio_api/tests/test_domain.py).

**Exercise:** Submit a version, reject its promotion, then attempt an edit. Predict the result before reading the test.

**Expected reasoning:** Rejection preserves a frozen version; a behavior change requires a new version. Immutable inputs improve reproducibility but cannot guarantee identical outputs from stochastic or changed external providers.

**Alternative and evolution:** A mutable record plus an audit log is cheaper to build but requires reconstructing the exact tested contents. Freeze when behavior becomes evidence-bearing; draft editing remains mutable.

After changing this component, record the exact new test names and the observed result here.

Existing tests to inspect: `test_rules_without_http_and_atomic_rollback` and `test_frozen_manifest_cannot_mutate_through_either_endpoint` in [manifest tests](../../../services/studio_api/tests/test_manifest_registry.py). This documentation update did not rerun it.
