# Task 005 Design — Promotion Policy and Hidden Certification

Status: DONE for Task 005 offline scope; 005.1 and 005.2 remain subsequent tasks.
See the post-implementation record for actual behavior, verification and limits.
Companion: [implementation prompt](../../codex/005-promotion-policies-hidden-certification.md).
Prepared 2026-09-27 against repository baseline 3625312 and the Task 004.3 closure.

## Context and scope

Project discussions establish three products: Studio control plane, Super Agent runtime, and Travel Experience. Task 004–004.3 owns durable evaluations; Task 002 already owns promotion requests, reviews, decisions and scoped Role-Based Access Control (RBAC). Task 005 consumes their evidence. Task 006 owns runtime orchestration.

The September 20 environment discussion and September 23 Stage 5 workbook add independently tagged Studio/runtime releases, environment-specific Model Context Protocol (MCP) bindings, controlled production side effects, shared authorized retrieval options, and deployment/traffic separation. These are carried into 005.1 and 005.2. Cross-account deployment technology remains an adapter choice; neither Amazon Elastic Kubernetes Service nor DigitalOcean infrastructure is required for these tasks.

This is a recommended implementation baseline, not a claim that every default was previously agreed. Defaults below make development executable and may be changed through versioned policy.

## Delivery sequence

1. 005: evidence eligibility, policy decisions, certification, approvals, hidden controls, Studio workflow.
2. [005.1](005.1-environment-bindings-platform-compatibility.md): bindings, platform release compatibility and evidence context.
3. [005.2](005.2-environment-release-rollout-rollback.md): releases, registry integration, local rollout and rollback.

Each is an independently verified checkpoint. The whole promotion phase is complete only after all three. Preserve earlier invariants; update tests when explicitly replacing a lifecycle assumption, never remove coverage to obtain a passing run.

## Architectural decisions

### Decision 1 — Evidence and policy decisions have different owners

Evaluation workers never approve, certify, deploy or publish. A deterministic policy service consumes authoritative database evidence. Caller-supplied metrics are not trusted. Policy evaluation performs no model calls.

Use a PromotionPolicy with immutable PromotionPolicyVersion, PolicyEvaluation with per-gate outcomes, CertificationRecord, CertificationEvent, and scoped PromotionException. Reuse PromotionRequest, PromotionReview, PromotionDecision and AuditEvent. Conceptual names may adapt to existing conventions.

A policy version contains explicit target transition/environment, risk selector, required evidence groups, allowed exact suite/dataset/evaluator identities, coverage, minimum sample count, maximum evidence age, named metric thresholds and direction, baseline requirements, required review stages, override rules and validity duration. Unknown metrics, units, selectors, unsupported operators or ambiguous policy resolution fail closed. Do not execute uploaded code or arbitrary expression strings.

Policy outcome is PASS, FAIL or INCOMPLETE. A known failing gate produces FAIL; otherwise any missing/invalid evidence produces INCOMPLETE; all required gates passing produces PASS. Gate outcomes retain missing and failing reasons independently. An unavailable judge is missing evidence, not a quality score.

### Decision 2 — Exact evidence eligibility

Require COMPLETED runs, no unresolved accounting/repair state, exact frozen target and required dataset/suite/evaluator versions, minimum coverage and samples, compatible baseline when required, and age within policy. Defaults require full required-case coverage and no execution/evaluator failures. Semantic test failures are valid evidence assessed by thresholds. Partial or zero-sample runs cannot pass.

Resolve risk from governed manifest metadata plus dependency classification, not a request parameter. For 005, registry administrators select an explicit approved policy mapping and reviewers validate the risk classification; a builder cannot downgrade risk to bypass a gate. 005.1 adds binding side-effect classification and escalation.

Store evidence content fingerprints covering authoritative relevant metrics, denominators, provenance and completion/repair generation. Task 004 reconciliation can replace metrics and QualityObservations: a run ID alone is insufficient. Revalidate fingerprints transactionally before approval, certification and later release. Coordinate with reconciliation using a documented shared lock order or durable revision protocol. Preserve previous decisions as history and append supersession/invalidation; never rewrite an old PASS into a different historical result.

### Decision 3 — Certification is an assertion with limited validity

Certification attaches to exact manifest/version digest, policy version, evidence fingerprint, approved scope, issuance, expiry and explicit assumptions. 005 certificates are scoped to the evidence/invocation context available today and are not proof of production bindings. 005.1 attaches a versioned binding-context assertion; 005.2 requires it for production release.

