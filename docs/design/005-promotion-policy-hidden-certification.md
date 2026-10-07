# Task 005 Design — Promotion Policy and Hidden Certification

Status: IN PROGRESS; partial implementation checkpoint, not complete.
See the companion prompt for verified test results and the ordered resume checklist.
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

Checkpoint 2026-10-07: backend policy/certification services, migration, Studio views,
deterministic seeds and initial tests are implemented. PostgreSQL (152 tests),
SQLite (137 passed, 15 skipped), frontend tests (8), typecheck/build and Compose
validation passed. A separate new seed repeatability test passed on SQLite.
The companion prompt records the exact scope and remaining acceptance gaps.

The full implementation record is still pending: document migrations, actual APIs,
deviations, operational recovery and limitations after closing the resume checklist.
Do not mark DONE based on this checkpoint.
