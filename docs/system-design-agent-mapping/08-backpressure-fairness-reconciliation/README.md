# Decision 8 — Bound Work, Share Capacity and Repair State

**Status:** implemented evaluation mechanisms through Task 004.3; quota coordination
is instance/process-local, not cluster-wide. See the [validation record](../../design/004.3-evaluation-closure-verification.md).

## Start with the workload

800 questions and four judges can mean 800 target calls plus 3,200 judge calls, before
retries. Batch size 10 describes grouping; it does not specify total concurrent calls
or total tokens. A hundred workers can overwhelm the same provider even if each worker
looks conservative.

The pattern is **admission control plus backpressure**: reserve capacity before a physical
call. If unavailable, persist when to try again and free worker capacity. Requests Per
Minute (RPM), Tokens Per Minute (TPM) and simultaneous calls constrain different resources.

## Walk through one call

1. Compute the provider/account/model, tenant, run and worker scopes.
2. Estimate tokens and reserve every required scope atomically.
3. If one scope rejects, roll back other reservations and defer the case.
4. Invoke outside database locks.
5. Reconcile known usage and release in-flight capacity exactly once.
6. An authentication retry is another physical request, so it needs new admission.

**Benefit:** avoids consuming scarce worker threads while waiting for quotas and makes
fairness a scheduling decision. **Cost:** estimates, clocks, reservations and retry
states create bookkeeping. A crash-safe shared implementation would need distributed
reservation recovery; the current in-memory implementation cannot promise that.

## Fairness must consider runnable work

Suppose run A is oldest but already uses its concurrency allowance. Run B has capacity.
Ordering all runs by age and repeatedly choosing A starves B. First filter for runnable
runs, then order by persisted least-recently-served state. A fixed first-100 candidate
window can reproduce starvation when those 100 are all blocked.

This is **fair scheduling**, not merely round-robin iteration over an in-memory list.
Persisting last dispatch state lets fairness survive worker restarts.
Measure queue age by run/tenant and provider acceptance rates, not throughput alone.

## Why reconciliation exists

Normal execution is the fast path; repair is the path for interrupted transitions.
An expired case may need reclaim, a cancelled run may need pending cases closed, and a
terminal row may not yet be accounted in aggregate counters.

A single first-200-row repair page can contain only healthy cases and hide an expired
lease at ordinal 412 forever. Use category-directed bounded queries. When accounting
changes, withdraw stale aggregates before rebuilding them. Never let a promotion decision
consume a temporarily inconsistent quality projection.

This is a **reconciliation loop**: compare persisted state with invariants and repair
idempotently. It adds recovery latency and database work; use due scheduling and indexed
categories. More frequent full scans are a poor substitute for targeted repair.

## Scale calculation

If each of N completions scans N cases, total inspected work is proportional to N².
N=800 can imply roughly 640,000 inspected rows just for readiness checks. Transactional
counters make normal completion constant-sized, with a final verification/aggregation
pass. Counting SQL statements alone will miss a single expensive statement repeated N times.

## Read the code

- [evaluation_runtime.py](../../../services/studio_api/evaluation_runtime.py):
  InMemoryRateLimitCoordinator.reserve, release, throttle; RunMaterializer.materialize_one.
- [evaluation_worker.py](../../../services/studio_api/evaluation_worker.py):
  _provider_call, DatabaseJobDispatcher._runnable_run_query, _finish_if_ready,
  EvaluationReconciler.reconcile_one.
- [closure tests](../../../services/studio_api/tests/test_evaluation_closure.py) and
  [distributed tests](../../../services/studio_api/tests/test_evaluation_distributed.py):
  inspect physical-call admission, saturated-run, repair batching and scale scenarios.

## Exercise with expected result

A target receives an authentication failure, refreshes, then succeeds. Its judge also
calls a provider. How many admissions? **Three physical-call admissions**, regardless
of the stable target logical identity. If the credential exchange itself uses a separately
metered endpoint, model its quota separately rather than assuming the target admission covers it.

Place an expired lease beyond 200 healthy pending cases. Predict whether the reconciler
finds it; then locate the category-specific query. Finally start two independent quota
coordinator instances: explain why they can each grant the same apparent provider capacity.

## Alternatives and evolution trigger

A semaphore is sufficient for simple local concurrency; it does not enforce TPM, fairness
or shared account quotas. Provider retries alone react after overload. Add a shared quota
adapter when independent processes must honor one capacity budget. Do not add a broker
solely because the workload is asynchronous; measure claim contention and repair delay.

Existing tests to locate: `test_authentication_refresh_has_distinct_physical_admissions`, `test_scheduler_skips_saturated_and_revoked_older_runs`, `test_reconciliation_finds_expired_lease_beyond_healthy_front_page`, and `test_substantial_run_completion_has_bounded_statement_count`. Inspect assertions, not just names; no new test execution is claimed by this documentation change.

Task 005 closure reran these in the full 169-test PostgreSQL suite. Repair now
increments evidence generation on replacement/withdrawal; it still owns no promotion
authority. Approval locks the same run and rechecks content fingerprints before
mutation. `test_postgres_repair_is_locked_against_final_approval` demonstrates the
boundary. See [chapter 9](../09-policy-certification-decisions/README.md) for the
ordered-lock failure drill and why calling governance from a worker would risk a cycle.