Recommended defaults:
- new policy publication affects new requests; an authorized activation/revocation action explicitly controls existing validity;
- corrected evidence fingerprint, revoked certificate, incompatible contract, expanded binding permissions or changed manifest blocks reuse;
- expiry blocks new promotion and release; existing serving exposure is handled explicitly in 005.2;
- dataset retirement for future use does not silently rewrite past evidence; a separate invalidation action can invalidate affected assertions.

Use an injectable clock. Validity is computed from immutable issuance plus append-only events/current revocation projection, not a periodic job alone.

### Decision 4 — Independent approval and bounded exceptions

Keep current role names and centralized permission checks. Owners request promotion; evaluators manage/run hidden certification; Super Admins approve and manage policies. Add explicit permissions rather than hard-coded role checks in routes.

Keep existing production independence excluding requester, owners captured at submission, and current owners. Extend independent approval to certification. Required review stages must be satisfied by distinct authorized reviewers as policy specifies. Preserve current any-rejection veto: a later approval does not erase a recorded rejection. A new request or explicit permitted override resolves it.

Hard non-overridable gates: immutable identity/provenance, evidence completeness/freshness, authorization, independence, severe safety violations, unsupported compatibility and side-effect permission boundaries. Only gates marked overridable may receive an exception; it records gate IDs, reason, actor, expiry, target and policy/evidence fingerprint. Production exceptions require a second independent authorized identity distinct from requester/owners and exception issuer. The exception does not turn the original failed metric into a passing metric. Audit the authorization to proceed separately.

Bootstrap DRAFT -> DEV_READY requires valid manifest and explicit review, not evaluation of a still-mutable version. Submission freezes it as today. UAT_READY and CERTIFIED require their configured evidence policies. CERTIFIED issuance and transition commit together. STAGING/PRODUCTION approvals require a valid certificate but remain lifecycle approvals until release integration in 005.2. Deprecation is an administrative retirement action, not a quality test; preserve registry retirement behavior and pending release invalidation.

Legacy decisions remain readable. Do not fabricate certificates for previously approved versions. Existing higher-stage versions need fresh evidence for new certification/release actions.

### Decision 5 — Hidden certification response shaping

Reuse hidden dataset and evaluation execution permissions; do not create a duplicate evaluator runner. Builders receive coarse pending/pass/fail/incomplete/expired status and allowed visible gate explanations. Hidden scores, thresholds, rubric text, cases, counts, artifacts and identifying error details remain restricted, including in audit payloads and policy-detail endpoints.

Default anti-probing policy: certification launches are evaluator/admin-only; at most 3 accepted requests per agent per rolling 24 hours (demo default, configurable), with caller idempotency not consuming another attempt. Count attempts across versions and identities to prevent trivial evasion. Enforce persisted atomic reservations; policy changes/reset actions are privileged and audited. Do not expose remaining hidden attempt details unless allowed by the summary policy.

## Transactions and interfaces

Use short transactions with consistent lock ordering shared with existing promotion and evaluation repair code. No provider calls under locks. Evaluate pure rules from a consistent snapshot; persist decision and audit atomically. On final approval, recheck current authorization, pending request, target/source, policy activation, evidence fingerprint, time validity, reviews and exception scope. A stale result requires a new decision.

Provide authorized APIs for policy publication/activation, request policy assessment, certification launch/status, certificate history/revocation, and exception request/approval. Reuse existing decision endpoints, enforcing gates there as well as new endpoints. Include caller-scoped idempotency and request fingerprints for creation actions, bounded pagination, typed error codes and safe response models.

Studio promotion detail should show actionable visible blockers, evidence provenance where permitted, reviewer requirements, certificate validity and history. Disable unavailable actions for usability; enforce everything in backend. Keep frontend contract drift checks.

## Local demonstration and acceptance

Seed deterministic examples: passing candidate, low quality, incomplete evidence, expired evidence, hidden certification, policy change and exception. Numeric quality thresholds are illustrative local fixtures, never universal production recommendations. Seeds are explicit and repeatable, not automatically enabled production policy.

Verify missing/partial/zero-sample/foreign-version evidence blocks; unknown metrics cannot pass; repaired evidence cannot be approved under an old fingerprint; no owner can self-certify/approve production; exceptions cannot waive hard gates; hidden content cannot leak through any new surface; simultaneous approvals issue one decision/certificate; migration preserves prior history.

## Options and evolution

A mutable score field loses provenance. A rules engine embedded in every route duplicates policy. A single permanent CERTIFIED boolean cannot represent expiry or binding assumptions. A small typed deterministic policy interpreter and immutable assertions preserve those distinctions without introducing an external policy product.

