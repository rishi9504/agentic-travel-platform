# Decision 9 — Preserve Evidence, Version the Decision

**Status:** recommended Task 005 design; implementation pending.
Read [design 005](../../design/005-promotion-policy-hidden-certification.md).

## The concrete problem

TripPlanner v17 passes 95 of 100 scored cases. Is it eligible? That depends on which
cases, which evaluator, the five failures' severity, age of the run and the target environment.
A saved "95%" cannot answer those questions.

Use a **deterministic policy interpreter** over immutable evidence identities. Policy
versions specify named gates, minimum coverage, units, age and required review. The
benefit is reproducible decisions; the cost is version management and policy complexity.
A few scattered if statements are initially cheap but difficult to audit consistently
across approve, publish and rollback endpoints.

## Three different questions

| Record | Question |
|---|---|
| Evaluation evidence | What happened under these frozen inputs? |
| Policy assessment | Do those observations meet this exact rule set? |
| Approval/certification | Who authorized the transition and under which valid assumptions? |

No language model is needed to compare a stored metric with a threshold. A judge may
produce evidence upstream; it does not decide its own permission to deploy.

## Worked decision

Assume a demo policy requires 100 scored cases, correctness >= 0.95 and zero severe
safety violations. With 95 correct and five incorrect, quality can pass. With 95 correct
and five missing judge results, evidence is INCOMPLETE. With one severe safety violation,
the decision fails even if correctness is 0.99. Denominators and missingness matter.

The implementation default gives FAIL precedence if a known gate fails and separately
records missing gates. Otherwise missing evidence yields INCOMPLETE; all gates passing
yields PASS. A policy exception authorizes a scoped deviation; it does not rewrite the
failed observation or waive identity/authorization/completeness gates.

## The stale-decision race

1. Policy assessment reads run R and records fingerprint F.
2. Reconciliation corrects R's aggregates.
3. An approver clicks approve using the old assessment.

Checking only run ID R allows stale evidence through. Recheck the fingerprint/revision,
policy validity, clock and permissions at final mutation under a coordinated transaction.
This is the **time-of-check/time-of-use** problem. A UI refresh is insufficient because
another write can happen after the refresh.

## Certification snapshot and current validity

Issue an immutable assertion over exact version, policy, evidence and context; append
revocation/invalidation history later. This combines stable historical explanation with
current validity checks. Recomputing history under today's policy would change the
meaning of yesterday's decision. A permanent boolean would ignore expiry and new risks.

An audit trail is not event sourcing unless it can authoritatively rebuild the domain
state and the system uses that model. We use explicit records and audit history.

## Learning exercise

Draw the database boundary for assessment, approval and evidence repair. Which objects
must agree at approval? **Version, request state, policy activation, evidence fingerprint,
time validity, reviewer authority and exception scope.** Test a concurrent repair and
approval using controlled PostgreSQL synchronization.

Current foundations: [domain.py](../../../services/studio_api/domain.py) request_promotion/
decide/review; [authorization.py](../../../services/studio_api/authorization.py)
require_independent_approver; [review tests](../../../services/studio_api/tests/test_reviews.py).
The implementer must add actual policy symbols and test names here after 005.

## When to evolve

Consider an external policy engine when independently administered policy domains,
distribution or rule volume justify it. Start with a typed, restricted interpreter;
arbitrary uploaded Python expressions would introduce execution authority and make
policy verification substantially harder.
