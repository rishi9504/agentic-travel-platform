# Codex Task 005 — Promotion Policies and Hidden Certification

Status: IN PROGRESS; implementation and verification incomplete.

Checkpoint (2026-10-07): policy/certification backend, migration, Studio views,
deterministic seeds and initial regression tests are included in this checkpoint.
The WSL blocker is resolved: Docker 28.3.2 starts PostgreSQL successfully,
and Compose configuration validation passes. Frontend tests (8), typecheck and
production build pass. The new seed repeatability test passes on SQLite.

Acceptance review still finds these completion gaps:
- Evidence changes compute INVALIDATED status but do not append the required
  supersession/invalidation history (only ISSUED/REVOKED events are written).
- Studio's final approval controls do not disable policy-blocked actions; the
  legacy override input is still offered for governed transitions.
- Task 005-specific frontend role tests and OpenAPI contract entries are absent.
- Production exception second-identity coverage and concurrent policy/grant/role/
  expiry boundary tests remain incomplete (sequential boundary tests exist).
- The seed lacks a policy-change scenario; its exception scenario creates a
  failing assessment but no exception. Interrupted seed recovery is unverified.
- Root README, architecture notes and the companion's
  post-implementation record have not been updated for the delivered behavior.

Do not treat this checkpoint as completion or begin 005.1 on the assumption
that 005 is validated.

Resume checklist (finish Task 005 before starting 005.1):
1. Add append-only invalidation/supersession history and regression coverage while
   preserving historical policy outcomes and the existing repair lock protocol.
2. Complete Studio blocked-action states, remove inappropriate governed overrides,
   and add dedicated role/hidden-data tests plus promotion OpenAPI contract checks.
3. Add production exception independence and missing concurrency boundary tests.
4. Complete policy-change and actual exception demos; verify interrupted seed
   recovery and rerun seed coverage on PostgreSQL.
5. Update root README, architecture and companion implementation/operations notes.
6. Rerun both database suites, migration drift, frontend tests/build, Compose and
   diff checks after changes; only then mark 005 DONE and point next to 005.1.

This is an intentionally incomplete checkpoint, not a release-readiness claim.

Re-verification (2026-10-07):
- SQLite: `.venv/Scripts/python.exe -m pytest -q` — 137 passed, 15 skipped
  (PostgreSQL-only checks), two dependency deprecation warnings.
- Seed repeatability test added after full-suite collection: 1 passed on SQLite.
- Frontend: `npm.cmd test` — 8 passed; `npm.cmd run build` — passed.
- `docker compose config --quiet` and `git diff --check` — passed.
- PostgreSQL: `TEST_DATABASE_URL=postgresql+psycopg://studio:studio@127.0.0.1:5432/studio?connect_timeout=5`
  with `.venv/Scripts/python.exe -m pytest -q` — 152 passed, no skips,
  two dependency deprecation warnings. Includes migration round-trip/drift,
  concurrent certification approval, repair versus approval, and atomic hidden
  attempt-limit checks. The newly added seed test was run separately on SQLite;
  it was not part of this PostgreSQL run's collection.
Read [companion design](../docs/design/005-promotion-policy-hidden-certification.md) first.

## Preflight
Read repository AGENTS.md instructions if present, README.md, codex/README.md,
docs/architecture/{04-promotion-environments,05-rbac,07-roadmap}.md,
Task 004.3 validation, services/studio_api/{domain,authorization,registry,models,evaluation_domain,evaluation_api,evaluation_worker}.py,
existing promotion/review/evaluation tests and Studio version detail UI.
Check current branch and changes; preserve unrelated work. The reviewed baseline was 3625312.
Inspect current code before assuming names or schemas from this prompt.

## Goal
Implement the companion's 005 vertical slice end to end: authoritative evidence ->
versioned deterministic policy -> independent approval -> certification/eligibility.
Reuse the existing evaluation system, review workflow, scoped authorization and audit.
005.1 and 005.2 are subsequent tasks; leave explicit context extension points for them.