Potential scale improvements: indexed evidence selection, cached policy compilation keyed by digest, revocation projections and bounded repair events. Cache keys must include policy/evidence context and validity. Metrics: policy outcome/reason counts, stale decision rejection, time awaiting reviews, certification expiry and denied hidden attempts, without hidden labels in builder-visible telemetry.

## Interview takeaways

Explain why successful execution differs from passing quality, why approval must recheck evidence, how certification can expire while its history remains immutable, and why evaluator credentials cannot authorize promotion.

## Post-implementation record

Completed 2026-10-08. This implements offline promotion authority only; binding
compatibility, deployment, traffic, renewal and runtime enforcement are not claimed.

### Data and transaction boundaries

`005_promotion_policy` adds policy versions/activation, governed risk, request
bindings, immutable assessments, certificates/events, exceptions, idempotency
receipts and per-agent hidden launch accounting. It adds `target_digest` and
`evidence_revision` to evaluation runs. Existing runs receive an empty digest and
must be rerun to become eligible; existing decisions remain readable and grant no
certificate. The additive `005_history` migration adds `PolicyEvaluationEvent`
with a unique assessment/kind constraint and a replacement assessment reference.
Both migrations support fresh databases and upgrades; downgrade deletes their
records, so export/back up history before intentionally rolling back.

The exact enforcement is in [promotion_domain.py](../../services/studio_api/promotion_domain.py):
`assess`, `_fresh_assessment`, `authorize_approval`, `observe_assessment`,
`certificate_status` and `reserve_hidden_attempt`. `domain.decide` calls the
authority for the original decision endpoint. Policy validation/evaluation is in
[promotion_policy.py](../../services/studio_api/promotion_policy.py), and database
records are in [promotion_models.py](../../services/studio_api/promotion_models.py).

Lock order is governance singleton -> version -> request -> agent -> sorted run
IDs. Assessment, final approval, roles, risk, policy and hidden launch reservations
serialize on governance. Worker repair and grant revocation lock runs; they never
acquire governance afterward. Candidate, baseline and certificate runs are locked
together in sorted order. Workers increment evidence generation on aggregate
replacement/withdrawal; fingerprints also cover metric IDs, values, sample counts,
units, provenance, execution context, target digest and policy hash. Time is sampled
after lock waits. Final certificate issuance and transition commit together.

This coarse mutex favors explainable correctness over throughput. No provider
call runs under these locks. Measure governance lock wait and transaction duration;
consider per-agent/policy locking if sustained p95 lock waits exceed the intended
interactive response budget. That is an evolution trigger, not a measured capacity claim.

### Policy and history semantics

V1 supports exact target/risk selectors, full coverage, explicit asset identities,
AT_LEAST/AT_MOST Decimal thresholds, MEAN/SUM/P95, optional fixed compatible baseline,
age and distinct required reviews. Baselines must match dataset/suite/evaluators and
invocation configuration/execution policy. Cost policy units currently support USD
only; other observed currencies are not silently converted. Unknown metrics,
units, selectors and incomplete execution fail closed. Known failures take
precedence over missing gates without losing per-gate missingness.

Legacy JSON remains an explicitly supported DEV bootstrap format; typed manifests
are validated at creation/edit. Risk approval cannot lower declared risk or the
dependency floor (tools HIGH; data dependencies at least MEDIUM; legacy HIGH).
Requests pin the activated policy; ordinary activation changes new requests only.
Explicit revocation or invalidating activation blocks existing assertions.

New assessments append SUPERSEDED events for the previous assessment. Authorized
status/detail reads append idempotent INVALIDATED/EXPIRED assessment observations
and INVALIDATED certificate observations. Those timestamps mean first observation,
not the exact repair time. Historical gate results are never rewritten. Certificate
revocation records an event and a current projection. Expiry is computed from the
immutable deadline even without an event/job. Once observed invalid, an assertion
cannot resurrect if a revoked authority is restored. A failed transaction rolls
back its observations as well as its mutation; the next successful status read
records the invalidation. Workers never change lifecycle or certificate history.

### Interfaces and Studio

Routes live in [promotion_api.py](../../services/studio_api/promotion_api.py).
All lists use bounded offset/limit pagination (maximum 100). Creation receipts use
actor + operation + Idempotency-Key and an exact request fingerprint; permission
is checked again on replay. Hidden accepted launches count across actors/versions,
including the original evaluation submission route; default three per rolling day.

