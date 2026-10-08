# Decision 9 — Preserve Evidence, Version the Decision

**Status:** implemented Task 005 offline scope; bindings, releases and runtime remain future work.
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

Current authority: [domain.py](../../../services/studio_api/domain.py) `decide`
calls [promotion_domain.py](../../../services/studio_api/promotion_domain.py)
`authorize_approval`. `assess` snapshots authoritative evidence; `_fresh_assessment`
recomputes the fingerprint and rules after acquiring run locks. `evaluate` in
[promotion_policy.py](../../../services/studio_api/promotion_policy.py) is pure and
executes only typed threshold rules. Owners cannot supply a score or risk downgrade
through the promotion request body.

## The implemented lock protocol and its cost

An approval acquires governance, version, request, agent and sorted evaluation-run
locks. Policy/role/risk mutations take governance first. Repair and execution-grant
revocation lock the run and never wait for governance afterward. That ordering
prevents a cycle where an approval holds governance waiting for a repair that is
itself waiting for governance. No model call occurs inside the transaction.

Consider TripPlanner's PASS on run R, generation 4. A repair replaces its metrics
while holding R's lock and increments the generation to 5. An approver waits for
that lock. After repair commits, `_fresh_assessment` sees a different fingerprint
and rejects the old assessment. If approval obtains R first, its decision commits
against generation 4, then repair makes the assertion unusable for later promotion.
Both orders have a defined outcome; an unlocked read followed by a write does not.

This is pessimistic concurrency control plus content validation, not distributed
consensus. A global governance row is intentionally simple but serializes unrelated
agents too. Track lock wait and transaction duration; if sustained p95 lock wait
exceeds the interactive response budget, consider per-agent governance with a
separate policy-activation protocol. Adding more API instances alone does not remove
this shared bottleneck.

## History that does not rewrite yesterday

`PolicyEvaluation` holds immutable gates and original outcome. A later `assess`
appends a SUPERSEDED `PolicyEvaluationEvent` pointing to the replacement.
`observe_assessment` and `certificate_status` append invalidation observations under
the same governance lock. A status read is therefore allowed to write a history
observation. Its time means “first detected,” not “the exact time the evidence
changed.” Repeated reads append no duplicate invalidation. A failed transaction
rolls back any observations; the next successful read can persist them.

Why not make repair invalidate certificates directly? It would give workers policy
authority and reverse the governance/run lock order. Why not use only a permanent
CERTIFIED flag? It could not distinguish a past approval from an expired assertion.
The selected design keeps the old PASS and current invalidity together. Once
invalidation is observed, restoring a role does not resurrect that certificate.
Renewal requires a fresh version/lifecycle today; renewal APIs are deferred.

## Exception and hidden-data failure drills

Suppose production quality is below an explicitly overridable threshold. The issuer
records gates, reason, assessment fingerprint and deadline. A second independent
authorized identity approves the exception. Final approval checks both identities
again: losing the second approver's authority blocks the transition. The metric
stays FAIL; only the scoped authorization to proceed changes. Reassessing produces
a new ID, so the old exception cannot silently transfer. Completeness, provenance,
freshness and safety never become soft exceptions.

A builder who reloads hidden results receives coarse status, never gates, counts or
thresholds. Limiting three accepted launches per rolling day at the agent level
prevents changing users or versions from resetting the budget. Idempotent retries
return the original run without consuming another attempt. The same rule protects
the original evaluation API as the certification shortcut. Persisted reservations
under governance were selected over a per-process counter because two API processes
must share the same budget; their cost is a serialized database write per launch.

Studio uses `PromotionDecisionControls` to query backend readiness and disable
unavailable actions, but final approval repeats the checks. `IdentityQueries`
discards cache and local detail state when switching accounts. Hiding a button or
reusing one global cache would not provide that boundary.

## Exact exercises and observed tests

| Exercise / test | Expected observation |
|---|---|
| `test_postgres_repair_is_locked_against_final_approval` | Repair wins; old assessment cannot authorize approval |
| `test_postgres_approvers_issue_one_certificate` | Two approvers produce one transition and one certificate |
| `test_postgres_authority_change_wins_waiting_approval` | Policy/replacement, grant, role or expiry change blocks waiting approval |
| `test_invalidation_history_is_append_only_and_idempotent` | Old PASS remains; one invalidation observation despite repeated reads |
| `test_new_assessment_supersedes_history_and_old_exception` | History points to the new assessment; old exception does not apply |
| `test_production_exception_requires_two_independent_current_authorities` | Owner/issuer self-approval and revoked second authority cannot proceed |
| `test_postgres_hidden_attempt_limits_are_atomic_across_identities` | Concurrent callers share one agent budget |
| `test_seed_resumes_after_interruption_and_includes_real_exceptions` | Resume creates seven examples without duplicated versions or exceptions |

Find the first/concurrency tests in [policy tests](../../../services/studio_api/tests/test_promotion_policy.py)
and the remainder in [closure tests](../../../services/studio_api/tests/test_promotion_closure.py).
Frontend [promotion tests](../../../apps/studio_web/src/test/promotion.test.tsx)
include “discards privileged cache and local detail state across identity switches”
and “blocks approval using authoritative readiness while retaining rejection.”

Dry run: load readiness PASS, revoke its execution grant, then click Approve.
Predict success before running it. **Expected answer:** rejection, because readiness
does not reserve permission and final approval resnapshots grant/evidence state.
Next inspect the original assessment: its historical PASS still exists.

Closure results inspected 2026-10-08: **169 PostgreSQL tests passed**, **149 SQLite
passed / 20 PostgreSQL-only skipped**, **15 frontend passed**; migrations/drift,
typecheck/build and Compose validation passed. Full commands and recovery are in
the [implementation record](../../design/005-promotion-policy-hidden-certification.md#post-implementation-record).

## Deviations and guarantee scope

The v1 schema deliberately requires full coverage and exact selectors, supports USD
cost gates only, and uses the existing legacy JSON bootstrap format alongside typed
manifests. Invalidation is observed lazily, with synchronous validity checks at
every approval; no periodic job is required to reject expired evidence. This records
history but cannot stop already-serving remote traffic. Registry publication remains
the existing lifecycle behavior until 005.2. Binding context is explicitly absent
from OFFLINE_V1 certificates; 005.1 must add it rather than assuming it was tested.

## When to evolve

Consider an external policy engine when independently administered policy domains,
distribution or rule volume justify it. Start with a typed, restricted interpreter;
arbitrary uploaded Python expressions would introduce execution authority and make
policy verification substantially harder.