## Required implementation
1. Add typed policy schema and immutable published versions, explicit policy activation/resolution,
   policy evaluations/per-gate outcomes, certification assertions/events and scoped exceptions.
   Add constraints, indexes and Alembic migrations for fresh and existing databases.
2. Implement pure deterministic PASS/FAIL/INCOMPLETE evaluation with explicit samples,
   denominators, directions, units, age, compatible baselines and exact provenance.
   Reject unknown/missing requirements; use database evidence, never request-supplied scores.
3. Protect the evidence fingerprint against Task 004 repair races. Document and test a
   shared lock/revision protocol covering policy assessment and final approval. Preserve
   immutable historical decisions and detect replacement/withdrawal of aggregates.
4. Integrate checks into the existing domain.decide path. A new API must not be the only
   protected path. Preserve source-transition, pending-request, any-review-rejection veto,
   owner snapshot/current-owner independence, role checks and rejected-attempt history.
5. Implement the bootstrap and stage rules from the companion. DRAFT->DEV_READY must remain
   possible before evaluation. Missing policy for a governed transition blocks it.
   Certificate creation and its lifecycle transition are atomic. Legacy history grants no certificate.
6. Implement expiry, revocation, exception scope/expiry and second independent production
   exception approval. Never allow an override to waive missing evidence or hard safety gates.
7. Reuse asynchronous certification evaluation submission. Add persisted atomic per-agent
   attempt control, safe idempotency and hidden response shaping across policy, certificate,
   exception, errors, lists, audit and related-resource expansions.
8. Add bounded APIs and Studio policy/evidence/certification/review views using existing shell.
   Expose coarse hidden status and authorized detailed reasons through distinct schemas.
9. Add explicit deterministic demo seeds and commands for a complete successful promotion
   and examples of missing, expired, failed and hidden evidence. No paid service required.
10. Update root README, architecture notes, task/design indexes and companion post-implementation
    record. Mark only 005 complete after validation; point next to 005.1.

## Required tests
- Pure policy boundaries: exact thresholds, zero sample, wrong units/versions, missing metric,
  stale/partial/cancelled runs, incompatible baseline and ambiguous policy selector.
- Request body cannot lower governed risk or replace policy/evidence metrics.
- Approval versus evidence repair, policy revocation/activation, grant/role changes and expiry races.
- Two PostgreSQL approvers cannot double-transition or double-issue certification.
- Production requester/current or original owner cannot self-approve, including via legacy endpoint.
- Rejected review remains a veto; soft exception is scoped and expires; hard gates cannot be waived.
- Hidden data absence in every new response/audit/error surface; concurrent attempt-limit enforcement.
- Legacy migration/history and DEV bootstrap; evaluation workers still cannot mutate lifecycle.
- Frontend role-safe states and contract drift.

## Verification and completion
Run existing SQLite tests, PostgreSQL concurrency/migration suite, migration drift check,
frontend tests/typecheck/production build, Compose validation and git diff --check.
Use repository scripts where available. Record exact results and skips; do not claim a
PostgreSQL guarantee from SQLite. Fix relevant failures without weakening assertions.
No real cloud deployment, Jev adapter, online evaluation or Super Agent orchestration is needed.
Deliver code, migrations, tests and updated design record; explain remaining operational limits.

## Required learning documentation completion gate

Read [documentation contract](../docs/learning-documentation-contract.md),
[discussion ledger](../docs/project-context.md) and the relevant
[system design chapters](../docs/system-design-agent-mapping/README.md) before implementation.
Update the affected chapters and [ADRs](../docs/adrs/README.md) with:
- the concrete problem, named mechanism, benefit, alternatives and trade-offs;
- a worked failure scenario and an exercise with its expected outcome;
- actual source paths/symbols and exact test names enforcing the invariant;
- observed validation results, deviations, guarantee scope and deferred behavior.
Do not label planned runtime/cloud functionality implemented. Do not merely append a file
list. The task is incomplete until its code and learning explanation agree.