| API | Purpose |
|---|---|
| GET/POST `/promotion-policies` | Coarse list / immutable version publication |
| GET `/promotion-policies/{id}/detail` | Privileged policy document |
| POST `/promotion-policies/{id}/activate`, `/revoke` | Explicit selector activation or invalidation |
| POST `/versions/{id}/governed-risk` | Authorized risk classification |
| POST `/promotions/{id}/assess` | Persist authoritative policy assessment |
| GET `/promotions/{id}/assessments`, `/readiness` | Safe status / caller-specific final authority preview |
| GET `/policy-assessments/{id}/detail` | Allowed gates, provenance, original outcome and events |
| POST `/versions/{id}/certification-runs` | Reuse asynchronous hidden runner |
| PUT `/agents/{id}/certification-limit` | Privileged, audited rolling launch limit |
| GET `/versions/{id}/certificates` | Current validity summary |
| GET `/certificates/{id}/detail` | Privileged assertion and history |
| POST `/certificates/{id}/revoke` | Explicit revocation |
| POST `/promotion-exceptions` | Scoped soft exception |
| GET `/promotions/{id}/exceptions` | Privileged bounded expansion and action eligibility |
| POST `/promotion-exceptions/{id}/approve`, `/revoke` | Second independent approval or withdrawal |

Readiness invokes `domain.decide(..., preview=True)` without issuing a certificate
or decision. Studio disables unavailable approvals and exception self-approval,
shows required reviews to privileged readers, and removes governed legacy overrides.
Readiness is advisory; final mutation repeats every check. New hidden summaries,
errors and audit metadata omit evidence metrics/counts/thresholds. Detailed history
is privileged. `IdentityQueries` remounts data caches and local detail state on
identity changes so one account cannot inherit another account's hidden views.

Soft exceptions never change a failed metric to PASS. They require a fresh exact
assessment, complete evidence, explicit overridable gates and expiry bounded by
assessment validity. Production additionally requires a distinct independent
currently authorized second identity. Any governed rejected review remains a veto;
reject/cancel the attempt and submit a new request rather than waiving it.

### Recovery, demonstration and operational limits

After migrations and explicit admin/demo-role setup, run
`python -m services.studio_api.seed_promotion --admin-subject reviewer`.
It uses the fake deterministic adapter and normal domain authorization, never
startup auto-grants. Seven examples cover success, missing, failed, aged, hidden,
an actual scoped exception and policy replacement/revocation. Successful examples
reach PRODUCTION. The expired example waits for real evidence age instead of
backdating observations. Repeats preserve IDs/counts and resume an interruption
after the bootstrap transaction. Seeds activate selectors: use a local demo DB.

For stale evidence, reconcile/complete a fresh run and reassess a pending request;
old exception grants do not carry to the new assessment. For missing/revoked pinned
policy, close the pending request, activate a valid policy, then request again.
For expired/invalid certificates on a higher-stage version, create a fresh version
and pass the lifecycle; no certificate renewal endpoint is implemented. Do not
edit old digests/metrics/history to repair eligibility. Restore administrator access
through the established operator procedure, not by rerunning first-admin seed.

This is ordinary transactional domain logic plus append-only history, not an
event-sourced system or a cloud deployment controller. Legacy higher-stage versions
receive no retroactive certificate. Existing registry publication semantics remain
Task 003 behavior; certification does not yet withdraw serving exposure. Tasks 005.1,
005.2 and 006 must add context assertions, release eligibility and runtime checks.
Application endpoints enforce immutability; direct database operators remain trusted.

### Observed validation

Full suites completed during the closure run; results inspected 2026-10-08:
- `.venv/Scripts/python.exe -m pytest -q`: **149 passed, 20 skipped** on SQLite;
  skips are PostgreSQL-only concurrency checks.
- Same command with `TEST_DATABASE_URL` pointing to local PostgreSQL 17:
  **169 passed, no skips**. Includes migration round-trip, upgrade preservation and
  Alembic model drift checks. Both runs reported two dependency deprecation warnings.
- `npm.cmd test --prefix apps/studio_web`: **15 passed**.
- `npm.cmd run build --prefix apps/studio_web`: typecheck and production build passed.
- `docker compose config --quiet`: passed on retry 2026-10-08 after a temporary
  approval-service usage-limit rejection; no Compose changes were needed.
- `git diff --check`: passed. Local results do not claim remote CI or cloud validation.

Evidence: [policy tests](../../services/studio_api/tests/test_promotion_policy.py),
[closure tests](../../services/studio_api/tests/test_promotion_closure.py),
[migration tests](../../services/studio_api/tests/test_migrations.py),
[frontend tests](../../apps/studio_web/src/test/promotion.test.tsx), and the
[OpenAPI contract](../../apps/studio_web/src/api/openapi-contract.json).
The worked race, named tests, alternatives and exercises are in
[learning chapter 9](../system-design-agent-mapping/09-policy-certification-decisions/README.md).
