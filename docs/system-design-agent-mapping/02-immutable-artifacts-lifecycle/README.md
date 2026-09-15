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
