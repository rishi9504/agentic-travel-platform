# SuperAgentStudio — Complete Architecture and Design Handbook Through 005.1

Updated 2026-10-14. Learning checkpoint: **Task 005.1**, implementation commit
`9ed93b0d75166cfb0905f6b849afc2df6a217344`.

This is the single-page reading edition: an integrated explanation first, followed by the
full architecture, evaluation designs, decision records and learning chapters for this
checkpoint. You can read the material here without opening a chain of separate documents.

The live repository has subsequently completed the local 005.2 release slice. This handbook
deliberately stops at 005.1. “Future” in its checkpoint sources means future **at that checkpoint**.
Use [the current task index](../codex/README.md) for current project status. Historical design
proposals and intermediate implementation records are retained for their reasoning; the
latest implementation record within the checkpoint takes precedence over an earlier proposal.

## Contents

- [1. What we have built](#1-what-we-have-built)
- [2. The architecture and its boundaries](#2-the-architecture-and-its-boundaries)
- [3. Follow one agent through the system](#3-follow-one-agent-through-the-system)
- [4. The decisions and why we chose them](#4-the-decisions-and-why-we-chose-them)
- [5. Long-running evaluation, from submission to recovery](#5-long-running-evaluation-from-submission-to-recovery)
- [6. Promotion is a decision over evidence](#6-promotion-is-a-decision-over-evidence)
- [7. Environment bindings and platform compatibility](#7-environment-bindings-and-platform-compatibility)
- [8. Failure walkthroughs and learning exercises](#8-failure-walkthroughs-and-learning-exercises)
- [9. Verification, limits and what comes next](#9-verification-limits-and-what-comes-next)
- [10. Complete checkpoint source reader](#10-complete-checkpoint-source-reader)

## 1. What we have built

Our learning objective is to explain the engineering behind an agent platform: who can change
it, what was evaluated, what survives failure, and why an approval remains trustworthy.
Generating code is only part of that work.

| Stage | Delivered through this checkpoint | Why it matters |
|---|---|---|
| 001–002 | Studio lifecycle, scoped authorization, reviews and audit | Makes ownership and decisions explicit |
| 003 | Typed manifests and environment-scoped capability registry | Separates logical behavior from deployment addresses |
| 003.5 | Studio interface and development authentication | Makes workflows inspectable; development identity is not a production identity provider |
| 004 | Versioned evaluation assets, background work, evidence and metrics | Records what actually happened |
| 004.1 | Durable execution authority, credential interface, materialization and recovery | Work outlives browsers and short-lived tokens |
| 004.2–004.3 | Fencing, fairness, accounting, admission and adversarial closure | Makes correctness hold across competing workers and retries |
| 005 | Versioned promotion policy, hidden certification and independent approval | Converts evidence into bounded eligibility |
| 005.1 | Immutable environment context and certification assertions | Checks whether evidence applies to a particular dependency/platform configuration |

This checkpoint does not include live Super Agent orchestration, a functioning travel product,
real cloud deployment or remote tool enforcement.

## 2. The architecture and its boundaries

**High-level design (HLD)** describes responsibilities and their communication.
**Low-level design (LLD)** describes records, functions, transactions and state transitions.

Studio is the **control plane**: it authors, evaluates and governs. The planned Super Agent
is the **runtime plane**: it will serve requests using approved capabilities. The travel
application is the **product plane**: it will present planning and journey features to users.

These are logical boundaries first. One machine can host multiple components, but sharing a
database or host means sharing a failure domain. Separate names do not create independent availability.

```mermaid
flowchart TD
    S["Studio control plane"] --> V["Frozen versions and manifests"]
    V --> E["Evaluation evidence"]
    E --> P["Policy and independent approval"]
    V --> B["Environment and platform context"]
    B --> P
    P --> C["Certificate and context assertion"]
    C -. "Later consumption" .-> R["Release and runtime"]
```

The database is the durable authority for records and transactions. Large artifacts sit behind
a storage interface. Invokers, evaluators and credential providers sit behind adapters.
External calls run outside database transactions so a slow provider does not hold approval or
worker locks. This is **ports and adapters** in concrete terms: domain rules depend on a
contract, while provider-specific behavior belongs in its implementation.

## 3. Follow one agent through the system

Imagine a travel assistant that uses a places search tool and a ticket tool.

1. A builder edits a draft manifest containing instructions, abstract model configuration,
   contracts and logical dependencies. It contains no physical endpoint or secret.
2. Submission freezes that version. A rejected request preserves the frozen version and
   its audit trail; changing behavior requires a new version. A clone interface or Git-style
   merge is not implied by versioning.
3. Evaluation pins the target, dataset, suite, evaluators and execution configuration.
   Workers checkpoint target output and individual judge results.
4. A policy assessment reads authoritative evidence. It can pass, fail or be incomplete.
   Completing all work does not imply that quality passed.
5. Required independent reviews and final approval recheck current evidence, authority and
   validity. Certification identifies an exact claim, not a permanent badge.
6. An administrator publishes the environment's binding set and selects exact Studio/runtime
   releases. New context evaluations prove behavior against that selected revision.
7. A separate context assertion links the original certificate with eligible context evidence.
   Bound staging/production policies recheck that assertion at approval.

Through 005.1, a lifecycle label such as PRODUCTION is not evidence that anything has been
deployed or is serving customers. Release and serving eligibility require additional mechanisms.

## 4. The decisions and why we chose them

| Problem | Selected mechanism and benefit | Alternative and trade-off | System design connection |
|---|---|---|---|
| Tested behavior can change after review | Freeze evidence-bearing versions; pin manifests and inputs | Mutable records plus audit need reliable historical reconstruction; immutable versions increase storage | Reproducible builds, model registries, content identity |
| Permissions change after login | Read persisted scoped permissions at the backend | Long-lived role claims in tokens become stale; database checks add reads | Authorization versus authentication, least privilege |
| An owner can approve their own risk | Independent reviews and final approval checks | One administrator flag is simpler but loses separation of duties | Workflow authorization and audit |
| Registry grows beyond prompt capacity | Structured candidate retrieval before model planning | Full-catalog prompts are simple for tiny catalogs; retrieval introduces recall risk | Search candidate generation and ranking |
| Evaluations outlive a request | Persist runs/cases; lease work; checkpoint and reconcile | In-memory background tasks lose accepted work after process death | Durable jobs and at-least-once delivery |
| Old workers resume after takeover | Fence commits using current ownership | A lease alone cannot reject a late writer | Concurrency control and stale-writer prevention |
| Provider capacity is shared | Reserve request, token and concurrency capacity before physical calls | Fixed batches and retries alone can overload providers; coordination costs state | Admission control and backpressure |
| One run monopolizes the queue | Persist fairness ordering over runnable runs | Fixed first-N scans can hide other work | Scheduling, noisy-neighbor control |
| Completion becomes quadratic | Transactional counters; bounded repair; final aggregation | Recounting all cases after every result is simpler but grows poorly | Incremental computation and hot-path complexity |
| Evidence passes one policy but not another | Versioned typed deterministic policy interpreter | Scattered conditionals are hard to audit; arbitrary expressions add execution risk | Declarative policy and schema evolution |
| Evidence changes after a passing screen | Recheck fingerprints under locks at final approval | Trusting a cached assessment creates a stale-check race | Time-of-check/time-of-use correctness |
| Same agent reaches different services | Immutable environment bindings and assurance records | Hard-coded endpoints mix behavior with deployment identity | Indirection and configuration management |
| Studio and runtime upgrade independently | Pin artifact digests and explicit supported contracts | Comparing tag strings cannot establish schema compatibility | Expand–migrate–contract |
| Several governance actors race | Shared governance lock, total lock order and generation checks | Finer-grained locks improve concurrency but complicate correctness | Serialization and optimistic concurrency |

The governance lock is intentionally coarse. It makes the first correct implementation easier
to explain and test, at the cost of cross-agent write contention. Measure lock wait and decision
latency before introducing per-agent locks. A redesign must preserve a documented lock order.

## 5. Long-running evaluation, from submission to recovery

The browser authenticates a request to create work. The worker executes using a bounded
service grant and credential-provider interface. Closing the browser does not cancel a run.
Cancellation and grant revocation are explicit operations.

The API commits the accepted run and returns its identifier. Dataset materialization creates
cases in resumable pages. A worker claims work, commits its lease, makes an external call,
then checkpoints only if its ownership and fence still match. Saved target output can be
reused when retrying a missing evaluator. It is wasteful and potentially misleading to rerun
a stochastic target because one judge timed out.

Three identities are deliberately different:

| Identity | What it controls |
|---|---|
| Logical invocation | Stable across safe retries |
| Physical attempt | Each actual request consumes quota and has correlation metadata |
| Accepted evidence | Written once logically behind the current fence |

Suppose 800 questions use one target invocation and three external judges each. Ignoring retries,
that is 3,200 physical requests, potentially distributed across different provider/model quotas.
“Batch size 10” is not a quota strategy. Requests Per Minute (RPM), Tokens Per Minute (TPM),
concurrent calls, deadlines and budgets all matter. An authentication refresh that retries a call
also needs fresh physical-call admission.

Persisting a future `not_before` releases worker capacity while work waits. The scheduler skips
runs that cannot yield work now. Reconciliation separately targets expired leases, cancellation,
unaccounted terminal work and missing aggregates. Normal completion uses counters; repair can
perform bounded integrity work without making every completion scan the full run.

Your proposed object storage + queue + Bedrock + results platform fits the adapter boundaries:
Amazon Simple Storage Service (S3) can store artifacts, and Amazon Simple Queue Service (SQS)
can later replace queue transport. Through this checkpoint, the implementation uses PostgreSQL
dispatch and local artifact storage with deterministic/fake provider adapters. Bedrock and
LangSmith are not claimed live integrations. An observability vendor may mirror traces, but
promotion evidence must retain explicit provenance and authority in our own domain.

The rate coordinator and credential cache remain local adapters. Multiple processes do not
magically share provider capacity. A future shared limiter is necessary for that guarantee.
A fence prevents late evidence commits; it cannot undo a real ticket already created remotely.
Downstream idempotency and transport cancellation remain separate enforcement responsibilities.

## 6. Promotion is a decision over evidence

Evaluation answers “what happened?” Policy answers “does it satisfy this version of our rules?”
Approval answers “does an authorized, independent actor permit the transition?” Keeping these
separate prevents a judge model or worker from gaining deployment authority.

Policies name exact evidence assets, dimensions, thresholds, sample requirements and freshness.
Missing evidence must not become a passing score. Safety and provenance are not interchangeable
with average quality. Soft exceptions bind exact gates, an assessment fingerprint and an expiry;
they preserve the original FAIL. Production exceptions need a second independent current authority.

A final approval transaction reacquires the relevant locks and checks evidence, policy, reviewers,
exceptions, time and certification. It does not trust a browser's readiness response. The readiness
endpoint previews authority; it cannot reserve future permission.

Original assessments retain their outcomes. Supersession/invalidation observations and certificate
revocation preserve history. For Task 005, observed invalidation cannot silently resurrect when
authority returns. Observation timestamps indicate when invalidity was recorded, not necessarily
when the underlying change first occurred. This is transactional domain state plus append-only
history, **not full event sourcing**.

Hidden certification is an information-flow boundary. Restricted users receive safe summaries.
Removing a button cannot protect evidence already sent to the browser. Backend filtering, safe
errors/audit payloads and identity-specific frontend caches all contribute.

## 7. Environment bindings and platform compatibility

Model Context Protocol (MCP) is the tool integration boundary discussed in this project.
A staging application does not automatically have permission to call a production dependency.
Network reachability and authorization are different questions.

A manifest names a logical dependency. A published binding records its environment, allowed
operations, side-effect class, contract and non-secret references. Binding sets and platform
selections create an exact execution context.

| Example | Checkpoint rule | Why |
|---|---|---|
| Nonproduction ticket creation | Cannot target a production write dependency | A staging request must not create a real customer ticket |
| Shared production retrieval | Requires explicit data authorization, scope and freshness evidence | Read-only access still exposes protected documents |
| Equivalent service | Requires privileged, unexpired equivalence attestation | Similar names or schemas do not prove equivalent behavior |
| Production writes | Require appropriate assurance, enforcement and production-test evidence plus bounded write policy | Local declarations alone cannot establish safe effects |
| Runtime upgrade | Check supported manifest/contracts and enabled capabilities | A newer tag need not understand a newer schema |

Actual remote Identity and Access Management (IAM), secret resolution, network provisioning and
MCP transport are absent here. Recorded attestations describe required assurance; fake execution
does not verify a remote team's access controls.

An environment selection uses an expected generation. If two administrators both read generation
4, only one can publish generation 5; the other must reread and decide again. Runs pin the selected
revision and never resolve “latest” mid-execution. Historical evaluation can retain an old revision,
but current approval requires the current selection.

The implementation uses existing **agent scope**, not a newly invented tenant/project system.
A future multi-tenant model needs an explicit authorization migration.

There are two different assertions: the offline certificate and the environment-context assertion.
The latter needs fresh exact-context evidence and cannot be manufactured from historical runs
with missing context. Its expiry is bounded by evidence, certificate, attestation and data validity.

A notable implemented trade-off: context invalidation is computed, and restored authority can restore
validity if exact evidence/revision remain intact. Explicit revocation persists. This differs from
Task 005's observed permanent invalidation and must be accounted for by later release consumers.

## 8. Failure walkthroughs and learning exercises

### A. Worker takeover

Worker A saves the target answer, then stalls during a judge call. Its lease expires. Worker B
claims with a new fence and completes missing work. A returns late.

**Expected:** A cannot commit; B can reuse the checkpointed target response. Neither the fence nor
the checkpoint guarantees that an external service performed only one side effect.

Inspect `_owned`, `heartbeat`, `_checkpoint_execution` in
[the worker](../services/studio_api/evaluation_worker.py), and
`test_postgres_materializer_lease_takeover_fences_stale_owner` in
[closure tests](../services/studio_api/tests/test_evaluation_closure.py).

### B. Evidence repair races approval

An assessment passes. Aggregate repair replaces evidence before approval finishes.

**Expected:** the original PASS remains historical evidence, but stale evidence cannot authorize
approval. The final transaction checks current fingerprints under run locks. Reassess repaired evidence.

Inspect `_fresh_assessment` and `authorize_approval` in
[promotion_domain.py](../services/studio_api/promotion_domain.py), plus
`test_invalidation_history_is_append_only_and_idempotent` in
[promotion closure tests](../services/studio_api/tests/test_promotion_closure.py).

### C. A binding changes after staging assessment

Generation 1 permits ticket creation. An administrator selects generation 2 with additional operations.

**Expected:** the old run retains generation 1. The old assessment cannot approve generation 2.
New context evidence and an assertion are required.

Inspect `select_environment`, `resolve`, `issue_assertion`, `assertion_valid` in
[binding_domain.py](../services/studio_api/binding_domain.py), and
`test_concurrent_context_change_blocks_waiting_approval` in
[binding tests](../services/studio_api/tests/test_bindings.py).

### D. Learn to defend the trade-off

1. Why not start with Kafka? **Answer:** durable independent cases do not yet require a replayable
   multi-consumer stream; PostgreSQL proves transaction and recovery semantics with fewer components.
2. Does freezing guarantee identical model output? **Answer:** no; it stabilizes tested inputs and
   provenance, not stochastic generation or every external provider behavior.
3. Why not copy every retrieval index? **Answer:** authorized read-only sharing may meet the need;
   copies add cost and can drift, while shared access still requires explicit scope and freshness.
4. Why can an administrator be denied approval? **Answer:** permission and independence are separate.
5. When should the queue or locks change? **Answer:** measured queue delay, database contention,
   governance lock wait or operational isolation requirements must justify the added machinery.

## 9. Verification, limits and what comes next

The following are recorded checkpoint results, not new test runs performed for this documentation edit.

| Checkpoint | PostgreSQL | SQLite | Frontend |
|---|---|---|---|
| 004.3 | 121 passed | 109 passed, 12 skipped | 8 passed |
| 005 | 169 passed | 149 passed, 20 skipped | 15 passed |
| 005.1 | 197 passed; 10 subsequent focused checks | 174 passed, 23 skipped; 7 subsequent focused checks | 19 passed |

Focused checks overlap existing coverage; do not add these numbers into a new full-suite count.
The 005.1 implementation record also covers migration drift, populated upgrade preservation,
binding races, type checking, build and Compose validation.
[CI for the 005.1 checkpoint](https://github.com/rishi9504/agentic-travel-platform/actions/runs/37899575887)
was verified successful in the project review.

Through 005.1, these remain outside the guarantee: cluster-wide quota coordination, live provider
credentials, external MCP enforcement, deployment, traffic routing, runtime orchestration,
online evaluation and the travel product. At this checkpoint, 005.2 is the next release step;
the live repository has since implemented its local simulation. Do not equate a local readiness
record with verified remote traffic.

After the original app plan, the discussed system-design labs can study URL shorteners,
ride dispatch and similar interview problems. Those are future learning extensions, not
requirements retroactively inserted into 005.1.

## 10. Complete checkpoint source reader

The following full-text sources are pinned to the 005.1 commit. Links inside them open that
same historical revision, so future changes cannot silently alter the explanation. Intermediate
004/004.1/004.2 records intentionally retain the design evolution; use 004.3 for final evaluation
behavior. Architecture descriptions of runtime/travel remain target designs.

The reader includes architecture notes, all six evaluation/promotion design notes through 005.1,
the four applicable Architecture Decision Records (ADRs), learning chapters 1–10, the discussion
ledger and documentation contract. Task prompts and indexes are navigation/implementation aids;
their canonical links remain available. ADR 004 and chapters 11–12 concern later work and are
excluded from this checkpoint compilation.

- [Source 01 — docs/adrs/001-evidence-and-policy.md](#source-01)
- [Source 02 — docs/adrs/002-versioned-policy-interpreter.md](#source-02)
- [Source 03 — docs/adrs/003-certification-snapshot-validity.md](#source-03)
- [Source 04 — docs/adrs/005-immutable-environment-context.md](#source-04)
- [Source 05 — docs/architecture/00-system-overview.md](#source-05)
- [Source 06 — docs/architecture/01-studio.md](#source-06)
- [Source 07 — docs/architecture/02-super-agent.md](#source-07)
- [Source 08 — docs/architecture/03-travel-experience.md](#source-08)
- [Source 09 — docs/architecture/04-promotion-environments.md](#source-09)
- [Source 10 — docs/architecture/05-rbac.md](#source-10)
- [Source 11 — docs/architecture/06-capability-registry-routing.md](#source-11)
- [Source 12 — docs/architecture/07-roadmap.md](#source-12)
- [Source 13 — docs/design/004-evaluation-platform.md](#source-13)
- [Source 14 — docs/design/004.1-evaluation-correctness-and-scale-hardening.md](#source-14)
- [Source 15 — docs/design/004.2-evaluation-distributed-correctness-closure.md](#source-15)
- [Source 16 — docs/design/004.3-evaluation-closure-verification.md](#source-16)
- [Source 17 — docs/design/005-promotion-policy-hidden-certification.md](#source-17)
- [Source 18 — docs/design/005.1-environment-bindings-platform-compatibility.md](#source-18)
- [Source 19 — docs/learning-documentation-contract.md](#source-19)
- [Source 20 — docs/project-context.md](#source-20)
- [Source 21 — docs/system-design-agent-mapping/01-control-plane-runtime-plane/README.md](#source-21)
- [Source 22 — docs/system-design-agent-mapping/02-immutable-artifacts-lifecycle/README.md](#source-22)
- [Source 23 — docs/system-design-agent-mapping/03-authorization-and-promotion/README.md](#source-23)
- [Source 24 — docs/system-design-agent-mapping/04-capability-registry-routing/README.md](#source-24)
- [Source 25 — docs/system-design-agent-mapping/05-evaluation-as-evidence/README.md](#source-25)
- [Source 26 — docs/system-design-agent-mapping/06-durable-async-execution/README.md](#source-26)
- [Source 27 — docs/system-design-agent-mapping/07-deployment-and-scale-evolution/README.md](#source-27)
- [Source 28 — docs/system-design-agent-mapping/08-backpressure-fairness-reconciliation/README.md](#source-28)
- [Source 29 — docs/system-design-agent-mapping/09-policy-certification-decisions/README.md](#source-29)
- [Source 30 — docs/system-design-agent-mapping/10-environment-bindings-compatibility/README.md](#source-30)


---

## Source 01

**docs/adrs/001-evidence-and-policy.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/adrs/001-evidence-and-policy.md)

### Evidence production and policy authority

Date: 2026-09-27
Status: Implemented through Task 005 for offline evidence and independently approved certification.

#### Context
Evaluators report observations but cannot grant deployment authority. A passed run has meaning only relative to a risk/environment policy.

#### Decision
Keep immutable evaluation provenance and use a deterministic versioned policy assessment followed by independently authorized approval.

#### Alternatives
Automatic promotion from evaluator callback couples provider availability and model judgment to authorization. Route-local threshold checks duplicate rules.

#### Consequences
Clear authority and reproducible decisions; more records and explicit handling of missing/stale evidence.

#### Verification and limits
An evaluator failure remains missing evidence. Test the old approval endpoint as well as new policy APIs.

`domain.decide` calls `promotion_domain.authorize_approval`; the worker only
produces/reconciles evidence. `test_readiness_uses_final_authority_without_issuing_certificate`
proves that a readiness preview cannot issue a certificate. The original decision
endpoint remains protected, including independent owner/requester checks.

Failure exercise: run an evaluator successfully while leaving required evidence
incomplete. Can its callback certify? **No:** `promotion_policy.evaluate` returns
INCOMPLETE and only independently authorized final approval may issue a certificate.
An external policy service would become useful if independently administered rule
domains require distribution; it adds a deployment dependency unnecessary for v1.

Observed closure: 169 PostgreSQL tests, 149 SQLite passed / 20 skipped, 15 frontend
tests passed. Source/tests, commands and offline limits are linked in the
[implementation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md#post-implementation-record)
and [worked lesson](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md).



---

## Source 02

**docs/adrs/002-versioned-policy-interpreter.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/adrs/002-versioned-policy-interpreter.md)

### Versioned typed rules instead of scattered lifecycle checks

Date: 2026-09-27
Status: Implemented in Task 005 for offline lifecycle approval; release/rollback consumers remain deferred.

#### Context
Approve, certify, publish and rollback must agree about evidence and exceptions.

#### Decision
Use a restricted typed policy schema, exact immutable versions, explicit activation and PASS/FAIL/INCOMPLETE outcomes. Reject unknown inputs/operators.

#### Alternatives
Arbitrary code is flexible but difficult to govern. An external policy engine adds deployment/administration cost before we need distributed policy ownership.

#### Consequences
Deterministic explainable assessment and auditable evolution; policy schema migrations and activation semantics require care.

#### Verification and limits
Preserve historical decisions when rules change. Recheck active policy and evidence at mutation time.

`PolicyDocument`/`evaluate` in `promotion_policy.py` restrict rules to exact
identities, Decimal thresholds, supported units/aggregations and full coverage.
`publish_policy`, `activate_policy` and `bind_request` pin immutable policy versions.
`test_policy_activation_pins_requests_and_rejects_unknown_metrics` and
`test_unknown_currency_and_safety_override_fail_closed` exercise those boundaries.

Failure exercise: publish a stricter policy after an existing request was assessed.
Does that silently change the old decision? **No:** activation normally applies to
new requests; explicit revocation/invalidation blocks old assertions. This avoids
rewriting history, at the cost of managing explicit activation/revocation operations.
V1 deliberately narrows the proposal to exact risk selectors, full coverage and USD
cost gates. Introduce broader rule operators only when an approved real policy needs
them and their provenance/compatibility semantics can be tested.

Observed closure: 169 PostgreSQL tests, 149 SQLite passed / 20 skipped, 15 frontend
tests passed. Details and source links:
[implementation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md#post-implementation-record),
[worked lesson](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md).



---

## Source 03

**docs/adrs/003-certification-snapshot-validity.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/adrs/003-certification-snapshot-validity.md)

### Immutable certification assertion with current validity

Date: 2026-09-27
Status: Implemented OFFLINE_V1 in 005; separate binding-context assertions implemented in 005.1.

#### Context
Permanent CERTIFIED status cannot express which dependencies were tested, expiry or changed permissions.

#### Decision
Bind assertion to exact target/policy/evidence and scoped context. Preserve issuance and append revocation/invalidation; validate current eligibility before reuse.

#### Alternatives
Live recomputation alone loses yesterday's explanation. A permanent boolean accepts stale assumptions. Mutating an issued certificate obscures history.

#### Consequences
Stable historical account plus revocation; extra context versions and validity checks.

#### Verification and limits
A repaired aggregate or expanded tool permission changes eligibility even when the agent version ID is unchanged.

`_fresh_assessment`, `certificate_status` and `observe_assessment` in
`promotion_domain.py` bind and recheck the assertion. `PolicyEvaluationEvent` records
supersession/invalidation; `CertificationEvent` records issuance/revocation and
observed invalidation. Original gate results remain immutable. Read observations
are serialized and idempotent; timestamps describe detection rather than the
underlying repair instant. Expiry is checked synchronously without requiring a job.

Failure exercise: repair a certified run, inspect certificate status twice, then
restore the previous permission. **Expected:** the historical PASS remains, one
invalidation observation exists, and the invalidated certificate does not resurrect.
See `test_invalidation_history_is_append_only_and_idempotent` and
`test_observed_certificate_invalidation_cannot_resurrect_after_authority_restored`.
This trades status-read writes and a global governance mutex for durable explanation;
measure lock waits before introducing finer-grained locking or a separate observer.

Observed closure: 169 PostgreSQL tests, 149 SQLite passed / 20 skipped, 15 frontend
tests passed. No certificate renewal, deployment or traffic enforcement is claimed.
Source/test links and recovery:
[implementation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md#post-implementation-record),
[worked lesson](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md).


#### Binding context extension in 005.1

`binding_domain.issue_assertion` consumes the original certificate and exact completed
context evidence, creating a separate `CertificationContextAssertion`. It never adds context
to old NULL-context runs. `assertion_valid` rechecks evidence, current selected revision,
attestation and issuer authority/independence, and expiry. BOUND_V1 final approval requires
this claim for STAGING/PRODUCTION. Revocation persists; computed context INVALIDATED status
has no permanent observation, so it differs from the original certificate's durable
invalidation history. See [ADR 005](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/adrs/005-immutable-environment-context.md) for the rationale,
race tests and external enforcement boundary.



---

## Source 04

**docs/adrs/005-immutable-environment-context.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/adrs/005-immutable-environment-context.md)

### Immutable environment context with explicit platform selection

Date: 2026-10-09
Status: Implemented control-plane in 005.1; external enforcement deferred.

#### Problem and decision

An unchanged agent can create a sandbox ticket or a production ticket depending on its
identity, endpoint and operations. Certification therefore needs more than an agent hash.
Use immutable environment binding/set versions and independently registered Studio/runtime
artifact digests. `select_environment` appends a revision and atomically compares the expected
generation under governance. Supported schema/contract ranges and capabilities establish
compatibility; a tag or main commit never changes the selection automatically.

`submit_run` pins a safe snapshot. `issue_assertion` consumes a current certificate and
exact newly completed context evidence. BOUND_V1 approval rechecks the selected revision,
attestation/issuer authority, evidence and expiry with sorted run locks. The existing agent
is the isolation boundary until a tenant/project model exists. Privileged reference details
remain separate from logical views. Writes require bounded policies and recorded downstream
idempotency assurance; only a fake adapter currently simulates their limits.

#### Alternatives and consequences

Mutable records lose the tested scope; latest lookup makes queued runs nondeterministic;
hard-coded endpoints couple the artifact to deployment identity. Immutable indirection adds
configuration storage, expiry failures and governance-lock contention but preserves a
reviewable historical account. Global serialization is a deliberate initial correctness
choice. Shard when measured p95 lock wait exceeds the decision-latency budget, preserving a
total lock order and repeating the races. Independent selections can intentionally be
incompatible; validation prevents them from becoming eligible evidence.

#### Failure drill and verification

Assess generation 1, select create+update at generation 2, then approve. Expected:
ASSESSMENT_STALE, historical PASS retained and lifecycle unchanged. Exercise: revoke
DATA_AUTHORIZATION on a shared read-only production index. Expected: assurance blocker;
search-only authority alone does not establish document access.

Actual symbols: `binding_domain.resolve`, `select_environment`, `issue_assertion`,
`assertion_valid`; `evaluation_domain.submit_run`; `promotion_domain.authorize_approval`.
Tests: `test_concurrent_environment_selection_has_one_winner`,
`test_concurrent_context_change_blocks_waiting_approval`,
`test_evaluation_pins_context_and_fake_enforces_operations`,
`test_upgrade_preserves_populated_offline_evidence_and_certificate` in
[the binding suite](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_bindings.py).
Results and boundaries: [implementation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md#final-local-validation).

OFFLINE_V1 history is preserved with absent context, never upgraded into a binding claim.
A context assertion is separate from its original certificate. Revocation persists, while
INVALIDATED context status is recomputed and has no durable observation record.
Network/IAM provisioning, secret resolution, real MCP access, remote idempotency and runtime
traffic enforcement are deferred; fixture attestations are simulated evidence. 005.2 must
consume this validity contract before authorizing releases.



---

## Source 05

**docs/architecture/00-system-overview.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/00-system-overview.md)

### System Overview

**Status:** This diagram is the target architecture. Studio/registry/evaluation foundations, offline policy certification and environment context exist through 005.1; release execution, runtime orchestration, online evaluation and travel integration remain planned. See the task index for status.

```mermaid
flowchart LR
    B[Builders] --> S[Studio / Control Plane]
    S -->|Certified capability manifests| R[(Production Registry)]
    U[End User] --> T[Travel Experience]
    T --> SA[Super Agent / Runtime Plane]
    SA --> R
    SA --> A1[Expert Agents]
    SA --> M[MCP Tools]
    SA --> D[Data Sources]
    A1 --> M
    A1 --> D
    SA --> O[Online Evaluation + Observability]
    O --> S
```

#### Studio
Control plane for authoring, versioning, evaluating, certifying and promoting agents, MCP tools and data sources.

#### Super Agent
Runtime orchestrator. It discovers certified capabilities and decides between direct response, direct tool use, one expert agent, or a multi-step workflow.

#### Travel Experience
End-user product providing trip planning and a live journey companion.

#### Control-plane/runtime-plane contract

Studio publishes immutable, certified capability manifests into an environment-specific registry. Runtime components resolve capabilities through the registry rather than embedding physical endpoints.



---

## Source 06

**docs/architecture/01-studio.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/01-studio.md)

### Studio control plane

#### Current status and historical scope

Tasks 001–004.3 implement Studio, registry and durable evaluation foundations. The bootstrap decisions below describe the original lifecycle model; policy-driven certification and environment release records are specified in Tasks 005–005.2. Follow the [task index](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/README.md) for current implementation status.


The Studio control plane is a Python 3.12+ FastAPI service backed by PostgreSQL,
SQLAlchemy 2.x and Alembic. Routes validate HTTP inputs; `domain.py` owns promotion,
immutability, ownership and approval rules. Each request uses one database
transaction so a state change and its audit event commit or roll back together.

#### Bootstrap decisions

- Agent metadata holds name, description and owner. Version `configuration` holds
  all behavior-defining data: prompts, model settings, tools, data bindings and
  routing metadata. Runtime configuration must never be stored in agent metadata.
- Version numbers are allocated under a parent-agent row lock. Submission and
  decisions lock the version, serializing concurrent promotion attempts.
- The explicit state sequence is DRAFT -> DEV_READY -> UAT_READY -> CERTIFIED ->
  STAGING -> PRODUCTION -> DEPRECATED. CERTIFIED is a manual admin attestation in
  this bootstrap; the evaluation engine was not part of Task 001. Task 004 subsequently implemented evidence production; automated certification policy remains Task 005.
- First submission permanently freezes configuration, even after rejection,
  cancellation or expiration. A new version is required for behavioral changes.
- Requests move from PENDING to one terminal workflow status; the version moves
  only on approval. A rejected attempt can be retried with a new request.
- A configured admin decides approvals, rejections and explicit expiration.
  Requesters may cancel their own pending requests. Production approval must be
  by an admin who is neither the agent owner nor the requester.
- Agent deletion archives the record. Only never-submitted versions can be
  deleted. Promotion decisions and audit events have no update/delete API.
- Lifecycle state represents promotion eligibility in this bootstrap. Publishing
  environment bindings and certified manifests belongs to the later registry work;
  approval here does not deploy an agent or invoke a runtime.

#### Current identity boundary (Task 002)

`STUDIO_API_TOKENS` maps bearer tokens to names only. Persisted, resource-scoped
assignments supply authority through `authorization.py`. Names in tokens do not
automatically grant access to Studio. Compose supplies local demonstration tokens
on loopback ports; a one-shot CLI seeds the first administrator explicitly.

Stage reviews are distinct from final decisions. See [RBAC](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/05-rbac.md) for the
implemented role matrix, migration path, review policy and separation of duties.
Task 003 adds validated Agent Manifests and registry publication while preserving
this authorization boundary. Task 004 subsequently adds evaluation execution and evidence. Automated promotion policy/expiry belongs to 005; Super Agent runtime execution remains deferred.

#### Agent version content (Task 003)

`Agent` and `AgentVersion` remain authoritative for identity, version number,
lifecycle, frozen state, ownership and timestamps. A version now has an explicit
`content_format`. Existing rows remain `LEGACY_CONFIGURATION` and preserve their
opaque JSON verbatim. They can continue through the existing promotion workflow,
but cannot be published to a capability registry.

New authoring should use `AGENT_MANIFEST`. Its behavior document is stored in the
one-to-one `agent_manifests` table with an independent schema version. Version 1 is
validated by the provider-neutral Pydantic contract in `manifest.py`; unknown
schema versions and physical dependency URLs are rejected. API manifest responses
compose the authoritative agent/version identity and lifecycle with this document,
so conflicting identity or state copies are never persisted in the manifest.


#### Environment context (Task 005.1)

Physical dependency references live in privileged immutable `EnvironmentBindingVersion`
records, outside manifests. Agent/environment-scoped binding sets and independently pinned
Studio/runtime `PlatformRelease` digests are selected through generation-checked revisions.
`binding_domain.resolve` checks exact logical dependencies, supported ranges/capabilities,
governed risk, operation/data scopes and current recorded assurance. Evaluations pin safe
snapshots through the existing invocation envelope; the local fake adapter simulates allowed
operations and bounded write counts. It does not resolve secrets or call a remote service.

`CertificationContextAssertion` consumes the existing certificate plus context-bound evidence.
BOUND_V1 promotion approval rechecks it in the governance/version/run transaction; OFFLINE_V1
history remains explicitly offline. Binding views omit physical references, while detail
reads and administration have separate permissions. There is no tenant/project model;
existing agent scope is the isolation boundary. See the [implementation and lock record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record)
and [worked binding lesson](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/10-environment-bindings-compatibility/README.md).
Release/deployment execution remains Task 005.2; remote authorization and traffic enforcement
need external adapters.



---

## Source 07

**docs/architecture/02-super-agent.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/02-super-agent.md)

### Super Agent — Runtime Plane

**Status:** Target architecture for Task 006; runtime execution is not implemented at this documentation baseline. Learn the pattern choices in chapter 12 of the system design mapping.

```mermaid
flowchart TB
    U[User Request] --> RP[Request Processing]
    RP --> QC[Query Classification]
    QC --> IE[Intent and Entity Extraction]
    IE --> CR[Capability Retrieval]
    CR --> P[Planner and Router]
    P --> X[Execution Engine]
    X --> E[Evidence Aggregation]
    E --> RE[Result Evaluation]
    RE --> PP[Post Processing]
    PP --> U2[User Response]
```

The Super Agent maintains a structured request context containing the original query, query type, intent, entities, constraints, candidate capabilities, execution plan, evidence, errors, and final response.

It may choose a direct response, direct tool use, a single expert agent, or a multi-step workflow.

Routing must scale through candidate retrieval. The runtime should not place descriptions of every registered agent into one prompt. Instead it retrieves a small candidate set and then applies planning, policy, health, and quality filters.



---

## Source 08

**docs/architecture/03-travel-experience.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/03-travel-experience.md)

### Travel Experience — Product Plane

**Status:** Proposed Task 007 product architecture; these services and live integrations are not implemented at this baseline.

The product continues helping after trip planning is complete.

```mermaid
flowchart TB
    GPS[Location and Route Progress] --> RS[Route State Service]
    RS --> LA[Look-ahead Engine]
    LA --> DISC[Discovery Agent]
    DISC --> GEO[Geo and POI Search]
    DISC --> MAPS[Maps Integration]
    DISC --> KNOW[Travel Knowledge]
    GEO --> C[Candidates]
    MAPS --> C
    KNOW --> C
    C --> DR[Detour and Ranking]
    DR --> REC[Recommendation]
```

Large owned or public data may include OpenStreetMap, Wikidata, Wikipedia-derived knowledge, and trip/evaluation history. Live providers supply routes, traffic, fresh place details, weather, and booking or availability data.

GPS updates must not trigger an LLM call directly. Location updates are reduced deterministically, meaningful route progress is detected, candidates are refreshed, and agent reasoning runs only when the candidate state materially changes.

Initial expert agents:
- Trip Planner
- Discovery Agent
- Route Agent
- Knowledge Agent



---

## Source 09

**docs/architecture/04-promotion-environments.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/04-promotion-environments.md)

### Promotion and Environments

**Status:** Task 005 implements offline policy assessment and certification on the
existing lifecycle. Environment bindings (005.1), releases/traffic (005.2) and
runtime enforcement (006) remain future work. See the
[release design](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.2-environment-release-rollout-rollback.md).

Logical lifecycle:

```text
DRAFT -> DEV -> UAT -> STAGING -> PRODUCTION -> DEPRECATED
```

Staging is production-equivalent, not necessarily a literal production clone.

Agent lifecycle state and promotion workflow state are separate.

Agent version states:
- DRAFT
- DEV_READY
- UAT_READY
- CERTIFIED
- STAGING
- PRODUCTION
- DEPRECATED

Promotion request states:
- PENDING
- APPROVED
- REJECTED
- CANCELLED
- EXPIRED

A rejected promotion does not silently reset the same version to DRAFT. The rejected attempt remains visible in promotion history. If behavior-defining configuration changes, create a new version.

#### Implemented promotion authority

DRAFT -> DEV_READY freezes the version and requires an explicit authorized review;
no evaluation is required for bootstrap. Typed manifests are validated; legacy JSON
remains supported. UAT_READY/CERTIFIED/STAGING/PRODUCTION requests pin an approved
risk and an explicitly activated policy version. Missing mappings block approval.
Publishing or activating a new policy affects new requests unless an administrator
explicitly revokes the prior policy. Exact selectors prohibit ambiguous fallback.

`domain.decide` remains the single final decision path. It rechecks evidence and
independent reviews, including request-time and current owners. An issued certificate
binds the target digest, policy, evidence fingerprint and OFFLINE_V1 context. Its
expiry/revocation/invalidation blocks subsequent approvals without rewriting an
already approved lifecycle state. Old history never grants a certificate.

Evidence repair changes the aggregate generation under the run lock. Approval
locks the same runs and compares the fingerprint again; a read-only UI decision
cannot establish permission for a later mutation. Invalidation observations and
assessment supersession append history; historical PASS/FAIL remains immutable.
Observations are recorded on authorized status/detail reads, not by workers or
background traffic controllers. See [the lock and recovery record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md#post-implementation-record).


#### Binding-aware authority (Task 005.1)

BOUND_V1 policies pin an environment selection revision. Agent-specific activation avoids
replacing another agent's context policy. Current compatibility and attestation evidence are
included in the assessment fingerprint; STAGING/PRODUCTION approval additionally requires a
currently valid separate context assertion. Selecting a new binding/platform revision or
revoking assurance makes the old approval stale. Historical offline policies/certificates
remain usable only within their explicitly offline claim; lifecycle approval still does not
deploy or grant remote access. 005.2 must consume context validity for release intent.
The [binding record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record)
explains exact run locking, snapshot preservation and the conservative generation rule.



---

## Source 10

**docs/architecture/05-rbac.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/05-rbac.md)

### RBAC

RBAC means Role-Based Access Control.

#### Design principle

Authentication answers **who is the caller?** Authorization answers **what may this caller do to this resource?**

Studio authorization must not be coupled to one identity provider. The local bearer-token adapter is only a bootstrap authentication mechanism; effective permissions come from persisted assignments and policy.

#### Roles

| Role | Key permissions |
|---|---|
| Super Admin | platform policy, hidden evaluations, approve/reject promotion, rollback, audited override |
| Agent Owner | manage assigned agent, create versions, visible evaluations, request promotion |
| Builder / Editor | develop agents, tools and data bindings in assigned non-production scopes |
| Evaluator / Reviewer | certification/evaluation permissions without behavior-authoring rights by default |
| Authenticated User | consume production/runtime capabilities only |
| Viewer / Auditor | read-only configuration, evaluation, promotion and audit history |

#### Scope

Roles are not only global labels.

A user may be:

```text
Agent A -> AGENT_OWNER
Agent B -> BUILDER
Platform -> no administrative role
```

Initial scope levels are:

- platform
- agent

The model should remain extensible to team/project scope later.

#### Separation of duties

An Agent Owner may request promotion but must not be the sole independent approver of their own production release.

Builders must not gain hidden-evaluation or production-deployment authority merely because they can edit an agent.

Authenticated users must not gain Studio authoring permissions merely because they can consume production agents.

#### Promotion reviews versus final state

A promotion request may eventually require multiple review stages:

```text
Evaluation Review  -> APPROVED
Security Review    -> APPROVED
Platform Review    -> APPROVED
Compliance Review  -> PENDING

Promotion Request  -> still PENDING
```

Therefore keep three concepts separate:

1. individual review/approval records
2. the PromotionRequest final workflow status
3. the AgentVersion lifecycle state

A rejection remains part of immutable promotion history; it is never erased by resetting the version to a generic draft state.

#### Permission model

Prefer explicit permissions evaluated by a centralized authorization service, for example:

- `agent.read`
- `agent.update`
- `version.create`
- `version.update`
- `promotion.request`
- `promotion.review`
- `promotion.approve`
- `evaluation.visible.run`
- `evaluation.hidden.run`
- `audit.read`
- `rbac.manage`

FastAPI handlers should request permissions rather than embedding role-condition logic throughout the routes.

#### Audit

Sensitive authorization and release actions are append-only audit events, including:

- role granted
- role revoked
- promotion requested
- review/approval recorded
- promotion approved/rejected
- policy override
- rollback

Every event records the actor, resource, scope and relevant metadata.

#### Task 002 implementation

`authorization.py` is the identity-provider-neutral policy service. The immutable
`Principal` contains only a subject name. Each permission check reads persisted
`RoleAssignment` rows; tokens never contain authority, and revocation takes effect
on subsequent requests without issuing new tokens. Routes request permissions;
domain mutations also enforce them so non-HTTP callers cannot skip authorization.

Assignments have subject, role, scope type, scope ID, optional agent foreign key,
and creation timestamp. Platform scope uses the non-null ID `*`; agent scope must
match an existing agent ID. Check constraints reject unknown roles, blank subjects,
inconsistent scopes and agent-scoped Super Admin grants. A composite unique
constraint rejects duplicate grants. New scope types require an explicit migration
and policy implementation; unknown future scopes never grant access accidentally.

Platform assignments normally apply across agents. One deliberate exception is
platform `AGENT_OWNER`: it grants permission to create agents, not ownership of
every existing agent. Creating an agent grants its creator an audited agent-scoped
`AGENT_OWNER` assignment. Agent-scoped owners cannot create unrelated agents.
The legacy `Agent.owner` field is retained as creator provenance and for separation
of duties, but is no longer an authorization bypass after a role is revoked.

##### Effective authority

| Role | Implemented authority |
|---|---|
| SUPER_ADMIN | All permissions, platform role management, final decisions, all review stages, explicit overrides; never bypasses frozen versions or production independence |
| AGENT_OWNER | Assigned metadata and mutable versions, visible evaluation hooks, promotion requests/cancellation, scoped history/audit, builder delegation |
| BUILDER | Assigned mutable draft versions and visible metadata/results; no promotion, hidden evaluation, metadata edits or role management |
| EVALUATOR | Assigned evaluation-stage reviews and certification hooks; no configuration changes or final approval |
| AUTHENTICATED_USER | Reserved `runtime.consume` permission only; Studio reads and writes are denied |
| AUDITOR | Read metadata, promotion history, role assignments and audit events in scope; no mutations |

Owners may grant/revoke only agent-scoped `BUILDER` assignments. Super Admins
manage all other assignments. Granting another owner does not change creator
provenance. Owners are snapshotted on submission; final production approval excludes
the requester, creator, snapshotted owners and current owners, even if the caller is
now a Super Admin. Neither role revocation nor policy overrides bypass this rule.

List endpoints filter scope before pagination. Audit events have explicit scope
columns as well as scope metadata, so an agent-scoped reader cannot inspect another
agent's events or platform authorization events. Assignment listing and effective
permissions are also authorized. Hidden hook responses contain no evaluation
evidence and never mark certification as passed.

##### Approval persistence decision

`PromotionReview` is a new append-only, many-to-one table containing request ID,
stage, reviewer identity, outcome, reason and timestamp. Stages are EVALUATION,
SECURITY, PLATFORM and COMPLIANCE; outcomes are APPROVED, REJECTED and ABSTAINED.
Evaluators may record EVALUATION reviews; other stages require Super Admin authority.
Review records can accumulate while a request is PENDING. They do not advance
the lifecycle or finalize the request. Resolved requests cannot gain more reviews.

The existing unique `PromotionDecision` remains the final decision record. Keeping
it separate instead of overloading it with stage reviews preserves the bootstrap
history response's `decision` field and the one-terminal-decision invariant.
History now also includes a `reviews` array. All old decisions remain untouched.

Any REJECTED stage review blocks approval. Task 005 governed transitions require
a new request after rejection; the legacy `override_reason` is retained only for
bootstrap/administrative review handling and cannot waive governed policy gates.
An authorized explicit APPROVED review remains mandatory for DEV bootstrap.
Configured stages require distinct, currently authorized independent reviewers.
CERTIFIED, STAGING and PRODUCTION final approvers cannot be the requester, any
request-time owner or a current owner, even if they also hold SUPER_ADMIN.

Version/request row locks serialize submissions, reviews and final decisions.
Reviews, final decisions, role mutations and their audit events commit atomically.

##### APIs

| Endpoint | Purpose |
|---|---|
| GET/POST `/agents/{id}/roles` | List/grant agent assignments |
| DELETE `/agents/{id}/roles/{assignment_id}` | Revoke an assignment in exactly that scope |
| GET `/agents/{id}/permissions/me` | Current identity's effective roles and permissions |
| GET/POST `/role-assignments` | Super Admin platform assignments |
| DELETE `/role-assignments/{id}` | Revoke a platform assignment |
| GET/POST `/promotions/{id}/reviews` | Read/append stage reviews |
| POST `/promotions/{id}/decision` | Existing final decision API; optional `override_reason` |
| POST `/versions/{id}/evaluations/{kind}` | Permission-checked visible/certification/hidden hooks returning NOT_IMPLEMENTED |

Rollback permission is reserved for a future implementation. Legacy evaluation
hooks still return NOT_IMPLEMENTED. Task 005 uses the asynchronous evaluation
runner and deterministic evidence assessment; no request can supply a passing score.

##### Task 005 permissions and hidden boundaries

SUPER_ADMIN manages policy/risk, exceptions and certificate revocation. EVALUATOR
may assess policy and submit hidden runs, but cannot issue the final approval.
`promotion.policy.read`, `promotion.assess`, `promotion.policy.manage`,
`promotion.exception.manage`, `certification.read` and `certification.revoke`
are centralized in `authorization.py`. Existing resource scopes still apply.

Soft exceptions bind an assessment, exact gates, fingerprint and expiry. Production
requires a second currently authorized identity independent of the issuer,
requester and owners. Missing evidence, stale provenance, authorization and safety
failures cannot be waived. Exception grants are rechecked at final approval.

Hidden submissions are limited across all identities and versions of an agent:
three accepted launches per rolling day by default. Privileged configuration is
audited; a replayed idempotency key consumes no new attempt. New policy/assessment/
certificate summaries omit scores, thresholds, counts and evidence identities;
detail and exception expansions require explicit privileged authority. New audit
payloads contain scope/classification only. Studio also discards query caches and
detail state when changing identities.

##### First administrator and upgrades

Run migrations, then explicitly run `python -m services.studio_api.seed --subject
reviewer` once using database-administrator access. This records the first grant
and writes a singleton bootstrap marker in one transaction. Concurrent or repeated
attempts fail, including after that grant is revoked. Startup and authentication
never seed authority. Subsequent administration goes through authorized APIs.
Keep an active administrator; losing all admin grants requires deliberate database
operator recovery, not re-running the seed command.

The migration creates scoped owner assignments for existing agents and audits
those grants. Historical event scope is backfilled where the resource still exists;
unresolvable deleted-resource events remain platform-scoped. Token role strings
are not imported and now fail configuration validation. Update local token maps
to names only before restarting. The migration performs a data backfill and must
run online; stop old API writers while applying it. Downgrade removes the new RBAC
and review tables, so back up their data before intentionally rolling back.



---

## Source 11

**docs/architecture/06-capability-registry-routing.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/06-capability-registry-routing.md)

### Capability Registry and Routing

#### Purpose

The Super Agent must discover capabilities without knowing physical service addresses or loading every registered agent description into one prompt.

Studio publishes certified, immutable capabilities into an environment-scoped registry. Runtime consumes the registry through a search abstraction.

#### Capability contract

A capability entry should represent the contract needed for discovery and invocation rather than infrastructure placement.

Example:

```yaml
capability: discover_places_along_route

provider:
  type: agent
  id: discovery-agent
  version: 2.4.0

contract:
  input_schema: discovery_request_v3
  output_schema: discovery_response_v2

routing:
  description: Finds worthwhile places near an active route.
  topics:
    - sightseeing
    - road_trip
    - nearby_places
  positive_utterances:
    - Anything worth seeing on my way?
    - Find a historical stop with less than a 15 minute detour.
  negative_utterances:
    - Book a hotel.
  required_entities:
    - route
  optional_entities:
    - interests
    - max_detour_minutes

quality:
  routing_accuracy: 0.963
  task_success: 0.947
  p95_latency_ms: 1800

environment:
  name: prod
  status: healthy
```

#### Environment separation

Logical capability identity and physical environment binding are separate.

The same immutable artifact may be certified in multiple environments while resolving to different endpoints, credentials, quotas and mutable state.

```text
maps.search_along_route:v3

UAT     -> UAT deployment / credentials
Staging -> staging deployment / credentials
Prod    -> production deployment / credentials
```

#### Routing pipeline

```mermaid
flowchart TB
    Q[User Request] --> N[Normalized Intent / Entities]
    N --> IDX[Capability Search]
    IDX --> K[Top-k Candidates]
    K --> AUTH[Permission / Policy Filter]
    AUTH --> HEALTH[Quality / Health Filter]
    HEALTH --> PLAN[Planner / Router]
    PLAN --> EXEC[Execution]
```

Candidate discovery and final routing are intentionally separate stages.

##### Candidate discovery

May eventually combine:

- capability metadata
- topic match
- positive and negative utterance similarity
- required entity availability
- semantic similarity
- permissions
- environment eligibility
- health
- historical routing/task quality

##### Final routing

The planner sees only a small candidate set and may choose:

- direct response
- direct MCP/tool invocation
- one expert agent
- multi-step workflow

#### Scale principle

Do not increase prompt size linearly with the number of registered agents.

The conceptual flow should remain stable at 1, 10, 100 or 1000+ capabilities by improving candidate retrieval rather than inserting every manifest into the LLM context.

#### Publication rule

Production runtime discovers only capabilities that have passed the required promotion path and were explicitly published into the Production registry.

A draft or arbitrary UAT endpoint must never become discoverable by the Production Super Agent merely because it exists.

#### Initial implementation

Use PostgreSQL and structured search first. Introduce embeddings/vector or hybrid retrieval only when capability count and measured routing quality justify it.

This keeps the first routing implementation observable and establishes a baseline against which later semantic retrieval can be evaluated.

#### Task 003 implementation

##### Immutable manifest contract

Manifest schema version 1 contains a description, behavior instructions, abstract
model/provider configuration, stable declared capability keys, builder-reviewable
routing metadata, logical tool and data dependencies, logical input/output contract
references, and permission/risk placeholders. Routing metadata preserves topics,
positive and negative utterances, required and optional entities, and explicit
boundaries. Keys, dependencies, contracts, uniqueness and list contents are
validated. Unknown fields are rejected so accidental behavior configuration cannot
bypass review. Mutable quality and health observations are not valid manifest fields.

Logical dependencies may look like `maps.search_along_route:v3` or `poi-index:v7`.
References containing a URI scheme such as `https://` are rejected because physical
endpoints and credentials belong to later environment bindings.

The API accepts either deprecated `configuration` or `manifest` plus
`manifest_schema_version`, never both. Legacy rows remain readable and explicitly
identified; they are not silently interpreted as manifests. Manifest creation and
mutable updates are audited. Both the general version PATCH and the dedicated
manifest PATCH use the same domain immutability check, so submission freezes every
behavior-editing path.

##### Registry records and publication

Each declared capability produces one `CapabilityRegistryEntry` per provider
version/environment. The row snapshots provider identity/version, contract refs and
routing data from the exact frozen manifest. Quality placeholders (`task_success`,
`routing_accuracy`, `p95_latency_ms`, `average_cost`) and health status are separate
mutable observations on the registry entry. No endpoint mutates those observations
until the evaluation/observability policy exists.

New publication uses this exact mapping:

| Registry environment | Required current lifecycle |
|---|---|
| DEV | DEV_READY |
| UAT | UAT_READY |
| STAGING | STAGING |
| PROD | PRODUCTION |

`CERTIFIED` is a gate and has no registry. Draft, legacy, archived, unfrozen,
deprecated and mismatched versions cannot create entries. Repeating an exact prior
publication returns the existing rows without new audit events, even after lifecycle
advancement; this is idempotent retrieval and cannot introduce a new capability.

The `(environment, capability key, version ID)` constraint prevents duplicate
publications. A nullable active-slot constraint permits only one ACTIVE row for an
environment/key while retaining unlimited history. Publishing a newer eligible
version atomically marks the prior row SUPERSEDED, links it to its replacement and
audits both events. PostgreSQL transaction advisory locks serialize the stable
environment/key across different providers; row constraints remain the final guard.
Entries may be UNPUBLISHED or DEPRECATED without deletion. Terminal actions are
idempotent when repeated with the same status and are audited once. Promoting a
provider version to DEPRECATED retires all of its ACTIVE entries atomically. An
agent cannot be archived while it still provides an ACTIVE entry; the registry
must first be unpublished, deprecated or superseded.

Registry mutation requires `registry.publish` or `registry.update`, currently held
only by platform `SUPER_ADMIN`. Agent ownership and builder assignment never imply
publication authority. Scoped owners/auditors can inspect entries for agents they
can read. `AUTHENTICATED_USER` can search/fetch only ACTIVE PROD capabilities and
cannot request inactive history. Registry actions use agent-scoped audit events.

##### Search boundary

`CapabilitySearch` is an implementation-neutral protocol taking a typed
`CapabilitySearchQuery` and returning `CapabilitySearchResult` values rather than
ORM rows. The initial SQLAlchemy implementation filters by environment, capability,
provider type, topics, text, status and bounded result count. Positive utterances,
descriptions and topics contribute discoverable text; exact negative utterances and
boundaries exclude a structured text match. This is an observable lexical baseline,
not semantic routing. The later Super Agent can depend on this contract while a
hybrid/vector provider replaces the implementation.

Current APIs:

| Endpoint | Purpose |
|---|---|
| GET/PATCH `/versions/{id}/manifest` | Read composed manifest identity or update while mutable |
| POST `/versions/{id}/registry/{environment}` | Idempotently publish all declared capabilities |
| GET `/registry/capabilities` | Structured environment-scoped search/list |
| GET `/registry/capabilities/{environment}/{key}` | Fetch the active stable capability |
| GET `/registry/entries/{id}` | Fetch an authorized historical/provider entry |
| POST `/registry/entries/{id}/status` | Unpublish or deprecate without deletion |

This task does not add runtime endpoints, endpoint/credential bindings, semantic
retrieval, generated routing metadata, quality ingestion or deployment automation.



---

## Source 12

**docs/architecture/07-roadmap.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/architecture/07-roadmap.md)

### Roadmap

#### Current sequence

```text
001  Studio backend bootstrap                     DONE
002  Scoped RBAC + approval foundations           DONE
003  Agent Manifest + Capability Registry         DONE
003.5 Studio Developer Console + Dev Auth         DONE
004  Evaluation Platform                          DONE
004.1 Evaluation Correctness + Scale Hardening    DONE
004.2 Evaluation Distributed Correctness Closure  DONE
004.3 Evaluation Closure Verification             DONE
005  Promotion Policies + Hidden Certification    DONE (offline scope)
005.1 Environment Bindings + Compatibility         DONE (control-plane)
005.2 Environment Release + Rollout + Rollback      NEXT
006  Super Agent Runtime                          PLANNED
007  Travel Vertical + Maps MCP                   PLANNED
```

#### Why Task 003.5 exists

The backend now contains enough control-plane behavior that continuing to validate it only through raw API calls creates unnecessary friction.

Task 003.5 builds a thin Studio UI and a safe local-development identity flow before the Evaluation Platform is added.

The UI is not a detour from the architecture. Future evaluation, promotion and observability features will use the same Studio shell.

#### Task 003.5 scope

- React + TypeScript + Vite Studio application
- developer identity selector enabled only in explicit dev mode
- proper FastAPI/OpenAPI Bearer authentication UX
- local demo identities and explicit demo-role bootstrap
- Agents list/detail
- Agent Version / Manifest create, read and mutable-edit flows
- effective RBAC and agent-scoped role views
- promotion request/history/review/decision flows
- Capability Registry browser and privileged publication/retirement actions
- audit viewer
- frontend CI checks

It explicitly does **not** implement the Evaluation Platform, production Single Sign-On, MCP builder, data-source builder, Super Agent, or travel consumer UI.

#### Task 004 — Evaluation Platform

Task 004 is complete. The Evaluation Platform integrates with:

- immutable AgentVersion identity
- validated Agent Manifest
- Task 002 RBAC
- promotion/review history
- Capability Registry quality metadata
- the Studio UI shell established in Task 003.5

The evaluation design distinguishes development-visible evaluations,
certification/holdout evidence and later production/online signals. It also
establishes immutable datasets/evaluators/suites, a generic target-invocation and
trace contract, asynchronous worker leases and fencing, case-level retry,
provider-neutral adapters, baseline comparison, multidimensional cost/latency/
quality evidence and provenance-bearing QualityObservations.

The [Task 004 prompt](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004-evaluation-platform.md) and its
[companion design note](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004-evaluation-platform.md) now describe the
implemented evidence platform, operational behavior and known limitations.

#### Task 004.1 — Evaluation Correctness and Scale Hardening

Task 004.1 makes accepted evaluation work independent of browser/session lifetime,
closes the Task 004 concurrency and authorization findings, adds renewable leases and
reconciliation, materializes large datasets in resumable batches, rotates short-lived
service credentials, and introduces fair provider-neutral RPM/TPM/concurrency
admission control. It now precedes Task 005 so promotion policy never relies
on evidence with ambiguous terminalization or execution authority.

See the [Task 004.1 prompt](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004.1-evaluation-correctness-and-scale-hardening.md)
and [companion design note](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.1-evaluation-correctness-and-scale-hardening.md).

#### Task 004.2 — Evaluation Distributed Correctness Closure

Review found that several Task 004.1 local mechanisms did not yet provide their
claimed distributed guarantees. Task 004.2 introduced hierarchical quota admission,
adaptive throttle wiring, materializer ownership/fencing, persisted scheduler state,
due-driven reconciliation, incremental accounting, deadline propagation and integrated
credential-rotation coverage. Independent review accepted those mechanisms but found
remaining adversarial-path gaps. Task 004.3 subsequently closed and verified those gaps.

The task adds no queue vendor or cloud infrastructure. Its contracts must remain
portable across low-cost local deployment, DigitalOcean Kubernetes/Managed
PostgreSQL/Spaces, and AWS EKS/RDS/S3.

See the [Task 004.2 prompt](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004.2-evaluation-distributed-correctness-closure.md)
and [companion design note](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.2-evaluation-distributed-correctness-closure.md).

#### Task 004.3 — Evaluation Closure Verification

Task 004.3 closes the remaining implementation/guarantee mismatch before promotion
policy consumes evaluation output: each physical provider call receives admission;
external evaluators receive the deadline/cancellation envelope; saturated or invalid
runs cannot block runnable work; normal completion avoids run-wide per-case counts;
reconciliation cannot hide later anomalies or publish stale aggregates; and a forced
materializer lease takeover proves fencing.

Implemented and locally verified: 121 PostgreSQL tests passed; SQLite passed 109 tests
with 12 PostgreSQL-only skips; migration drift, frontend tests/build and Compose
validation passed. The next task is 005; it is not part of this implementation.

See the [Task 004.3 prompt](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004.3-evaluation-closure-verification.md)
and [companion design note](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.3-evaluation-closure-verification.md).

#### Prompt and design-note convention

Beginning with Task 004, every executable `codex/NNN-*.md` prompt has one
same-numbered `docs/design/NNN-*.md` companion. The prompt constrains implementation;
the design note records rationale, alternatives, failure semantics, scale evolution
and interview takeaways. Codex must update the design note after implementation so
the repository retains both the proposed and actual architecture.

#### Task 005 — Promotion Policies

The promotion phase has three ordered implementation checkpoints:

1. [005](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/005-promotion-policies-hidden-certification.md): exact evidence eligibility, versioned deterministic gates, hidden certification, independent approval and bounded exceptions.
2. [005.1](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/005.1-environment-bindings-platform-compatibility.md): environment-specific MCP/data bindings, certification context, independently pinned Studio/runtime releases and compatibility.
3. [005.2](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/005.2-environment-release-rollout-rollback.md): release records, registry migration, local rollout/smoke checks and rollback.

Task 005 is complete for offline policy/certification (169 PostgreSQL tests; 149 SQLite tests with 20 PostgreSQL-only skips; 15 frontend tests; build, migrations/drift and Compose checks passed). The design record documents actual APIs, append-only history, recovery and limits. 005.1 is also complete for immutable bindings, independent platform selection, pinned evaluation context and certification context assertions. Its full PostgreSQL run passed 197 tests; final additions passed 10 focused PostgreSQL checks. SQLite passed 174 with 23 skips plus 7 focused final checks; all 19 frontend tests and build passed. See the [005.1 record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md#final-local-validation). Next is 005.2; READY still means authored instructions for subsequent tasks. Real cloud deployment and runtime traffic enforcement remain later work. Finish all three checkpoints before Task 006.

#### Task 006 — Super Agent Runtime

Consume the certified Capability Registry through the provider-neutral search interface. Implement query processing, classification, intent/entity extraction, candidate retrieval, planning, execution, evidence aggregation, result evaluation and response post-processing.

#### Task 007 — Travel Vertical

Build the first real product vertical using the platform: travel discovery, Maps MCP integration, route-aware POI discovery and journey simulation/load testing.



---

## Source 13

**docs/design/004-evaluation-platform.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004-evaluation-platform.md)

### Task 004 Design — Evaluation as the Platform's Evidence Subsystem

Companion implementation prompt: [`codex/004-evaluation-platform.md`](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004-evaluation-platform.md)

#### Why this task deserves a design document

Task 004 is not merely an "offline evaluation page." It establishes the quality and evidence substrate that later work will depend on:

- Task 005 consumes evidence to decide whether promotion policy is satisfied.
- Task 006 reuses the target invocation and trace contracts for the Super Agent runtime.
- Task 007 contributes real travel datasets and compares agent versions.
- online evaluation later contributes production observations without being confused with controlled offline experiments.
- observability integrations export traces without becoming the platform's system of record.

The core design principle is:

> Evaluation measures and records. Policy decides. Promotion changes lifecycle. Deployment binds artifacts to infrastructure. These are separate responsibilities.

If Task 004 directly promotes versions, embeds provider logic, leaks hidden cases or performs long work inside HTTP requests, every later task inherits the mistake.

#### Requirements and constraints

The current platform already provides immutable AgentVersions, validated Agent Manifests, resource-scoped Role-Based Access Control (RBAC), separation of duties, promotion history, append-only audit and an environment-scoped Capability Registry.

Evaluation must preserve those boundaries while supporting:

- datasets larger than a toy demo
- deterministic and model-based evaluators
- case-level parallelism with bounded provider usage
- crash recovery and retries
- development-visible and hidden/certification assets
- reproducible comparisons between versions
- latency, token and cost trade-offs
- local deterministic development without paid APIs
- later object storage, queue and observability adapters

There is deliberately no production Amazon Web Services (AWS) dependency in this task. The architecture should make S3 and Simple Queue Service (SQS) replaceable adapters, but introducing them before the domain and failure semantics are proven would add operations without improving the model.

#### Domain model

The system separates logical resources from immutable versions and separates execution from evaluation:

```mermaid
flowchart TB
    D["Evaluation Dataset"] --> DV["Immutable Dataset Version"]
    S["Evaluation Suite"] --> SV["Immutable Suite Version"]
    E["Evaluator Definition"] --> EV["Immutable Evaluator Version"]
    EV --> SV
    T["Exact Evaluation Target"] --> R["Evaluation Run"]
    DV --> R
    SV --> R
    R --> C["Case Execution"]
    C --> ER["Evaluation Results"]
    ER --> M["Run Metrics"]
    M --> Q["Quality Observations"]
```

##### Why logical resources and versions are separate

`travel-core` is a human-friendly dataset identity. `travel-core:v7` is evidence-grade input. Updating a case creates `v8`; it must not rewrite the meaning of an old score.

The same applies to evaluator prompts, thresholds, rubrics and suite composition. A result such as `task_success = 0.94` is uninterpretable unless we know:

- exact target version
- exact dataset version
- exact suite/evaluator versions
- execution configuration
- model/tool/runtime configuration
- aggregation method and denominator

The EvaluationRun snapshots these references once. Workers do not re-resolve "latest" after submission.

##### Dataset purpose is explicit

A dataset can serve `DEVELOPMENT`, `REGRESSION`, `HOLDOUT` or `CERTIFICATION` purposes. These labels establish intended policy and visibility; names such as `secret-final-v2` do not.

DatasetVersion publication canonicalizes ordered case content, calculates a stable hash and freezes the version. Content addressing detects accidental drift; human-readable version numbers make the history navigable.

##### Evidence is decomposed

One giant JSON blob would be quick initially but painful for pagination, authorization, partial recovery, aggregation and provenance. The design instead uses:

| Resource | Responsibility |
|---|---|
| `EvaluationRun` | exact experiment identity and immutable execution-policy snapshot |
| `CaseExecution` | one logical dataset case within the run |
| `ExecutionAttempt` | bounded attempt history and failure/recovery evidence |
| `EvaluationResult` | one evaluator version's result for a case |
| `RunMetric` | named aggregate with method and sample count |
| `EvaluationArtifact` | reference to large outputs, traces or judge evidence |
| `QualityObservation` | controlled, provenance-bearing signal for registry/policy consumers |

This decomposition lets case 4,937 retry without rerunning 9,999 completed cases and lets hidden case evidence be authorized separately from aggregate metrics.

#### Evaluation target boundary

Evaluation should not know how every possible system is invoked.

```mermaid
flowchart TB
    R["Evaluation Runner"] --> I["Evaluation Target Invoker"]
    I --> A["Agent Version Adapter"]
    I --> SA["Super Agent Adapter — later"]
    I --> W["Workflow Adapter — later"]
    I --> T["Tool Adapter — later"]
```

Task 004 implements an AgentVersion adapter. The generic contract accepts a stable target reference, a case input and execution context, then returns a typed ExecutionResult.

There is not yet a deployment/environment-binding subsystem, and that absence must
remain explicit. The deterministic adapter can invoke a trusted local fixture or a
configured provider adapter using the exact frozen manifest. It must not solve the
problem by putting URLs or secrets into the Agent Manifest or Capability Registry.
The run snapshots the invocation adapter/configuration identity. A future
deployment resolver fits behind the same invoker boundary.

The result carries output, trajectory/tool calls, latency, token and cost data, trace/correlation identities, artifacts and normalized errors. This is intentionally richer than a text response because trajectory and operational quality become evaluation inputs.

Provider-specific logic belongs behind configured adapters. The runner must not grow an `if provider == openai` chain. OpenAI, Anthropic, LangGraph or a remote service may implement invocation, but none defines the evaluation domain.

#### Evaluator boundary

The platform needs multiple types of evidence:

- deterministic checks for schema, exact values and invariants
- Large Language Model (LLM)-as-judge checks for semantic quality
- trajectory checks for tool choice/order and prohibited actions
- safety/policy checks
- summary evaluators for dataset/run-level properties

An EvaluatorVersion names a trusted application adapter key plus immutable configuration. It does not accept an arbitrary Python import path or uploaded executable code. That prevents the evaluation feature from becoming a remote-code-execution service.

Evaluator results preserve raw dimensions rather than collapsing everything into `quality_score`. Different capabilities have different policy priorities: a payment agent may treat correctness and safety as hard gates, while a discovery agent may tolerate small quality deltas for much lower latency.

LLM judges are not ground truth. The model leaves room for human annotations and calibration runs that measure judge-human agreement, without requiring the full annotation product in Task 004.

#### Asynchronous execution

An evaluation with thousands of cases cannot hold an HTTP request open. Submission and execution are separate:

```mermaid
sequenceDiagram
    participant UI as Studio
    participant API as Evaluation API
    participant DB as PostgreSQL Queue
    participant W as Worker
    UI->>API: Create run + idempotency key
    API->>DB: Persist QUEUED run/cases
    API-->>UI: Run ID + status
    W->>DB: Claim case with lease
    W->>W: Invoke target and evaluators
    W->>DB: Fenced finalize
    UI->>API: Poll status/results
    API-->>UI: Safe summary/detail view
```

##### Why PostgreSQL first

The project already requires PostgreSQL. A database-backed queue is sufficient for learning and for the initial workload, and it keeps local operation simple. The domain depends on `EvaluationJobDispatcher`, so SQS, Kafka or Temporal can replace job delivery later without changing what an EvaluationRun means.

Kafka would be justified by requirements such as a replayable shared event log, many independent consumer groups or sustained stream throughput. SQS would be justified when managed queue isolation and independent worker scaling outweigh another infrastructure dependency. Temporal would be attractive for durable multi-step workflow orchestration. None is required merely to execute bounded offline cases today.

##### Claim, lease and fencing algorithm

The safe initial algorithm is:

1. Begin a short transaction.
2. Select eligible work with concurrency-safe claiming, such as `FOR UPDATE SKIP LOCKED` in PostgreSQL.
3. Mark the case claimed, increment/identify the attempt, and set lease owner and expiry.
4. Commit.
5. Invoke the target/evaluator outside the transaction.
6. Begin a new short transaction.
7. Finalize only if run/case state, lease owner and attempt/fencing token still match.
8. Commit results and state atomically.

This prevents expensive model calls from holding connections and locks. Lease expiry permits recovery after a worker crash. Fencing prevents an old slow worker from overwriting the outcome recorded by a newer worker after reclaim.

##### Three kinds of idempotency

These are easily confused:

| Concern | Rule |
|---|---|
| submission retry | same caller-scoped idempotency key returns the same run |
| duplicate delivery | same logical case/evaluator cannot create duplicate results |
| intentional re-run | a new idempotency key can create a new experiment using identical inputs |

A uniqueness constraint only on target + dataset + suite would incorrectly prevent intentional repeated experiments. A uniqueness constraint only on worker attempt would permit duplicate logical evidence.

##### Run retry versus case retry

Target timeouts and provider rate limits normally retry one case. Restarting the entire run wastes cost and can change already completed stochastic outputs. Attempt history remains append-only so the final evidence does not erase the failures that preceded it.

Target and evaluator retry budgets are separate. Retrying a broken judge should not necessarily invoke the target again, provided the immutable execution artifact needed by the evaluator is available.

##### Concurrency and backpressure

`max_concurrency`, timeouts, retry budgets and backoff are part of the run's frozen execution policy. A 10,000-case dataset must not produce 10,000 simultaneous model calls. Later adapters may add tenant/provider quotas, but bounded worker concurrency is required now.

#### State and failure semantics

The run has explicit queued, running, completed, partial, failed and cancellation states. Case execution has explicit pending, claimed, running, retryable-failure, terminal-failure, completed and cancelled states.

State transitions belong in domain code, not scattered route/worker assignments.

Failure classification preserves meaning:

- a wrong answer is valid target output that may receive a low evaluator score
- an unavailable target is a target execution failure
- a crashed judge is an evaluator failure
- a lost database connection is infrastructure failure
- a policy denial is not model quality

Aggregation must state its denominator and missing-data policy. If 90 cases pass, five produce wrong answers and five were never evaluated because the judge failed, reporting `90% success` without qualification is misleading. A partial run should remain visibly partial, and infrastructure/evaluator failures must not silently become agent-quality zeros or passes.

Cancellation stops new claims. An in-flight network call may not be physically cancellable. Late completion uses the same fencing/state checks so it cannot revive a cancelled run or overwrite accepted results.

#### Hidden evaluation security

Hidden evaluation is an information-flow boundary, not a frontend feature.

An Agent Owner may see that a certification run passed and policy-approved aggregates. That does not mean they may see hidden prompts, expected answers, grader rubrics, case-level feedback, artifact locations or revealing errors.

The API therefore uses separate summary/detail response models created through authorized query services. It does not serialize full ORM graphs and then remove fields. The latter is fragile because nested relationships, error messages, audit metadata and presigned artifact URLs can leak data.

At minimum, permissions distinguish management, execution and read authority for visible assets from hidden/certification authority. Routes ask the centralized authorization layer for permissions; they do not test role names directly.

Hidden data must also be absent from:

- unauthorized list and detail payloads
- audit details visible to ordinary builders
- exception text returned to clients
- frontend caches/state
- artifact URLs and file names
- relationship counts when even the count is classified by policy

Task 004 builds this evidence boundary. Task 005 defines the exact promotion/certification policies that consume it.

#### Comparison as a first-class operation

An absolute score rarely answers the production question.

```text
Candidate v5: task success 95%, p95 latency 2.9 s, average cost $0.094
Baseline  v4: task success 91%, p95 latency 1.7 s, average cost $0.031
```

The useful decision is whether four percentage points justify approximately three times the cost and materially higher tail latency.

Runs may therefore reference a baseline and expose deltas. Comparisons require compatible dataset and suite versions unless a deliberate future comparison policy says otherwise. Comparing scores from different datasets without marking the incompatibility creates false regression conclusions.

Pairwise judge evaluation can be added as an evaluator type; baseline metadata is still useful for deterministic metric deltas.

#### Cost, latency and provenance

The evidence model treats tokens, model/tool calls, latency and estimated cost as evaluation output, not optional logging trivia. A version that is slightly more accurate but too slow or expensive may be a regression.

Every case gets stable run, case, execution, trace and correlation identities. Task 006 can later emit the same trace contract across request processing, retrieval, planning, expert invocation and tool execution. Trajectory evaluators can then inspect runtime behavior without coupling to one tracing vendor.

QualityObservation is the controlled bridge into registry quality metadata. It includes metric, value, source run, target version, environment/context and timestamp. Builders cannot post arbitrary observations. Registry values are projections and must remain traceable to evidence.

#### Storage strategy

PostgreSQL stores relational metadata, state, scores, small payloads and provenance. Large traces, documents, screenshots, judge evidence and debug bundles go through ArtifactStore.

Task 004 supplies a local/test ArtifactStore. A future S3 adapter can return opaque internal references. Authorization is checked before resolving or issuing access; storing a presigned URL directly in broadly visible metadata would bypass the intended boundary.

The initial implementation may keep small case inputs in PostgreSQL for simplicity. The version/content model and ArtifactStore prevent that convenience from becoming a permanent requirement for every large dataset.

#### API and Studio shape

The API exposes versioned resource management plus asynchronous run operations. Case/result/run lists are paginated with bounded sizes.

Studio extends the existing Agent Version page with visible datasets/suites, run creation, status, aggregate metrics, authorized failures, previous runs and baseline comparison. Polling is sufficient initially; WebSockets do not improve domain correctness.

Backend response shaping remains authoritative. Hiding a button or table cell is only usability.

Task 003.5 introduced handwritten TypeScript API models. Task 004 will substantially enlarge the contract, so the prompt asks Codex to generate/mechanically derive types from FastAPI OpenAPI or add a deterministic drift guard. The backend schema should remain the source of truth.

#### Promotion boundary

The required flow is:

```mermaid
flowchart LR
    E["Evaluation Evidence"] --> P["Promotion Policy — Task 005"]
    P --> A["Approval / Override"]
    A --> L["Lifecycle Transition"]
    L --> D["Deployment / Registry Binding"]
```

Task 004 ends at evidence. Even a perfect score does not set `CERTIFIED`, `STAGING` or `PRODUCTION`, and it does not publish a registry entry. This separation keeps measurement independently auditable and prevents one compromised evaluator from becoming a deployment authority.

#### External integrations

LangSmith can receive/export traces or mirror experiments through an observability adapter. OpenTelemetry can do the same at a lower-level telemetry boundary. Neither owns the authoritative EvaluationRun, permissions or promotion evidence.

Real model adapters read credentials from environment variables and remain optional. Deterministic fake target/evaluator adapters make local learning and CI reproducible.

#### Rejected shortcuts

| Shortcut | Why it is rejected |
|---|---|
| synchronous `POST /evaluate` | timeouts, poor recovery and no independent scaling |
| one EvaluationRun JSON blob | weak pagination, provenance, retry and authorization boundaries |
| evaluate `latest` | non-reproducible target identity |
| one mutable `quality_score` | destroys dimensions and policy flexibility |
| hide secret cases with CSS | classified data already crossed the boundary |
| call providers inside DB transaction | long-held locks/connections and failure amplification |
| rerun entire dataset after one timeout | unnecessary cost and stochastic drift |
| hard-code OpenAI/LangSmith | provider lock-in and external system becomes domain owner |
| add Kafka immediately | operational complexity without a demonstrated stream requirement |
| let a pass promote automatically | evaluator becomes lifecycle/deployment authority |
| accept arbitrary evaluator import paths | remote-code-execution and supply-chain risk |

#### Evolution path

##### Task 005

Promotion Policy queries immutable Evaluation Evidence and QualityObservations, applies risk-dependent thresholds, baseline regression rules, separation of duties and explicit override policy, then participates in promotion decisions. It does not reinterpret raw hidden data in route handlers.

##### Task 006

Super Agent implements/reuses EvaluationTargetInvoker and ExecutionResult/trace contracts. Its production path resolves certified capabilities and later deployment bindings; evaluation can compare router/planner versions using the same datasets and evaluator suites.

##### Online evaluation

Production traces later enter a separate observation/feedback ingestion path. Online observations can suggest new regression cases and update time-windowed quality views, but they are not mislabeled as controlled certification runs. Promoting a production failure into a dataset creates a new DatasetVersion with provenance and privacy review.

##### Infrastructure scale-out

- replace PostgreSQL dispatcher with SQS when managed queue isolation and independent scaling are warranted
- consider Kafka when replayable multi-consumer streams are actually required
- consider Temporal when evaluation becomes a complex durable workflow rather than independent cases
- replace local ArtifactStore with S3
- add provider/tenant rate-limit schedulers and autoscaled workers
- add OpenTelemetry/LangSmith exporters without changing the evidence system of record

#### Interview takeaways

Task 004 should let us defend these senior-level choices:

- why immutable version binding makes AI evaluation reproducible
- why evidence, policy and lifecycle mutation must be separated
- why asynchronous work needs leases, idempotency and fencing rather than only a queue
- why case retry differs from run retry
- why failures require semantic categories
- why hidden evaluation is a backend information-flow problem
- why quality is multidimensional and comparative
- why external model/evaluation vendors should be adapters
- why PostgreSQL is a rational first queue and what evidence would justify SQS, Kafka or Temporal
- why traces and cost are part of evaluation provenance

#### Implementation review checklist

After Codex finishes, revise this document to describe the implementation rather than merely the proposal. Confirm:

- migrations match the resource/version/evidence model
- state transitions live in domain code
- no external call runs inside a database transaction
- lease reclaim uses fencing against stale workers
- idempotency rules allow both safe retry and intentional reruns
- hidden data is absent from unauthorized payloads and errors
- aggregation exposes denominator and partial/failure semantics
- generated frontend types or drift guard are deterministic
- QualityObservations retain source provenance
- evaluation cannot change lifecycle or publication
- local instructions demonstrate worker crash/recovery
- deviations and their rationale are recorded

#### Implemented architecture

Task 004 implements the proposal as a deterministic vertical slice. Migration
`136a2045a547` adds logical datasets, evaluators and suites plus immutable versions;
ordered cases and suite evaluators; runs, case executions and fenced attempts;
case-level results, aggregate metrics, artifact references and QualityObservations.
Dataset publication hashes the ordered canonical case payload. Evaluator and suite
versions are content addressed when created. Run submission accepts only an exact
frozen `AgentVersion` and snapshots the target, dataset, suite, adapter configuration,
execution policy and hashes. Workers never resolve a mutable "latest" reference.

The run state machine is `QUEUED -> RUNNING -> COMPLETED|PARTIAL|FAILED`, with
`QUEUED|RUNNING -> CANCELLING -> CANCELLED`. Case execution is `PENDING -> CLAIMED
-> RUNNING -> COMPLETED|TERMINAL_FAILURE`, with retryable failures passing through
`RETRYABLE_FAILURE -> PENDING` and active work able to become `CANCELLED`. Domain
transition functions reject terminal-state mutation. Target, evaluator and
infrastructure failures have separate categories and retryability.

`DatabaseJobDispatcher` is the local and PostgreSQL queue adapter. A claim selects
eligible work in deterministic order and uses `FOR UPDATE SKIP LOCKED` on PostgreSQL.
It enforces per-run concurrency, records a unique fencing token, owner and expiry,
and commits before invoking a target or evaluator. Expired leases close the abandoned
attempt as an infrastructure failure, add an audit event and issue a new fence.
Checkpoint and finalization transactions compare the current owner and fence, so a
stale or duplicate delivery cannot publish another logical result. Target output and
each evaluator result are checkpointed; evaluator retry reuses target output and
skips completed evaluators. Retry budgets are bounded separately. Cancellation marks
pending cases immediately and rejects late results.

The provider-neutral contracts are `TargetInvoker`, `EvaluatorAdapter`,
`ArtifactStore` and `EvaluationJobDispatcher`. Trusted registries prevent arbitrary
import-path execution. The fake AgentVersion invoker and exact output, JSON schema,
trajectory and safety evaluators need no external API. `LocalArtifactStore` uses
opaque keys and SHA-256 metadata; `EvaluationArtifact` provides the database-facing
reference for a later object-store adapter. External calls occur outside transactions.

Metrics use named keys with explicit sample counts and aggregation. The worker records
evaluator means, average and p95 latency, token/model/tool-call sums, single-currency
estimated cost and retry count. Partial runs exclude missing results and expose the
denominator. QualityObservations are written only for fully completed runs and retain
exact target, dataset, suite and run provenance. Baselines must use the same dataset
and suite versions and be terminal; comparison calculates matching metric deltas.

##### Implemented authorization and response shaping

| Surface | Agent owner/builder | Evaluator | Super admin |
|---|---|---|---|
| Visible assets, runs and case evidence | Read/run for an authorized agent | Read/manage | Full access |
| Hidden asset identity/content/configuration | Filtered as absent | Manage/read | Full access |
| Hidden run on owned agent | Restricted status-only summary | Submit/cancel/inspect | Full access |
| Lifecycle or registry mutation from evaluation | None | None | None |

Hidden rows are filtered in SQL before serialization. Dedicated response builders
emit a restricted certification summary for owners/builders and do not load case
inputs, references, evaluator configuration, artifact locations or hidden metrics
into that response. Hidden resource lookup uses the ordinary not-found shape. Hidden
run audit entries contain identifiers, classification and state, without case data.

##### Implemented API and Studio surface

The REST API creates, versions and lists datasets, evaluators and suites; adds and
publishes cases; submits with a caller-scoped `Idempotency-Key`; lists AgentVersion
runs; returns run metrics, baseline deltas and paginated case evidence; and cancels
active work. Submission returns `202`. A checked-in frontend contract verifies each
consumed path and method against FastAPI OpenAPI in CI and records the migration path
to generated response types.

The Agent Version page adds dataset/suite/baseline selection, run submission,
two-second polling, progress, metric/cost/latency cards, deltas, case evidence and
cancellation. Controls appear only for frozen versions and authorized actions. Hidden
runs use a separately tested restricted certification summary.

##### Operations, deviations and known limitations

Run a local worker with:

```powershell
.venv/Scripts/python.exe -m services.studio_api.evaluation_worker --concurrency 4
```

Or start independently scalable workers and the sample assets with:

```powershell
docker compose --profile evaluation up --build -d --scale evaluation_worker=2 evaluation_worker
docker compose exec -T studio_api python -m services.studio_api.seed_evaluation
```

Workers get process-unique IDs. Restarted workers reclaim expired leases; the default
lease is 60 seconds. SQLite supports deterministic local tests, while production
claim concurrency depends on PostgreSQL locks and is covered by PostgreSQL CI.

The deterministic slice does not emit downloadable artifacts, so it does not add
signed artifact URLs. The storage contract and metadata table retain that boundary
for S3. The frontend drift guard checks consumed paths and methods; replacing the
handwritten response types with generated OpenAPI types is the next migration.
Provider limits currently use per-run concurrency and bounded retry; a distributed
quota coordinator belongs with a future external dispatcher.

Task 005 can consume immutable QualityObservations and hidden summaries without
giving evaluation promotion authority. Task 006 can add another `TargetInvoker`
while retaining trace provenance. Online evaluation can ingest separately classified
observations without presenting them as controlled runs. Human annotation can become
another evaluator family with annotator/calibration provenance; the current model
does not assume that a model judge is ground truth.



---

## Source 14

**docs/design/004.1-evaluation-correctness-and-scale-hardening.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.1-evaluation-correctness-and-scale-hardening.md)

### Task 004.1 Design — Durable Evaluation Beyond the Browser Session

Companion implementation prompt:
[`codex/004.1-evaluation-correctness-and-scale-hardening.md`](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004.1-evaluation-correctness-and-scale-hardening.md)

#### Why this task exists

Task 004 established the correct evaluation domain: immutable targets and datasets,
provider-neutral invokers/evaluators, asynchronous workers, case evidence,
multidimensional metrics and provenance-bearing quality observations.

The review found that the vertical slice is not yet a safe promotion dependency under
concurrent workers, abandoned cancellation, long external calls, very large datasets
or expiring credentials. Task 004.1 closes that gap before Task 005 assigns policy
meaning to the evidence.

This task also records a system-design lesson: making a request asynchronous is only
the start. Durable work needs independent authority, resumable input materialization,
fair admission, bounded retries and reconciliation.

#### Design invariants

1. Accepted evaluation work outlives the submitting browser and access token.
2. A browser disconnect, navigation or logout is not a cancellation request.
3. Interactive identity authorizes submission/view/cancel; service identity executes.
4. No raw credential is persisted in evaluation domain records or telemetry.
5. Every external operation is bounded by a timeout, deadline and retry policy.
6. Repeated delivery may repeat physical attempts but not logical evidence.
7. A large dataset is paged/materialized; it is not one HTTP transaction or memory
   object.
8. Provider capacity is shared fairly and enforced before calls are sent.
9. Reconciliation can restore progress after process death or partial commits.
10. Evaluation creates evidence only; promotion remains a separate decision.

#### Session lifetime versus job lifetime

The browser token should be understood as authority to ask the control plane to
create work. It is not a credential that the worker carries for hours.

```mermaid
sequenceDiagram
    participant U as Studio user
    participant API as Evaluation API
    participant DB as PostgreSQL
    participant W as Worker
    participant T as Target/provider
    U->>API: Submit with current identity
    API->>DB: Authorize and persist run + grant
    API-->>U: Accepted + run ID
    U--xAPI: Logout or disconnect
    W->>DB: Claim durable work
    W->>T: Invoke with service credential
    W->>DB: Checkpoint evidence
    U->>API: Login later and read
    API-->>U: Current authorized view
```

Logout therefore changes the user's ability to make subsequent calls; it does not
erase already committed platform work. Explicit cancellation or administrative
revocation is a separate audited command.

#### Durable execution authority

An `EvaluationExecutionGrant` makes the handoff from control-plane identity to
runtime identity explicit.

| Field | Purpose |
|---|---|
| run and exact target/environment | prevents authority from drifting to another resource |
| permitted operation | least privilege: evaluation invocation only |
| issuer and accepted-at | audit provenance |
| deadline | bounds how long work may continue |
| revocation state/reason | explicit administrative kill switch |
| policy/config version | explains which execution rules applied |

The record is authorization metadata, not a secret. The worker presents its own
workload identity to a token broker or credential provider at invocation time.

If the submitter later loses read permission, current Role-Based Access Control
(RBAC) hides the run from that user. The accepted bounded grant may continue by
default because otherwise unrelated identity changes could corrupt reproducibility.
An administrator can explicitly revoke the grant when policy requires the execution
to stop.

#### Credentials that expire before the run

A one-hour target token and a six-hour evaluation are compatible when credentials are
obtained just in time:

```mermaid
flowchart TB
    C["Claim case"] --> G["Check execution grant"]
    G --> P["CredentialProvider"]
    P --> I["Invoke with short-lived credential"]
    I --> R{"Expired or unauthorized?"}
    R -- "No" --> S["Checkpoint result"]
    R -- "Yes, safe once" --> X["Invalidate and refresh"]
    X --> I
```

The provider refreshes before expiry with clock skew. An unauthorized response can
trigger one forced refresh only when the logical invocation is safe to repeat. A
stable idempotency identity belongs to the logical run/case/stage, not to the worker
attempt, so a restart does not turn the same evaluation case into a new side effect.

For production, workload identity is preferred to user delegation. Storing a user's
refresh token for a background job expands the threat model and creates ambiguous
behavior after logout or account revocation. That deserves a separate design if a
future target truly requires delegated authority.

#### Large datasets: accept first, materialize incrementally

Creating all `CaseExecution` rows in the submission request makes API latency,
transaction size and memory proportional to dataset size. The hardening design
introduces a durable materialization phase:

```mermaid
stateDiagram-v2
    [*] --> MATERIALIZING
    MATERIALIZING --> QUEUED: batches committed
    MATERIALIZING --> FAILED: invalid source/budget
    MATERIALIZING --> CANCELLING: explicit cancel
    QUEUED --> RUNNING
    RUNNING --> COMPLETED
    RUNNING --> PARTIAL
    RUNNING --> FAILED
    CANCELLING --> CANCELLED
```

`DatasetCaseSource` pages a frozen dataset version in deterministic order. A
materializer records its cursor or shard, inserts a bounded batch, commits and then
continues. A unique run + dataset-case identity makes replay safe.

PostgreSQL remains the first source adapter. A later object-store representation can
use an immutable manifest whose entries point to content-addressed shards. The run
does not need to care where those cases are physically stored.

Important operational limits include maximum cases, run deadline, token budget and
cost budget. These are safety rails against accidentally turning a benchmark into an
unbounded provider bill.

#### Provider throttling is admission control, not a magic number

No single Bedrock throttle is correct. Capacity depends on model, account, Region,
operation and whether usage is on-demand, cross-Region or provisioned.

The scheduler applies hierarchical limits:

| Scope | Protects |
|---|---|
| provider/account + Region + model/deployment | actual external quota |
| tenant/project | noisy-neighbor isolation and budget ownership |
| evaluation run | fairness and blast-radius control |
| worker pool | local connection, CPU and memory capacity |

Requests Per Minute (RPM) and Tokens Per Minute (TPM) are token buckets; active calls
are protected by a semaphore. Token capacity is reserved using an estimate and
reconciled from actual usage. If capacity is unavailable, the case receives a durable
`not_before` time and releases the worker rather than sleeping or holding a database
lock.

A planning estimate for call concurrency is:

$$
C_{safe}=u\,\min\left(\frac{RPM\,L}{60},
\frac{TPM\,L}{60\,T}\right)
$$

where $L$ is average request latency in seconds, $T$ is average tokens per request,
and $u$ is a conservative utilization factor. This estimate is capped by provider
concurrency, worker capacity and run policy. It is not an availability guarantee.

Start below the measured/granted quota—often 60–70% for a new workload—and reserve
capacity for latency-sensitive traffic. On throttling, reduce only the affected
provider/model/Region bucket, honor retry timing, use bounded exponential backoff
with full jitter, and cautiously recover after a stable success window.

The Software Development Kit (SDK) retry mechanism is complementary. SDK retry
reacts after a call fails; platform admission control prevents a large offline run
from flooding the provider in the first place.

#### Fair scheduling and backpressure

A single 100,000-case run must not monopolize workers or provider capacity. The
scheduler should select eligible work across runs/tenants and then check the most
specific quota buckets. A run at its concurrency cap is skipped without blocking
another run.

Backpressure is visible state, not hidden worker sleep. Operators should be able to
distinguish:

- waiting for dataset materialization;
- waiting for worker capacity;
- waiting for provider quota;
- delayed retry after throttle;
- blocked by expired/revoked execution authority;
- cancelled or past deadline.

#### Correct finalization and reconciliation

Case workers are parallel, but run terminalization is a serialization point. The
finalizer locks the parent run, reevaluates authoritative case state and writes
aggregates idempotently. This prevents two last-case workers from each observing an
incomplete sibling and leaving the run stuck.

A periodic reconciler is not a workaround; it is the repair path for unavoidable
partial failure. It may:

- reclaim expired leases;
- finish cancellation after a worker dies;
- terminalize a run whose cases are already terminal;
- rebuild missing deterministic aggregates;
- stop work after grant expiry, revocation, deadline or hard budget.

The online path should still be correct. Reconciliation provides eventual repair,
not permission to ignore transaction boundaries.

#### Failure taxonomy additions

Task 004 categories remain, with operational detail sufficient to separate:

- provider quota delay (not yet a failed attempt);
- provider throttle after admission;
- credential expired and successfully refreshed;
- credential unavailable/revoked;
- target timeout versus evaluator timeout;
- materialization source failure;
- hard deadline/budget exhaustion;
- cancellation;
- stale fenced worker completion.

These distinctions prevent provider capacity or credential plumbing from appearing
as an agent-quality regression.

#### Options considered

##### Tie the run to the browser session

Rejected. Browser/network lifetime is much shorter and less reliable than batch work;
it also tempts workers to persist/replay user tokens.

##### Capture one token at submission

Rejected. It fails for long runs, leaks authority into durable storage and gives
logout ambiguous semantics.

##### Create every case synchronously

Rejected for unbounded datasets. It creates a large transaction and prevents quick
acceptance/cancellation. Batched materialization gives resumability and backpressure.

##### Set one global concurrency number

Rejected. Requests and tokens have different limits, and one global bucket creates
cross-model and cross-tenant head-of-line blocking.

##### Trust only SDK adaptive retry

Rejected as the platform policy. One client-level limiter can couple unrelated
resources/tenants, and retry begins only after capacity was exceeded. SDK retry stays
useful as a bounded adapter detail.

##### Add Amazon Simple Queue Service, Redis or Temporal now

Deferred. PostgreSQL can validate domain semantics, leases and scheduling locally.
External infrastructure becomes justified by measured isolation, throughput or
workflow requirements—not by the existence of a large dataset alone.

#### Observability and operator questions

The implementation should let an operator answer:

- Is the run materializing, runnable, quota-delayed, retry-delayed or stuck?
- Which provider/model/Region bucket is limiting throughput?
- How much capacity is reserved for production traffic?
- When did the worker last renew its lease?
- Did a credential rotate, expire or get revoked without revealing it?
- Will the run exceed its deadline, token budget or cost budget?
- Was a case invoked once logically even if multiple physical attempts occurred?
- Did reconciliation repair the run, and why?

#### Impact on future tasks

##### Task 005 — Promotion policies

Task 005 can consume evidence only after terminalization and authorization are
reliable. It must not depend on `RUNNING`, `MATERIALIZING`, throttle-delayed or
reconciliation-pending evidence.

##### Task 006 — Super Agent runtime

`CredentialProvider`, stable invocation identity, provider quota scopes, deadlines
and failure taxonomy become reusable execution-plane contracts. Online runtime may
use different priority/reservation policy while sharing the underlying concepts.

##### Infrastructure work

The queue, quota coordinator and artifact source remain replaceable. PostgreSQL may
evolve to Amazon Simple Queue Service (SQS), a distributed limiter or object storage
without changing EvaluationRun evidence semantics.

#### Interview takeaways

- An asynchronous API is durable only if its work and authority outlive the client.
- Authentication delegation and job durability are separate design problems.
- Leases need heartbeats and fencing when work can outlast the lease.
- Large inputs should be paged, checkpointed and materialized in bounded units.
- Rate limiting must usually cover both request rate and weighted work such as
  tokens, plus concurrency.
- Backpressure should become schedulable state rather than sleeping worker threads.
- Reconciliation is an explicit recovery mechanism in distributed systems.
- Provider throttling is an infrastructure signal, not model-quality evidence.

#### Post-implementation record

Task 004.1 is implemented by migrations `d971cdc2babf` and
`0041_exact_quality_cost`. Runs now persist a canonical request fingerprint,
materialization cursor/count/error, hard deadline and an immutable one-to-one
`EvaluationExecutionGrant`. Case work persists `not_before`, heartbeat time and a
stable logical invocation identity. Attempts also record heartbeat time. Monetary
run metrics and QualityObservations retain `NUMERIC(20,8)` values alongside the
display-oriented float. Database checks constrain dataset purpose/visibility,
dataset status, evaluator family/visibility, suite visibility, run/case state and
case failure category.

Accepted runs enter `MATERIALIZING`. `PostgresDatasetCaseSource` reads an immutable
dataset in ordinal pages and `RunMaterializer` commits one replay-safe batch at a
time. The `(run_id, case_id)` uniqueness rule and cursor update share the batch
transaction, so replay cannot duplicate logical work. The API immediately returns
the run ID and exposes materialized/total progress. Default batch size is 100 and
the default hard case limit is 10,000.

All worker mutation paths use the lock order **EvaluationRun, then CaseExecution(s)**.
Claims first find up to 100 eligible candidates without locking, skip saturated runs,
then lock the chosen parent and case. PostgreSQL uses `SKIP LOCKED`. This removes the
Task 004 head-of-line starvation bug while preserving per-run concurrency. Final
case completion locks the parent before checking siblings and rebuilding aggregates;
metric uniqueness makes the write idempotent. `EvaluationReconciler` uses the same
order and safely repairs terminal cases, expired cancellation leases, revoked grants
and deadlines when executed repeatedly or concurrently.

Leases are renewable through a fenced heartbeat. The worker waits for external calls
in heartbeat-sized intervals and aborts its write path when renewal loses ownership.
Targets and evaluators have independent default 30-second timeouts. Retry delay uses
bounded exponential growth with deterministic full jitter, persists `not_before`,
and releases the worker slot. Defaults are two target retries, two evaluator retries,
zero initial backoff for fast local execution, and a configurable 60-second ceiling.
The default run deadline is one hour. Logical target idempotency is SHA-256 over run,
case and stage and does not contain an attempt, lease or browser identity.

Submission hashes the complete behavior-relevant target/dataset/suite/baseline,
adapter/configuration and execution-policy snapshot. Same caller/key/fingerprint
reauthorizes and returns the existing run; a different fingerprint conflicts.
PostgreSQL savepoint/uniqueness handling gives concurrent identical submissions one
logical run. Baseline submission and comparison authorize both targets. Visible
case/evaluator/suite details now require centralized evaluation read permission.
Hidden filtering remains server-side, and artifact download authorizes the owning
run before resolving an opaque store key.

The execution grant contains exact run/target scope, `EVALUATE` operation, issuer,
service principal, policy version, deadline and revocation metadata; it contains no
credential. Workers use `RotatingFakeCredentialProvider` just in time, cache only in
memory, refresh before expiry, and force one safe refresh after an authentication
failure. Logout or browser closure therefore has no worker signal. Permission loss
affects later reads only. Super Admin revocation is explicit and audited, and
reconciliation drives the run to a terminal state.

`InMemoryRateLimitCoordinator` supplies deterministic scoped RPM, TPM and in-flight
admission using configurable quota, utilization and production reserve. It reserves
estimated tokens, reconciles actual usage, persists quota delay through
`not_before`, and exposes scoped throttle reduction/recovery operations. The worker
integrates admission before target invocation. Hard case, token, cost and deadline
budgets stop scheduling new cases while preserving completed evidence. This local
coordinator is process-local by design; a distributed deployment must replace it
with a shared adapter while keeping the contract.

Evaluator versions requiring references fail before adapter invocation. Unsupported
suite aggregation and `RUN_AGGREGATE` evaluators are rejected at immutable-version
creation. The old no-op evaluation-hook route is removed. Execution artifacts flow
through `ArtifactStore` into `EvaluationArtifact`; retrieval verifies byte count and
SHA-256 before returning content. The frontend contract now verifies OpenAPI request
and response schema fields as well as paths/methods. Studio polls through
`MATERIALIZING`, displays progress and requires an explicit cancellation confirmation.

Operational counters use an allowlist of non-secret labels for materialization,
admission delay, lease reclaim, heartbeat loss and terminal runs. Evaluators and
administrators with recovery permission can inspect them at
`GET /evaluation-operations/metrics`. No credential, case payload or hidden evaluator
configuration is accepted as a metric label.

The worker runs materialization and reconciliation in its normal polling loop. An
operator can also run one repair pass with:

```powershell
.venv/Scripts/python.exe -m services.studio_api.evaluation_worker --reconcile-once
```

Known limits are explicit: the quota coordinator and credential cache are in-process,
the artifact adapter is local disk, and PostgreSQL remains the dispatcher. These are
replaceable boundaries for distributed rate limiting, workload-identity token brokers,
S3 and SQS/Temporal when measured deployment needs justify them. No Task 005 policy,
provider integration, promotion action or lifecycle/registry mutation was introduced.

Task 004.2 subsequently replaced the flat run-qualified quota key, unfenced
materialization cursor, fixed 100-case dispatch scan, oldest-run reconciliation and
full-run per-completion scans described above. This record documents the 004.1
vertical slice; the Task 004.2 post-implementation record contains the final
distributed-correctness behavior and its remaining process-local limitations.



---

## Source 15

**docs/design/004.2-evaluation-distributed-correctness-closure.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.2-evaluation-distributed-correctness-closure.md)

### Task 004.2 Design — From Local Guarantees to Distributed Guarantees

Companion implementation prompt:
[`codex/004.2-evaluation-distributed-correctness-closure.md`](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004.2-evaluation-distributed-correctness-closure.md)

#### Problem

Task 004.1 added the right concepts: durable grants, credential rotation, batched
materialization, heartbeats, quota admission, reconciliation and exact costs. The
implementation passes its current tests, but several stated guarantees collapse when
more than one run or materializer participates.

Task 004.2 does not add more features. It makes the existing claims true at their
stated scope.

#### Core design lesson

A component can be concurrency-safe internally while the system remains incorrect at
a broader scope. Examples from the current implementation:

- a run-scoped limiter is correct for one run but does not protect a provider shared
  by many runs;
- a replay-safe unique constraint prevents duplicate rows but does not prevent a
  duplicated materialization page from advancing progress twice;
- scanning 100 candidates works in small tests but is not a fairness guarantee;
- a heartbeat preserves ownership but can incorrectly extend work past a deadline;
- a timeout can fence a late result without actually stopping the physical call.

The review standard is therefore: **state the scope of every guarantee and test it
with at least two independent actors at that scope.**

#### Hierarchical quota model

One invocation consumes several budgets at once:

```mermaid
flowchart TB
    P["Provider/account/Region/model"] --> T["Tenant or project"]
    T --> R["Evaluation run"]
    R --> W["Worker capacity"]
    W --> I["Admitted invocation"]
```

Admission succeeds only if all required scopes can reserve Requests Per Minute
(RPM), Tokens Per Minute (TPM), and concurrency atomically. A run limit partitions or
constrains parent capacity; it never creates new provider capacity.

An in-memory implementation remains useful for deterministic tests and one process.
It cannot coordinate several pods. The contract should allow a shared adapter later,
but cloud infrastructure is deliberately deferred.

Adaptive behavior is part of admission, not decorative state. A throttle signal must
lower effective capacity for the affected parent scope. Every call releases in-flight
capacity through a `finally` path, while token reservations reconcile actual usage
when available.

#### Single-owner materialization

Materialization is its own leased workflow:

```mermaid
sequenceDiagram
    participant M as Materializer
    participant DB as PostgreSQL
    participant S as Dataset source
    M->>DB: Claim run + lease + fence
    M->>S: Read immutable page
    M->>DB: Lock run and verify fence
    M->>DB: Insert logical cases + advance token
    M->>DB: Release/renew claim
```

The unique `(run_id, case_id)` constraint remains the final duplicate guard. Progress
must advance from rows actually committed under the active fence, not from how many
items the source returned.

A continuation token is preferable to assuming ordinal values are contiguous. That
keeps the same domain contract usable when dataset cases later come from an immutable
object-store manifest.

#### Fair scheduling

Fairness must be defined over runs before cases. Selecting the first fixed number of
cases lets one large run fill the entire candidate window.

The chosen implementation may use persisted last-served time, round-robin run
selection, weighted tenant queues or another explicit algorithm. It must provide
bounded starvation and preserve per-run concurrency under concurrent dispatchers.

Fairness and priority are different:

- fairness prevents one peer from monopolizing capacity;
- priority reserves capacity for more important traffic;
- quotas enforce an external or financial boundary.

#### Due-driven reconciliation

Reconciliation should select repairable state, not merely active state. Useful due
conditions include:

- expired case or materialization lease;
- cancellation with remaining nonterminal cases;
- expired/revoked execution grant;
- run deadline reached;
- all cases terminal while parent is nonterminal;
- deterministic aggregates missing;
- `next_reconcile_at` reached.

This prevents an old healthy run from being selected repeatedly while newer broken
runs wait.

#### Incremental accounting

For a run with $N$ cases, scanning all $N$ cases after every completion costs roughly
$O(N^2)$. Materialization may be batched while execution still becomes unscalable.

Run counters should be updated transactionally when a case crosses into a terminal
state. Idempotency can be enforced through a per-case `accounted_at`/version marker or
by deriving counters through indexed database aggregation at bounded checkpoints.

Final metric aggregation should use database aggregation or bounded streaming.
Keeping sample count, missing-value policy and provenance explicit is more important
than retaining every ORM object in memory.

#### Timeout versus cancellation

These are separate guarantees:

| Mechanism | Guarantees |
|---|---|
| lease + fence | stale worker cannot commit |
| application deadline | system stops accepting useful work after a time |
| transport timeout | network operation returns within a bound |
| cooperative cancellation | adapter attempts to stop active work |
| logical invocation ID | duplicate physical attempts map to one operation |

`Future.cancel()` does not terminate a Python function already running in a thread.
Production adapters therefore need transport deadlines and idempotent invocation;
the worker also needs bounded resources when an adapter violates its contract.

#### Deployment portability

The domain remains cloud-neutral. A later deployment design can map the same ports to
different services:

| Platform need | DigitalOcean option | AWS option |
|---|---|---|
| container orchestration | DigitalOcean Kubernetes | Elastic Kubernetes Service |
| relational system of record | Managed PostgreSQL | Relational Database Service for PostgreSQL |
| large artifacts | Spaces object storage | Simple Storage Service |
| shared quota/lease coordination | PostgreSQL or future managed cache | PostgreSQL or managed cache |

DigitalOcean may be attractive for the learning/portfolio environment because its
managed Kubernetes control plane and service catalog are simpler to reason about.
The final choice should compare total monthly cost, managed database availability,
egress, load balancers, backups, observability and operational time—not compute price
alone.

Task 004.2 implements none of these products. Provider-neutral boundaries let us
choose later using measured requirements.

#### Documentation and learning workflow

The design note should be generated collaboratively but owned intellectually by the
developer. Codex may write the first complete draft and post-implementation record.
The human review should verify:

1. I can restate the requirement and invariants without reading this page.
2. I can explain the chosen option and at least one rejected alternative.
3. I can trace one failure scenario through persisted state.
4. I know which guarantee is local, process-wide, cluster-wide or provider-wide.
5. I can name the measurement that would justify the next infrastructure change.

This gives the learning value of handwritten notes without spending hours formatting
material that a tool can draft reliably.

#### Options rejected

##### Increase candidate scan from 100 to a larger number

Rejected. It delays the failure but does not establish fairness.

##### Use one key containing every quota dimension

Rejected. It isolates leaf runs instead of enforcing shared parent capacity.

##### Depend only on uniqueness constraints for materialization

Rejected. Row uniqueness does not make progress counters/cursors exactly-once.

##### Add Redis immediately

Deferred. First make the hierarchy and reservation semantics correct behind an
interface. A distributed adapter can then preserve tested behavior.

##### Treat green tests as proof of the written design

Rejected. Tests prove only the scenarios they force. Every distributed guarantee
needs adversarial multi-actor coverage.

#### Interview takeaways

- Scope is part of a consistency guarantee.
- Atomic multi-resource reservation requires rollback when any child scope fails.
- Unique rows do not automatically imply exactly-once progress accounting.
- Fixed scan windows are optimizations, not fairness algorithms.
- Reconciliation needs an eligibility policy of its own.
- Fencing protects writes; it does not cancel external side effects.
- Batched ingestion does not help if per-item accounting repeatedly scans all data.
- Cloud portability comes from stable boundaries, not from avoiding every managed
  service.

#### Post-implementation record

Task 004.2 is implemented by migration `0042_distributed_correctness`. The migration
adds materialization lease/fence state, persisted scheduler and reconciliation
cursors, per-run accounting totals, per-case accounting markers and scalar execution
measurements, plus indexes that match claim, repair and scheduler queries.

##### Quota hierarchy and adaptive admission

Each physical provider request atomically reserves RPM, estimated TPM and in-flight capacity at four
independent scopes, in this order:

1. provider/account/Region/model or deployment;
2. tenant/project inside that provider scope;
3. evaluation run inside that tenant scope;
4. local worker-process capacity.

If any scope rejects admission, every earlier mutation is rolled back. Successful
completion reconciles estimated tokens to actual tokens at every scope. When usage is
unavailable, the conservative estimate remains charged for the current window, while
in-flight capacity is always released. Evaluation admission applies the configured
production reserve at the provider parent. Run and tenant limits therefore constrain
the shared parent rather than creating independent capacity.

Throttle signals lower the admission factor only for the affected provider parent.
Provider retry timing is persisted when supplied; otherwise the worker uses bounded
exponential full jitter. `stable_success` can raise the factor by 0.05 only after the
configured stable window. A retry performs a new full hierarchical reservation.

`RateLimitCoordinator` is the adapter contract. The included implementation is
thread-safe and deterministic within one process. It is explicitly **not**
cluster-wide enforcement; multiple worker processes require a future PostgreSQL,
Redis or managed implementation of the same atomic contract.

##### Materialization claim protocol

A materializer first commits an owner, monotonically increasing fence and expiring
lease on one run. It then reads the immutable source page outside a transaction.
The commit transaction locks the run and verifies owner, fence, lease, cancellation,
grant and deadline before inserting cases and advancing the opaque continuation
token. The default PostgreSQL source orders by immutable `(ordinal, case_id)` and
encodes both in its token, so correctness does not assume dense ordinals.

`materialized_cases` advances by rows actually inserted under the current fence.
The run enters `QUEUED` only when that count exactly equals the
published dataset count. A stale owner cannot advance state, duplicate delivery is
absorbed by `(run_id, case_id)`, and an unexpectedly exhausted source fails the run
instead of queuing incomplete work.

##### Scheduling and reconciliation fairness

Dispatch selects a runnable run before selecting its next case. Runs with no
`last_dispatched_at` are served first, followed by least-recently served and then
creation order. The timestamp is persisted in the claim transaction. PostgreSQL
locks both the run and case with `FOR UPDATE SKIP LOCKED`; bounded retry handles the
brief interval in which a peer owns the only eligible run. There is no candidate
case scan window. Task 004.3 filters saturated, delayed and unauthorized runs before
fairness ordering and rechecks concurrency under the run lock before locking a case.
The contention retry tests runnable and materializing states together in one snapshot,
so a peer completing materialization cannot cause a false empty-work response.
No run lock survives provider admission or target invocation.

Reconciliation orders only due runs by persisted `next_reconcile_at`. A healthy run
is moved forward by 30 seconds, allowing later repairable runs bounded progress.
Task 004.3 uses independent pages of at most 200 cases per repair category (at most
600 cases per pass), so healthy pending rows cannot conceal expired ownership or
terminal accounting. It repairs stale materialization ownership,
expired case leases, cancellation, grant revocation, deadlines, unaccounted terminal
cases, terminal parents and missing metrics. Repair reason and outcome are written
to the existing secret-safe audit boundary. Concurrent passes retain the canonical
run-then-case lock order and idempotent accounting marker.

##### Bounded accounting and aggregation

The transaction that makes a case terminal also sets `accounting_applied` and updates
run totals for completed, failed and cancelled cases, input/output tokens, calls and
exact decimal cost. The run lock and marker make retries and fenced late writes
idempotent. Budget checks read these totals and cancel pending work with one indexed
database update; they no longer deserialize every prior execution after each case.

Task 004.3 terminal readiness uses transactional counters, with one integrity count
at finalization rather than a count after every completion. Accounting repair
withdraws existing metrics and observations immediately and replaces them only when
all accounting is complete. Final quality means and sample counts are
computed with SQL grouping. Scalar latency, token, call and cost metrics come from
typed case columns and run accumulators; p95 uses an ordered scalar query. Result and
case ORM collections are never loaded wholesale. The resulting execution work is
approximately linear in case count, with bounded materialization and repair batches.

##### Deadline and credential contract

Each call receives an absolute deadline equal to the minimum of its case/evaluator
timeout, run deadline and execution-grant deadline, plus a stable logical invocation
ID and cooperative cancellation event. Heartbeats recheck cancellation and grant
revocation and cap the lease at that same deadline. The worker uses a fixed-size call
pool. If an adapter ignores cooperative cancellation, the attempt becomes a
non-retryable timeout after a bounded grace period; this prevents overlapping retries
and unbounded thread creation. Late results have no write path and still fail the
case fence.

The deterministic fake adapter honors cancellation and the transport deadline.
Integrated tests run work across worker instances, inject one authentication-expired
response, refresh once with the same logical invocation ID, and verify that neither
credentials nor duplicate evidence appear in persistence or API responses.

##### Validation and remaining limits

Deterministic tests cover shared provider capacity across runs and tenants, TPM
reconciliation, partial rollback, failure release, adaptive recovery, model isolation,
production reserve, a run with more than 100 pending cases, due reconciliation,
incremental accounting, active-call deadline fencing and full-path credential
rotation. PostgreSQL tests force concurrent materializer and dispatcher races.

The artifact store and credential cache remain local adapters. Quota enforcement is
coordinator-instance-local: worker instances share capacity only when supplied the
same coordinator. Independent processes require a shared adapter. Call pools are
bounded per worker instance, not across all worker instances or processes.
Cooperative cancellation can bound only adapters that honor the
contract; violating adapters consume one of the fixed call-pool slots until their
physical call returns. No promotion, certification, publication, deployment,
lifecycle mutation, cloud service or provider credential was added.


#### Independent review after implementation

Commit `64c1440901da9b93a08648af9186e338a4392777` is **conditionally
accepted**. CI is green and the implementation establishes the intended mechanisms,
but the following claims require Task 004.3 before Task 005 may consume the evidence:

1. Authentication refresh invokes the provider twice under one quota reservation, so
   not every physical request receives hierarchical admission. Provider-backed
   evaluators also bypass this boundary.
2. Target adapters receive deadlines, cancellation and logical identity, but evaluator
   adapters do not yet receive the equivalent external-call context.
3. Run-first scheduling can repeatedly select an oldest run that is saturated or has
   invalid authority, temporarily blocking a newer runnable run.
4. Normal completion still executes run-wide case counts after every case. An index
   bounds memory but does not make total rows visited linear.
5. Reconciliation mixes healthy pending cases, expired leases and accounting repairs
   in one ordered 200-row page. Early pending rows can hide a later anomaly. It can
   also aggregate before all accounting backfill is complete, leaving stale metrics.
6. PostgreSQL coverage proves active-owner exclusion, but not the required expired
   lease takeover in which the stale materializer resumes after the new owner commits.

The process-local quota limitation and fixed-pool containment of non-cooperative calls
remain documented limitations, not distributed or physical-cancellation guarantees.
The focused closure contract is
[`codex/004.3-evaluation-closure-verification.md`](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004.3-evaluation-closure-verification.md),
with rationale in
[`docs/design/004.3-evaluation-closure-verification.md`](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.3-evaluation-closure-verification.md).

Task 004.3 subsequently closed these findings. Its post-implementation record contains
the corrected algorithms and local SQLite, PostgreSQL, frontend and Compose validation.
The independent review above is retained as the historical reason for the closure task.



---

## Source 16

**docs/design/004.3-evaluation-closure-verification.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.3-evaluation-closure-verification.md)

### Task 004.3 Design — Close the Last Evaluation Correctness Gaps

Companion implementation prompt:
[`codex/004.3-evaluation-closure-verification.md`](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/004.3-evaluation-closure-verification.md)

#### Why this task exists

Task 004.2 added the right distributed-systems mechanisms: hierarchical admission,
materializer fencing, persisted fairness state, incremental counters, bounded call
pools and due-driven reconciliation. Review of the implementation found a smaller but
important distinction between **having those mechanisms** and **using them on every
path where their guarantees are required**.

Task 004.3 is a closure task, not a redesign. Its purpose is to make the implementation
and documentation agree under adversarial concurrency and large datasets before Task
005 treats evaluation output as promotion evidence.

#### Decision 1: quota the physical request

The stable logical invocation ID makes retries idempotent, but provider quotas measure
physical traffic. An authentication refresh can therefore be one logical invocation
and two physical requests. Each request needs a separate atomic hierarchical
reservation. The same rule applies to an LLM-backed evaluator.

This separates three concepts that should not be conflated:

| Concept | Identity/accounting rule |
|---|---|
| logical invocation | stable across safe retry |
| physical attempt | distinct correlation and one provider admission |
| persisted evidence | committed once behind the case fence |

#### Decision 2: external-I/O adapters share one envelope

A deterministic evaluator is an in-process function. An LLM judge is an external
provider call. Both implement evaluator semantics, but only the latter needs
credentials, admission and transport cancellation. The evaluator contract therefore
needs an execution context capable of carrying a deadline, cancellation signal and
logical identity without importing any provider SDK into the domain.

#### Decision 3: fairness applies only among runnable work

Least-recently-served ordering is useful only if the selected run can yield a case.
A saturated run, revoked grant or future `not_before` must not sit at the head of the
ordering and cause repeated empty claims. Eligibility and ordering are separate:

1. determine runs that can yield work now;
2. order those runs by persisted fairness state;
3. lock one run and one case;
4. update fairness state only for a successful claim.

The design must not rely on inspecting an arbitrary first K runs or cases.

#### Decision 4: counters decide normal completion

An indexed `COUNT` still visits matching index entries. Performing it after every case
can therefore produce quadratic total database work even when the number of SQL
statements is constant. The normal path should decide readiness from transactionally
maintained counters:

`completed + failed + cancelled == total_cases`

Reconciliation may perform bounded or one-time integrity checks because it is the
repair path, not the hot path.

#### Decision 5: repair categories cannot share one front window

If a query mixes all pending rows with expired leases and unaccounted terminal rows,
an early page of healthy pending rows can hide the very anomalies reconciliation is
supposed to repair. Category-directed queries make urgency and progress explicit.

Aggregation belongs after accounting completeness. If repair changes counters after
metrics exist, the aggregate and quality-observation write must be idempotently
replaced or versioned; otherwise the platform can expose stale promotion evidence.

#### Decision 6: test takeover, not only exclusion

Showing that a second materializer cannot claim an active lease is useful but
insufficient. The dangerous transition is lease expiry: a new owner commits while the
old owner later resumes. A barrier-controlled PostgreSQL test makes the fence guarantee
observable and protects it from regression.

#### What remains intentionally local

The in-memory quota coordinator and credential cache remain process-local adapters.
The fixed call pool bounds damage from a non-cooperative adapter but cannot physically
stop an external operation that ignores its deadline and cancellation signal. A future
deployment may supply shared coordination and provider-native transport cancellation
without changing evaluation evidence semantics.

#### Task 005 boundary

Task 005 may consume evaluation evidence only after Task 004.3 is accepted. Task 004.3
still measures and repairs; it must not promote, certify, publish, deploy or mutate an
AgentVersion lifecycle.

#### Post-implementation record

The working implementation uses migration `0043_evaluation_closure` to persist and
backfill the scheduler's `max_concurrency` value from each immutable execution policy.
Task 004.3 is implemented and locally verified by the checks recorded below.

- Targets and provider-backed judges share `_provider_call`: each physical request,
  including authentication refresh, reserves all quota levels and releases once in
  `finally`. Refresh preserves logical identity and the stage deadline, but creates a
  new physical attempt/correlation ID. Unknown usage retains the conservative token
  estimate; known zero usage reconciles to zero.
- Provider evaluators receive ephemeral credentials, non-secret metadata, effective
  deadlines and cancellation events. Local deterministic evaluators remain provider
  free. Queued calls check cancellation/deadline before invoking an adapter; returned
  values are checked against deadline and current execution authority.
- Run eligibility checks live concurrency, grant validity, cancellation, deadlines
  and due cases before persisted least-recently-served ordering. PostgreSQL uses
  `SKIP LOCKED`; concurrency and authority are rechecked under the run lock. There is
  no fixed run or case candidate window. Contention retry checks runnable and
  materializing states in one database snapshot, so a peer's materialization commit
  cannot create a false empty-work response between separate eligibility reads.
- Normal completion reads transactional terminal counters. Only final readiness
  performs the integrity count and SQL aggregation. Scale tests reject broad case
  reads during ordinary completion at 20, 180 and 500 cases.
- Reconciliation uses separate pages of up to 200 cases for pending cancellation or
  deadline work, expired ownership and terminal accounting (up to 600 total per pass).
  Remaining repairs are immediately rescheduled. Accounting repair deletes obsolete
  metrics and observations in the same transaction, so intermediate pages cannot
  expose stale evidence; missing metrics preserve rebuild intent across restart.
  Final aggregation replaces metrics and observations idempotently after all repairs.
- PostgreSQL tests force expired materializer lease takeover: B commits while A is
  blocked reading, A resumes behind a stale fence, and restarted materializers finish
  multiple pages with an exact logical row count and no early queue transition.

The quota coordinator and credential cache are instance-local in-memory adapters;
workers must share an instance to share capacity within one process. Independent
processes need a future shared coordinator. The 32-thread pool is per worker instance,
not a cluster-wide or process-wide cap. Cancellation fences late results but cannot
physically stop an adapter that ignores the signal; its thread remains occupied until
it returns. Unknown token usage remains estimated. No Task 005 lifecycle capability,
real credentials or cloud infrastructure is introduced.

##### Validation record

Local validation completed on 2026-09-20:

| Check | Result |
|---|---|
| Full SQLite suite | 109 passed; 12 PostgreSQL-only tests skipped |
| Full PostgreSQL 17 suite | 121 passed, including concurrent claims and forced lease takeover |
| Alembic migration upgrade and metadata drift | Passed against both databases through migration-backed fixtures and `command.check` |
| Frontend tests | 8 passed |
| Frontend TypeScript and production build | Passed |
| `docker compose config --quiet` | Passed |
| `git diff --check` | Passed |

These are local equivalents of the repository CI checks, not a claim that a remote
CI run was triggered. Earlier PostgreSQL attempts were interrupted by database
recovery and exposed a dispatcher race; the final complete run passed after recovery
and the snapshot fix. Deadline and repair scheduling tests now use controlled clocks
instead of assuming database setup completes within a short wall-clock interval.
The roadmap/index advanced only after the required local checks passed. Task 005
remains unimplemented.



---

## Source 17

**docs/design/005-promotion-policy-hidden-certification.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md)

### Task 005 Design — Promotion Policy and Hidden Certification

Status: DONE for Task 005 offline scope; 005.1 and 005.2 remain subsequent tasks.
See the post-implementation record for actual behavior, verification and limits.
Companion: [implementation prompt](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/005-promotion-policies-hidden-certification.md).
Prepared 2026-09-27 against repository baseline 3625312 and the Task 004.3 closure.

#### Context and scope

Project discussions establish three products: Studio control plane, Super Agent runtime, and Travel Experience. Task 004–004.3 owns durable evaluations; Task 002 already owns promotion requests, reviews, decisions and scoped Role-Based Access Control (RBAC). Task 005 consumes their evidence. Task 006 owns runtime orchestration.

The September 20 environment discussion and September 23 Stage 5 workbook add independently tagged Studio/runtime releases, environment-specific Model Context Protocol (MCP) bindings, controlled production side effects, shared authorized retrieval options, and deployment/traffic separation. These are carried into 005.1 and 005.2. Cross-account deployment technology remains an adapter choice; neither Amazon Elastic Kubernetes Service nor DigitalOcean infrastructure is required for these tasks.

This is a recommended implementation baseline, not a claim that every default was previously agreed. Defaults below make development executable and may be changed through versioned policy.

#### Delivery sequence

1. 005: evidence eligibility, policy decisions, certification, approvals, hidden controls, Studio workflow.
2. [005.1](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md): bindings, platform release compatibility and evidence context.
3. [005.2](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.2-environment-release-rollout-rollback.md): releases, registry integration, local rollout and rollback.

Each is an independently verified checkpoint. The whole promotion phase is complete only after all three. Preserve earlier invariants; update tests when explicitly replacing a lifecycle assumption, never remove coverage to obtain a passing run.

#### Architectural decisions

##### Decision 1 — Evidence and policy decisions have different owners

Evaluation workers never approve, certify, deploy or publish. A deterministic policy service consumes authoritative database evidence. Caller-supplied metrics are not trusted. Policy evaluation performs no model calls.

Use a PromotionPolicy with immutable PromotionPolicyVersion, PolicyEvaluation with per-gate outcomes, CertificationRecord, CertificationEvent, and scoped PromotionException. Reuse PromotionRequest, PromotionReview, PromotionDecision and AuditEvent. Conceptual names may adapt to existing conventions.

A policy version contains explicit target transition/environment, risk selector, required evidence groups, allowed exact suite/dataset/evaluator identities, coverage, minimum sample count, maximum evidence age, named metric thresholds and direction, baseline requirements, required review stages, override rules and validity duration. Unknown metrics, units, selectors, unsupported operators or ambiguous policy resolution fail closed. Do not execute uploaded code or arbitrary expression strings.

Policy outcome is PASS, FAIL or INCOMPLETE. A known failing gate produces FAIL; otherwise any missing/invalid evidence produces INCOMPLETE; all required gates passing produces PASS. Gate outcomes retain missing and failing reasons independently. An unavailable judge is missing evidence, not a quality score.

##### Decision 2 — Exact evidence eligibility

Require COMPLETED runs, no unresolved accounting/repair state, exact frozen target and required dataset/suite/evaluator versions, minimum coverage and samples, compatible baseline when required, and age within policy. Defaults require full required-case coverage and no execution/evaluator failures. Semantic test failures are valid evidence assessed by thresholds. Partial or zero-sample runs cannot pass.

Resolve risk from governed manifest metadata plus dependency classification, not a request parameter. For 005, registry administrators select an explicit approved policy mapping and reviewers validate the risk classification; a builder cannot downgrade risk to bypass a gate. 005.1 adds binding side-effect classification and escalation.

Store evidence content fingerprints covering authoritative relevant metrics, denominators, provenance and completion/repair generation. Task 004 reconciliation can replace metrics and QualityObservations: a run ID alone is insufficient. Revalidate fingerprints transactionally before approval, certification and later release. Coordinate with reconciliation using a documented shared lock order or durable revision protocol. Preserve previous decisions as history and append supersession/invalidation; never rewrite an old PASS into a different historical result.

##### Decision 3 — Certification is an assertion with limited validity

Certification attaches to exact manifest/version digest, policy version, evidence fingerprint, approved scope, issuance, expiry and explicit assumptions. 005 certificates are scoped to the evidence/invocation context available today and are not proof of production bindings. 005.1 attaches a versioned binding-context assertion; 005.2 requires it for production release.

Recommended defaults:
- new policy publication affects new requests; an authorized activation/revocation action explicitly controls existing validity;
- corrected evidence fingerprint, revoked certificate, incompatible contract, expanded binding permissions or changed manifest blocks reuse;
- expiry blocks new promotion and release; existing serving exposure is handled explicitly in 005.2;
- dataset retirement for future use does not silently rewrite past evidence; a separate invalidation action can invalidate affected assertions.

Use an injectable clock. Validity is computed from immutable issuance plus append-only events/current revocation projection, not a periodic job alone.

##### Decision 4 — Independent approval and bounded exceptions

Keep current role names and centralized permission checks. Owners request promotion; evaluators manage/run hidden certification; Super Admins approve and manage policies. Add explicit permissions rather than hard-coded role checks in routes.

Keep existing production independence excluding requester, owners captured at submission, and current owners. Extend independent approval to certification. Required review stages must be satisfied by distinct authorized reviewers as policy specifies. Preserve current any-rejection veto: a later approval does not erase a recorded rejection. A new request or explicit permitted override resolves it.

Hard non-overridable gates: immutable identity/provenance, evidence completeness/freshness, authorization, independence, severe safety violations, unsupported compatibility and side-effect permission boundaries. Only gates marked overridable may receive an exception; it records gate IDs, reason, actor, expiry, target and policy/evidence fingerprint. Production exceptions require a second independent authorized identity distinct from requester/owners and exception issuer. The exception does not turn the original failed metric into a passing metric. Audit the authorization to proceed separately.

Bootstrap DRAFT -> DEV_READY requires valid manifest and explicit review, not evaluation of a still-mutable version. Submission freezes it as today. UAT_READY and CERTIFIED require their configured evidence policies. CERTIFIED issuance and transition commit together. STAGING/PRODUCTION approvals require a valid certificate but remain lifecycle approvals until release integration in 005.2. Deprecation is an administrative retirement action, not a quality test; preserve registry retirement behavior and pending release invalidation.

Legacy decisions remain readable. Do not fabricate certificates for previously approved versions. Existing higher-stage versions need fresh evidence for new certification/release actions.

##### Decision 5 — Hidden certification response shaping

Reuse hidden dataset and evaluation execution permissions; do not create a duplicate evaluator runner. Builders receive coarse pending/pass/fail/incomplete/expired status and allowed visible gate explanations. Hidden scores, thresholds, rubric text, cases, counts, artifacts and identifying error details remain restricted, including in audit payloads and policy-detail endpoints.

Default anti-probing policy: certification launches are evaluator/admin-only; at most 3 accepted requests per agent per rolling 24 hours (demo default, configurable), with caller idempotency not consuming another attempt. Count attempts across versions and identities to prevent trivial evasion. Enforce persisted atomic reservations; policy changes/reset actions are privileged and audited. Do not expose remaining hidden attempt details unless allowed by the summary policy.

#### Transactions and interfaces

Use short transactions with consistent lock ordering shared with existing promotion and evaluation repair code. No provider calls under locks. Evaluate pure rules from a consistent snapshot; persist decision and audit atomically. On final approval, recheck current authorization, pending request, target/source, policy activation, evidence fingerprint, time validity, reviews and exception scope. A stale result requires a new decision.

Provide authorized APIs for policy publication/activation, request policy assessment, certification launch/status, certificate history/revocation, and exception request/approval. Reuse existing decision endpoints, enforcing gates there as well as new endpoints. Include caller-scoped idempotency and request fingerprints for creation actions, bounded pagination, typed error codes and safe response models.

Studio promotion detail should show actionable visible blockers, evidence provenance where permitted, reviewer requirements, certificate validity and history. Disable unavailable actions for usability; enforce everything in backend. Keep frontend contract drift checks.

#### Local demonstration and acceptance

Seed deterministic examples: passing candidate, low quality, incomplete evidence, expired evidence, hidden certification, policy change and exception. Numeric quality thresholds are illustrative local fixtures, never universal production recommendations. Seeds are explicit and repeatable, not automatically enabled production policy.

Verify missing/partial/zero-sample/foreign-version evidence blocks; unknown metrics cannot pass; repaired evidence cannot be approved under an old fingerprint; no owner can self-certify/approve production; exceptions cannot waive hard gates; hidden content cannot leak through any new surface; simultaneous approvals issue one decision/certificate; migration preserves prior history.

#### Options and evolution

A mutable score field loses provenance. A rules engine embedded in every route duplicates policy. A single permanent CERTIFIED boolean cannot represent expiry or binding assumptions. A small typed deterministic policy interpreter and immutable assertions preserve those distinctions without introducing an external policy product.

Potential scale improvements: indexed evidence selection, cached policy compilation keyed by digest, revocation projections and bounded repair events. Cache keys must include policy/evidence context and validity. Metrics: policy outcome/reason counts, stale decision rejection, time awaiting reviews, certification expiry and denied hidden attempts, without hidden labels in builder-visible telemetry.

#### Interview takeaways

Explain why successful execution differs from passing quality, why approval must recheck evidence, how certification can expire while its history remains immutable, and why evaluator credentials cannot authorize promotion.

#### Post-implementation record

Completed 2026-10-08. This implements offline promotion authority only; binding
compatibility, deployment, traffic, renewal and runtime enforcement are not claimed.

##### Data and transaction boundaries

`005_promotion_policy` adds policy versions/activation, governed risk, request
bindings, immutable assessments, certificates/events, exceptions, idempotency
receipts and per-agent hidden launch accounting. It adds `target_digest` and
`evidence_revision` to evaluation runs. Existing runs receive an empty digest and
must be rerun to become eligible; existing decisions remain readable and grant no
certificate. The additive `005_history` migration adds `PolicyEvaluationEvent`
with a unique assessment/kind constraint and a replacement assessment reference.
Both migrations support fresh databases and upgrades; downgrade deletes their
records, so export/back up history before intentionally rolling back.

The exact enforcement is in [promotion_domain.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/promotion_domain.py):
`assess`, `_fresh_assessment`, `authorize_approval`, `observe_assessment`,
`certificate_status` and `reserve_hidden_attempt`. `domain.decide` calls the
authority for the original decision endpoint. Policy validation/evaluation is in
[promotion_policy.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/promotion_policy.py), and database
records are in [promotion_models.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/promotion_models.py).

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

##### Policy and history semantics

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

##### Interfaces and Studio

Routes live in [promotion_api.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/promotion_api.py).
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

##### Recovery, demonstration and operational limits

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

##### Observed validation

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

Evidence: [policy tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_promotion_policy.py),
[closure tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_promotion_closure.py),
[migration tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_migrations.py),
[frontend tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/apps/studio_web/src/test/promotion.test.tsx), and the
[OpenAPI contract](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/apps/studio_web/src/api/openapi-contract.json).
The worked race, named tests, alternatives and exercises are in
[learning chapter 9](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md).



---

## Source 18

**docs/design/005.1-environment-bindings-platform-compatibility.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md)

### Task 005.1 Design — Environment Bindings and Platform Compatibility

Status: DONE - control-plane implementation locally verified on 2026-10-09.
Companion: [prompt](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/codex/005.1-environment-bindings-platform-compatibility.md).

#### Problem and constraints
An approved agent can behave differently against another MCP server, data index or runtime.
Studio and Super Agent have independent release schedules. The main branch is integration
state; builders consume deliberately selected immutable deployments. This task records
that context without requiring cloud infrastructure.

#### Decisions and domain
- Add immutable EnvironmentBindingVersion and BindingSetVersion scoped to environment,
  tenant/project where available, logical dependency/version, contract digest, endpoint
  reference, non-secret service-identity/secret reference, allowed operations, side-effect
  class, data-access policy and quota scope. Do not store credentials in manifests or APIs.
- Keep DEV, UAT, STAGING and PROD. CERTIFIED is an assertion/lifecycle milestone, not an environment.
- Add immutable PlatformRelease records for Studio and runtime with image/artifact digest,
  source commit, readable tag, supported manifest/contract versions and capability flags.
  Environment platform selection is explicit; a new main commit or tag does not change it.
- Add BindingValidation/context evidence and CertificationContextAssertion linking the
  005 certificate to exact binding set, platform compatibility, evidence and validity.
  Preserve original certificates; append new assertions for new contexts.
- Binding administration and risk classification require explicit privileged permissions.
  Resolve effective risk conservatively from governed policy plus all dependency classes.
  A builder cannot label a write tool read-only to obtain an easier policy.

#### Dependency matrix
| Dependency | Default nonproduction binding | Required recorded assurance |
|---|---|---|
| Ticket creation | Sandbox/test queue with restricted identity | Contract parity; downstream idempotency and enforced resource scope |
| Booking/payment | Sandbox | Production release blocked without explicit bounded production-test policy |
| Retrieval | Authorized read-only production, sanitized snapshot or certification index | Document/tenant access, index/pipeline version, freshness and quotas |
| Maps/search | Approved read-only binding | Access, contract and quota compatibility |

Access classification is EXACT, EQUIVALENT, SANDBOX or CONTRACT_ONLY. EQUIVALENT requires
privileged attestation plus evidence and expiry; it is not a builder checkbox. A read-only
production index may avoid full reindexing, but requires the data owner's authorization.
A permission label in Studio does not enforce remote permissions: record enforcement
attestations and their source. Local fake bindings prove control-plane behavior only.

Changing endpoint/contract, model/runtime behavior, permitted operations, identity scope,
data authorization or required evidence invalidates context reuse according to versioned
rules. Benign metadata edits may be exempt only if explicitly excluded from the canonical
behavior digest. Dataset/index freshness is policy-controlled; do not automatically require
certification for every newly indexed document or silently ignore semantic pipeline changes.

#### Runtime/platform compatibility
Use explicit supported schema/contract ranges and capabilities, not tag string ordering.
Record enabled builder capabilities per environment. Adopt expand -> migrate -> contract:
deploy consumers able to read old/new contracts before producers emit new contracts.
Feature flags control availability; they do not isolate data, credentials or side effects.

005 has existing invocation configuration snapshots. Extend new evaluation submissions
to pin binding context and platform digest behind EvaluationTargetInvoker. Never resolve
latest bindings while a run executes. Historical runs with absent context remain readable
but cannot attest production context. Reuse service credentials/deadlines/admission from
Task 004; do not duplicate token refresh.

#### API/UI, security and operations
Add authorized publish/read/retire binding sets, platform release registration/selection
and compatibility assessment APIs. Render safe logical dependency/environment views;
restrict endpoint and secret-reference details. Link blockers to promotion screens.
Reject arbitrary submitted endpoints outside trusted binding administration; evaluation
does not gain general URL-fetch capability.

Publish immutable resources and audit atomically. Lock environment selection against
competing changes with generation/version checks. Idempotency fingerprints include exact
digests. A policy assessment records the entire dependency context; approval rechecks it.
Expose incompatible-contract, changed-permission and expired-attestation metrics safely.

#### Acceptance and trade-offs
Demonstrate independently pinned Studio/runtime releases; same agent with different DEV/PROD
bindings; sandbox evidence cannot claim exact production side effects; shared read-only
retrieval uses explicit authorization; binding or platform drift invalidates a stale decision.
Versioned references avoid copying whole indexes. A universal production MCP credential
would erase environment isolation and is not an acceptable default.

#### Scale and Task 006 contract
Support resolver and attestation adapters for future DigitalOcean or AWS deployments.
Actual network/IAM provisioning, secret stores and production transport enforcement remain
deployment adapters. Task 006 consumes resolved authorized bindings and service identity;
it must not infer safety from a UI flag.

#### Interview takeaways
Explain application versus dependency environments, compatibility before rollout, and why
same agent digest plus different dependencies is a different certification context.

#### Post-implementation record

Implemented and locally verified on 2026-10-09. Actual results and guarantee limits follow.

##### Authority and immutable context

`binding_schema.BindingDocument` accepts logical numeric contract versions, non-secret
`ref:` identifiers and explicit operations. A read-only declaration cannot contain a
write; booking/payment operations require their matching side-effect class. Every write
requires a bounded `WritePolicy` with downstream idempotency required. Binding administration,
attestation, detailed reference reads, validation, context assertion and platform administration
have separate permissions in `authorization.py`. The existing agent boundary is the scope:
there is no tenant/project entity to invent. DATA tenant scope must equal that agent ID.
A future tenant model must migrate this boundary explicitly rather than treating a free-text
scope as authorization.

`binding_domain.publish_binding`, `publish_set`, `attest` and `publish_platform` publish
immutable rows and audit within the request transaction. APIs expose retirement/revocation
projections, with no edit endpoint for published content. Only trusted administrators can
register physical references. Public logical summaries omit endpoint, identity, secret and
attestation source references; privileged detail access is separate. HIDDEN audit details
contain no physical references or policy scores. Reference syntax prevents URLs/credential
literals; it does not authenticate a remote service.

`select_environment` appends an `EnvironmentSelectionRevision` and advances a current pointer
under the existing governance lock and an expected-generation compare-and-swap. Independent
Studio/runtime artifact digests, explicit manifest/contract ranges and enabled capabilities
replace tag ordering or automatic main-branch deployment. Selecting an incompatible release
is allowed as configuration; `resolve` reports blockers and denies evidence eligibility.
This preserves a visible failed rollout preparation without pretending a selection deploys it.

`resolve` matches the complete typed dependency graph, governed risk, scopes, capability and
contract support, retirement and current attestation authority. EQUIVALENT requires an
unexpired privileged EQUIVALENCE attestation; DATA requires DATA_AUTHORIZATION and an index/
pipeline observation within its freshness limit. Nonproduction writes cannot target PROD.
PROD writes require EXACT/EQUIVALENT assurance, a PROD dependency and PRODUCTION_TEST
attestation in addition to ENFORCEMENT and the bounded write policy. These are recorded
control-plane requirements, not live remote permission or payment enforcement.

##### Evaluation and certification flow

1. An administrator publishes bindings, attestations, a set and two platform releases,
   then selects an environment using the observed generation.
2. `binding_domain.validate` records PASS or safe blocker codes. `evaluation_domain.submit_run`
   accepts an explicit `context_revision_id` and freezes the safe resolved snapshot into the
   existing evaluation envelope. Workers never query a latest binding during execution.
3. `FakeAgentVersionInvoker` checks the pinned expiry, logical operations and write count.
   Trajectory entries explicitly say `simulated`; no new credentials, URL fetcher or network
   adapter is introduced. Existing deadlines/admission and service grants remain authoritative.
4. `issue_assertion` consumes a currently valid 005 certificate plus newly completed runs
   matching that certificate's exact dataset/suite/evaluator assets and the selected context.
   Historical runs with NULL context cannot issue a context assertion. The original certificate
   is preserved; `CertificationContextAssertion` is a separate immutable claim.
5. A BOUND_V1 STAGING/PRODUCTION policy requires a valid assertion for its exact revision.
   `authorize_approval` locks all candidate, baseline and original certificate runs in sorted
   order and rechecks evidence, context, current issuer authority/independence and expiry in
   the final transaction. A changed selection or revoked attestation makes approval stale.

Bound policy activation keys include agent ID; activation for another agent cannot replace
this selection. A revoked agent-specific activation does not silently fall back to the global
offline policy. OFFLINE_V1 remains a supported, explicitly limited legacy fixture context;
its prior fingerprint shape is unchanged. It neither proves remote context nor grants a release.
Task 005.2 must require context validity for release creation. Explicit old revisions may be
used for reproducible evaluation while attestations remain eligible, but current approval
requires the current selection. Even a new selection with identical components invalidates
reuse conservatively through its generation/digest.

Assertion expiry is bounded by certificate, evidence age, attestation and data freshness.
Revocation persists; computed INVALIDATED status is current validity, without an append-only
invalidation observation for context assertions. Therefore transient restored authority may
restore computed validity if the identical revision/evidence remains intact. Original 005
certificate invalidation history still applies. No context renewal or traffic revocation
controller is implemented.

##### Storage and recovery

Migration `0051_binding_context` adds eight tables, environment/generation checks and nullable
run context columns. SQLite uses additive inline REFERENCES rather than rebuilding the
populated parent evaluation table; PostgreSQL adds a named FK. Historical snapshots and
certificate fingerprints remain unchanged. Downgrade removes binding context and should be
used only after preserving those new records; the populated offline regression proves old
case/result evidence survives downgrade/upgrade.

All governance mutations serialize through `GovernanceLock` before version/run locks. This
provides a simple v1 linearization boundary shared with approvals and RBAC changes; it costs
cross-agent write throughput. A failed transaction rolls back the immutable row, pointer,
idempotency receipt and audit together. Retry immutable publication with the same
Idempotency-Key; retry a selection conflict only after reading the new generation. A worker
can finish its old pinned run after selection changes; its historical result cannot authorize
the new context. No distributed cache invalidation is needed.

##### Studio, scenarios and verification map

`BindingPanel` renders permitted logical bindings, independent selections, compatibility
blockers and assertion status; permissions gate publish/attest/select/assert controls.
`EvaluationPanel` submits the explicit selected revision. Promotion readiness already calls
the authoritative approval path, so stale context disables approval and the API rechecks it.
The checked `openapi-contract.json` covers these routes and required safe response fields.
`GET /agents/{id}/binding-metrics` reports scoped counts of incompatible, changed-context
and missing/expired-attestation observations within the last 1,000 validations. These are
recorded checks, not live dependency-health or enforcement measurements. No references,
fingerprints, run scores or hidden case counts appear in that summary.

Run `.venv/Scripts/python.exe -m services.studio_api.seed_bindings --admin-subject reviewer`
against an explicitly configured disposable local database after migrations and role seeding.
It is repeatable and never runs on startup. Five scenarios are sandbox ticket, authorized
shared retrieval, changed operation scope, expired equivalence and incompatible runtime.
The changed-scope original revision becomes stale; expired/incompatible examples remain
INCOMPLETE. Rerunning does not refresh expired assurance. Local ENFORCEMENT attestations are
fixture evidence and cannot substantiate actual remote enforcement.

Tests in `services/studio_api/tests/test_bindings.py`:

- `test_safe_views_immutability_idempotency_and_scope`, `test_reject_unsafe_registration`,
  `test_binding_openapi_contract_and_context_scope`: privilege, non-leakage and isolation.
- `test_context_blockers`, `test_read_only_production_sharing_requires_data_authorization`:
  expiry, compatibility, capabilities, production safety, issuer/risk and data authority.
- `test_evaluation_pins_context_and_fake_enforces_operations`: immutable snapshots and limits.
- `test_context_assertion_requires_new_evidence_and_rechecks_drift`,
  `test_bound_approval_rechecks_context_after_assessment`: exact evidence and final authority.
- `test_concurrent_environment_selection_has_one_winner`,
  `test_concurrent_context_change_blocks_waiting_approval`: PostgreSQL selection and
  approval-versus-selection/attestation races.
- `test_upgrade_preserves_populated_offline_evidence_and_certificate` plus
  `test_migration_round_trip_and_model_consistency`: populated recovery and model drift.
- `test_repeatable_binding_scenarios`: all five repeatable fixtures.

`apps/studio_web/src/test/bindings.test.tsx` tests safe views, absent-permission reads,
exact validation revision and expected generation with independently selected releases.

##### Alternatives, failure drill and deferred boundary

Hard-coded endpoints would simplify an initial prototype but make the same artifact carry
secrets/deployment identity. Mutable binding records would erase the tested permission scope.
Resolving latest at execution would make a queued run depend on a later administrator's edit.
We selected immutable indirection and explicit selection because all three alternatives lose
repeatability. Contract tags alone cannot determine compatibility; numeric supported ranges
are deliberate and nonnumeric legacy dependency versions remain unsupported by this resolver.

Failure drill: assess STAGING at generation 1, then publish a create+update binding and select
generation 2 before deciding. Expected: historical PASS is retained; readiness/final approval
returns ASSESSMENT_STALE and the version remains CERTIFIED. Reassessing with old runs is
INCOMPLETE. New context runs and an assertion are required. See the PostgreSQL race test above.
Exercise: revoke DATA_AUTHORIZATION on a shared read-only index. Expected: no document copy is
required, but the previous context cannot authorize reuse; the blocker is
REQUIRED_ATTESTATION_MISSING_OR_EXPIRED. Read-only operations alone do not prove access rights.

Measure governance-lock p95 wait and contention before sharding locks. When sustained lock
wait exceeds the application's decision-latency budget, introduce per-agent/environment
locking with a documented total order and repeat the same races. When a real remote adapter
is added, enforce identity/document/resource quotas and downstream idempotency at the service,
map remote failure categories into the existing envelope, and verify external enforcement
before recording real assurance. Secret resolution, IAM/network provisioning, remote MCP
transport, cloud deployments and runtime traffic control remain absent. 005.2 is next.

##### Final local validation

Current observed checks (2026-10-09):

- Full SQLite regression: 174 passed, 23 PostgreSQL-only skips. Subsequent populated-upgrade,
  production classification and observation-counter additions: 7 focused checks passed
  (including the five checks added after full-suite collection).
- Full PostgreSQL regression: 197 passed, no skips, including all three binding races.
  Final populated migration/drift, frontend contract, production assurance and observation-
  counter follow-up: 10 passed, including the five later-added checks.
- Studio: all 19 tests passed; TypeScript typecheck and Vite production build passed.
- Compose configuration and `git diff --check` passed.
- Task 005.1 is DONE for the documented control-plane scope. Task 005.2 is next.

Commands use `.venv/Scripts/python.exe -m pytest -q -x -p no:cacheprovider` with a fresh
GUID temporary `--basetemp`; PostgreSQL sets TEST_DATABASE_URL to the local Compose service.
Focused commands select `concurrent` and `migration or upgrade or production_write or
booking or metrics or contract_paths`. Frontend uses `npm test` and `npm run build`.
These are local observations, not claims about remote CI or external enforcement.



---

## Source 19

**docs/learning-documentation-contract.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/learning-documentation-contract.md)

### Learning Documentation Is Part of Task Completion

This is a project requirement, established in the September project discussions and
reaffirmed on 2026-09-27. Code generation must leave a design the owner can explain.

#### Required for every material design decision

Document, in plain language:
1. The concrete problem and constraints, using an example from this project.
2. The pattern/mechanism and the invariant it preserves.
3. How it works, with a small request/state flow where useful.
4. Why it was selected over at least one plausible alternative.
5. Its benefit, operating cost and failure boundary.
6. Where it appears: repository-relative source links, actual symbols and test names.
7. One failure dry run and an exercise with a short answer or expected observation.
8. When a different design would become preferable; name a measurable signal.
9. Implemented/proposed/deferred status and precise guarantee scope.
10. What changed after implementation compared with the proposal.

A named pattern is insufficient. Explain the reason. Avoid labeling ordinary domain
code a saga, event-sourced system or distributed cache without those mechanisms existing.
An append-only audit trail is not proof of event sourcing; a SQL read projection is
not automatically eventually consistent; a fencing token does not cancel a remote write.

#### Where each kind of explanation lives

- Architecture notes: current boundaries and target architecture clearly labeled.
- Task design: exact policy, state, data, security and concurrency decisions; implementation record.
- Learning chapters: transferable intuition, worked examples and code/test exercises.
- Architecture Decision Records (ADRs): durable choice, alternatives, consequences, status.
- Codex prompts: required implementation and verification; link the learning updates.
- Project context ledger: discussion constraints, unresolved/deferred matters and source status.

Extend existing chapters before duplicating an entire tutorial. Add a chapter for a new
concept that deserves its own walkthrough. Keep all entry indexes linked.

#### Implementation workflow

Before code: inspect the task design, affected learning chapter and relevant ADRs.
Identify which assumptions are already implemented and which this task changes.
After code: replace hypothetical symbol references with real paths and symbols,
add exact test names and recorded results, explain deviations and remaining limits.
Do not copy previous test counts as new validation. Do not mark a task DONE until this
learning update is complete alongside the required functional checks.

#### Review checklist

Can the owner explain one request, one crash and one rejected action without reading
the code aloud? Can they locate the transaction boundary and the test that races it?
Can they distinguish modeled cloud behavior from live enforcement? Can they explain
why a simpler alternative was insufficient, and when it would be sufficient?

#### Project continuity

Before new project work, consult relevant project conversations when accessible, this
ledger, the current task index and current code. Search results are partial retrieval,
not proof that every historical message was reviewed. Record conflicts and prefer current
code for implementation facts and explicit user decisions for intent. Never silently
promote an old assistant proposal into an approved requirement.



---

## Source 20

**docs/project-context.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/project-context.md)

### Project Discussion and Decision Ledger

Reviewed 2026-09-27 against `dd0a0da`, project conversation retrieval, existing architecture
and the 23 September Evaluation Flow and Stage 5 workbook. This is a synthesis, not a
verbatim archive. Conversation retrieval is incomplete; all-message coverage is not claimed.
No implementation status is inferred solely from a recalled assistant answer.

#### Chronology and consequences

| Discussion | Requirement/direction | Repository consequence |
|---|---|---|
| Sep 13–14: initial architecture and hosting | Studio, Super Agent and travel product have distinct responsibilities; start affordably | Architecture 00–03; learning 1 and 7; actual runtime/product remain future work |
| Sep 14: promotion and permissions | Freeze submitted versions; rejection belongs to promotion attempt; scoped ownership; independent production approval | Tasks 001–003 and learning 2–4 |
| Sep 15: readable system-design material | Short decision READMEs plus a continuous guide; explain reasons, benefits, trade-offs and interview lessons | Existing system-design-agent-mapping folder, now expanded |
| Sep 15–20: evaluation reviews | Durable evidence; logout independence; exact provenance; leases/fences, retries, credential rotation, fairness and repair | Tasks 004–004.3; learning 5, 6 and 8 |
| Sep 17–18: agentic design patterns | Explore routing/planning/tool use, specialist agents, bounded reflection and guardrails | Proposed runtime learning 12; not all patterns need implementation |
| Sep 18: 800+ questions and 60-minute token | Save outputs, reuse them for judges, respect separate provider quotas and authorized credential renewal | Evaluation explanation; external workload is not proof of a real repo provider adapter |
| Sep 20–23: enterprise promotion | Stable builder deployments, independently tagged Studio/runtime, environment-dependent MCP/data access, cross-account options | Task 005 designs and learning 9–11 |
| Sep 27: phase correction | Evaluation is already Task 004; Task 005 is promotion; review project context before work | Canonical task index and README corrected |
| Sep 27: Jev discussion | Possible evaluator/routing/cascade benchmark | Deferred experiment; no verified benefit or implemented integration claimed |
| Sep 27: learning requirement reaffirmed | Documentation must support understanding while Codex implements | Documentation contract and prompt completion gates |

#### Established foundations

Exact immutable targets and evidence, backend hidden-data shaping, independent approval,
auditable rejected attempts, logical dependencies, provider-neutral adapters, and incremental
implementation with deterministic tests. Evaluation never gains deployment authority.

#### Recommended defaults now encoded in the 005 prompts

Certification identifies version + policy + evidence + context + validity; approvals recheck
evidence; hidden launch attempts are controlled; release, certification and traffic are
separate concepts. Environment bindings permit authorized shared read-only retrieval as
well as snapshots/sandboxes. Same application environment need not mean same dependency
environment. Independently selected platform digests prevent main from automatically
changing the builder deployment.

These are development defaults, not claims of a production policy approved by an enterprise.
Demo thresholds and attempt budgets are configurable examples.

#### Open/deferred matters

| Topic | Current treatment |
|---|---|
| Actual cloud provider/account layout | Deferred; preserve low-cost and AWS-compatible boundaries |
| Signed cross-account release intent and production controller | Candidate deployment adapter; local reconciliation first |
| Runtime enforcement of traffic eligibility and revocation | Task 006 must consume the contract; local records cannot stop remote traffic alone |
| Shared quota coordination across worker processes | Not provided by current in-memory coordinator |
| Production thresholds, holdout rotation, retention | Must be calibrated/configured; examples are not universal defaults |
| Agentic memory, multi-agent fan-out, reflection loops | Proposed when task evidence warrants them; not blanket requirements |
| Jev and judge cascades | Benchmark against labeled cases; no imported cost/accuracy claims accepted as evidence |
| Online evaluation | Future observations distinguished from offline certification |

#### Keep context usable

Update this ledger after a material decision. Put detailed rationale in the linked task
design/ADR and actual behavior in its implementation record. Do not paste sensitive
credentials, proprietary workplace details or full chat transcripts into the repository.

#### Task 005 closure — 2026-10-08

Offline policy/certification is implemented and locally verified; next is 005.1.
The [implementation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md#post-implementation-record)
documents the exact boundary: pinned policies, transactional approval rechecks,
append-only observations, scoped exceptions, hidden limits, identity-isolated Studio
views, deterministic seeds and migration recovery. Global governance serialization
is an intentional v1 correctness trade-off; no distributed policy engine or runtime
traffic control is claimed. Certificate renewal and finer-grained lock sharding remain
future work. Current results: 169 PostgreSQL tests; 149 SQLite tests plus 20 skips;
15 frontend tests and build passed. These are local observations, not remote CI.


#### Task 005.1 closure - 2026-10-09

Environment binding/set versions, privileged assurance, explicit generation-checked selections
of independent Studio/runtime digests, compatibility resolution, pinned evaluation context
and separate certification context assertions are implemented. BOUND_V1 policy activation is
agent-scoped; final approvals recheck current context and exact evidence under governance and
sorted run locks. Existing OFFLINE_V1 fingerprints and NULL-context history are preserved.
Existing agent scope substitutes for unavailable tenant/project entities; it is not a newly
implemented multi-tenant model. Local fake operation limits and recorded attestations do not
prove remote identity/document enforcement. Computed context invalidation has no permanent
observation record; revocation persists. Secret resolution, network/IAM, real MCP adapters,
cloud deployment and runtime traffic control remain deferred.

Observed checks: full PostgreSQL 197 passed; final additions 10 focused checks passed;
full SQLite 174 passed / 23 skipped; final additions 7 focused checks passed; 19 frontend
checks and typecheck/build passed. Migration drift, round-trip and populated legacy evidence/
certificate preservation, all three binding races, Compose and diff checks passed.
See the [implementation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record),
[chapter 10](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/10-environment-bindings-compatibility/README.md) and
[ADR 005](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/adrs/005-immutable-environment-context.md) for rationale and failure exercises.
Task 005.2 is next; no 005.2 or 006 implementation is claimed.



---

## Source 21

**docs/system-design-agent-mapping/01-control-plane-runtime-plane/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/01-control-plane-runtime-plane/README.md)

### Decision 1 — Separate the Control Plane from the Runtime Plane

#### The intuition

The system used to configure a product usually has a different job from the system
serving live traffic. Configuration favors correctness, review and auditability.
Serving favors low latency, availability and bounded dependencies.

Our **Studio** is the control plane. It owns authoring, versions, permissions,
evaluations and promotions. The **Super Agent** is the runtime plane. It interprets a
request, discovers approved capabilities, plans and executes.

```mermaid
flowchart LR
    B["Builders"] --> S["Studio control plane"]
    S --> R["Published registry"]
    U["Users"] --> A["Super Agent runtime"]
    R --> A
```

#### The invariant

Runtime may consume published, environment-scoped capability contracts. It must not
read mutable drafts or depend on the Studio user interface being available.

#### Failure avoided

If every user request queried authoring tables, a Studio outage could stop runtime
traffic. A half-edited draft could also change production behavior without review.
Publishing creates a deliberate boundary between configuration and serving.

#### Trade-off

The registry adds a publication/read-model boundary. Its current SQL implementation
updates transactionally; eventual consistency becomes relevant if we later replicate or
cache it for serving. Publication and retirement must be idempotent and observable.
Logical separation alone does not give independent failure domains.

#### Where this pattern appears elsewhere

- Kubernetes control plane versus worker/data plane
- feature-flag administration versus local flag evaluation
- continuous-delivery configuration versus deployed workloads
- model registry versus inference serving

#### Interview framing

State the different availability and latency goals first. Then explain why runtime
has a small, stable dependency surface and how configuration reaches it safely.

#### Current code and learning drill

**Status:** Implemented Studio and registry foundations; runtime separation is a target contract until Task 006.

Read [registry.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/registry.py), especially publish and SqlCapabilitySearch.search.
Inspect the relevant scenarios in [verification source](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_manifest_registry.py).

**Exercise:** Trace a publication transaction and then a registry query. Which fields come from immutable manifest data? Which authoring changes can reach an ACTIVE entry?

**Expected reasoning:** The current registry is a SQL projection in the same database and publication is transactional. Runtime replication/caching could introduce eventual consistency later. Splitting logical planes alone does not remove the database as a shared failure domain.

**Alternative and evolution:** A single application is simpler for a prototype. Separate serving deployment/caches when measured authoring outages or query contention threaten serving objectives.

After changing this component, record the exact new test names and the observed result here.

Existing test to inspect: `test_supersession_preserves_history_and_one_active_entry`. This documentation update did not rerun it.



---

## Source 22

**docs/system-design-agent-mapping/02-immutable-artifacts-lifecycle/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/02-immutable-artifacts-lifecycle/README.md)

### Decision 2 — Promote Immutable Artifacts

#### The intuition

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

#### The invariant

Evidence always identifies the exact target version, dataset version, suite version,
evaluator versions and execution configuration.

Promotion changes eligibility or an environment binding; it does not rewrite the
artifact that was reviewed.

#### Failure avoided

Without immutable versions, Agent v7 could pass certification on Monday and be
silently edited on Tuesday while retaining Monday's approval. The audit trail would
look valid while referring to different behavior.

#### Trade-off

Immutable records increase version count and require cleanup/retention policy. That
storage cost is usually much smaller than the operational cost of evidence that
cannot be reproduced.

#### General pattern

This is the same principle used by container image digests, release artifacts,
schema migrations, signed packages and model registries.

#### Interview framing

Do not say only that immutability is safer. Explain the chain of evidence and why a
stable identity is required for rollback, audit, comparison and incident analysis.

#### Current code and learning drill

**Status:** Implemented freeze-on-submission and exact evaluation snapshots; environment release pointers are planned.

Read [domain.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/domain.py), especially request_promotion and edit_version.
Inspect the relevant scenarios in [verification source](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_domain.py).

**Exercise:** Submit a version, reject its promotion, then attempt an edit. Predict the result before reading the test.

**Expected reasoning:** Rejection preserves a frozen version; a behavior change requires a new version. Immutable inputs improve reproducibility but cannot guarantee identical outputs from stochastic or changed external providers.

**Alternative and evolution:** A mutable record plus an audit log is cheaper to build but requires reconstructing the exact tested contents. Freeze when behavior becomes evidence-bearing; draft editing remains mutable.

After changing this component, record the exact new test names and the observed result here.

Existing tests to inspect: `test_rules_without_http_and_atomic_rollback` and `test_frozen_manifest_cannot_mutate_through_either_endpoint` in [manifest tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_manifest_registry.py). This documentation update did not rerun it.



---

## Source 23

**docs/system-design-agent-mapping/03-authorization-and-promotion/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/03-authorization-and-promotion/README.md)

### Decision 3 — Separate Identity, Authority and Approval Workflow

#### The intuition

Authentication answers **who are you?** Authorization answers **what may you do to
this resource?** Promotion workflow answers **has the required independent review
happened?** Combining them creates hidden privilege.

Our tokens resolve an identity. Persisted, resource-scoped Role-Based Access Control
(RBAC) assignments provide authority. Promotion requests and reviews record workflow
state separately from the AgentVersion lifecycle.

#### The invariant

- A token does not carry permanent platform authority.
- Agent ownership does not imply global administration.
- A passing evaluation does not grant permission to promote.
- Rejection changes the request, not the immutable version.
- Sensitive mutation and its audit record commit atomically.

#### Failure avoided

If the version state itself were changed to `REJECTED`, one failed request could
corrupt the resource lifecycle and make a later corrected request ambiguous. If the
creator could certify and publish alone, the platform would have no separation of
duties.

#### Best-practice mapping

| Platform mechanism | General pattern |
|---|---|
| platform and agent scopes | least privilege and resource-scoped authorization |
| independent production approval | separation of duties |
| append-only audit | forensic accountability |
| request state separate from resource state | workflow/resource separation |
| backend-filtered hidden evidence | authorization at the data boundary |

#### Interview framing

Walk through one forbidden action. Identify the principal, resource, scope,
permission, policy decision and audit event. Security becomes concrete when every
decision has a resource boundary.

#### Current code and learning drill

**Status:** Implemented scoped roles and independently approved offline certification.
Certification is issued atomically with final approval, never automatically by workers.

Read [authorization.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/authorization.py), especially assignment_permissions and require_independent_approver.
Inspect the relevant scenarios in [verification source](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_rbac.py).

**Exercise:** Give an identity a platform AGENT_OWNER role. Does it own every agent? Then remove a grant between page load and approval.

**Expected reasoning:** Platform owner permits creating agents, not global ownership. Each mutation must check current authority. Backend enforcement is essential because a hidden button is not authorization.

**Alternative and evolution:** Role claims in long-lived tokens simplify checks but delay revocation and resource-scope changes. Persisted checks add database dependency; cache only with explicit invalidation bounds.

After changing this component, record the exact new test names and the observed result here.

Tests to inspect: `test_same_identity_different_scopes_and_revocation` and
`test_production_exception_requires_two_independent_current_authorities` in
[promotion closure tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_promotion_closure.py).
The Task 005 full run passed 169 PostgreSQL tests and 149 SQLite tests (20 skipped),
including current-role rechecks and owner/requester separation. See
[chapter 9](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md) for the exception exercise,
exact transaction boundary and the cost of serialized governance.



---

## Source 24

**docs/system-design-agent-mapping/04-capability-registry-routing/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/04-capability-registry-routing/README.md)

### Decision 4 — Discover Capabilities Before Asking a Model to Route

#### The intuition

Putting every agent description into every prompt works for ten agents and collapses
at hundreds or thousands. Prompt cost and latency grow with catalog size, irrelevant
capabilities distract the model, and environment safety becomes difficult to prove.

The Capability Registry stores published logical contracts. Search retrieves a
small candidate set before policy, quality, health and model reasoning choose the
execution path.

```mermaid
flowchart LR
    Q["Request"] --> S["Capability search"]
    S --> K["Top-k candidates"]
    K --> F["Policy and health filters"]
    F --> R["Planner / router"]
```

#### The invariant

Discovery returns only capabilities published for the requested environment. A
logical capability remains separate from its physical endpoint, secret and runtime
retry policy.

#### Failure avoided

Hard-coded endpoints couple the orchestrator to every provider deployment. Sending
the entire registry to a model makes routing cost linear in catalog size and can
expose non-production capabilities.

#### Evolution path

Start with PostgreSQL lexical retrieval because it is understandable and measurable.
Add embeddings, hybrid search or reranking only when routing-quality measurements
show that lexical retrieval is the bottleneck.

#### Interview framing

Describe retrieval as candidate generation, not final authority. The model may rank
or plan within an already authorized and environment-safe candidate set.

#### Current code and learning drill

**Status:** Structured SQL capability retrieval implemented; semantic ranking and the runtime planner remain proposed.

Read [registry.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/registry.py), especially SqlCapabilitySearch.search and publish.
Inspect the relevant scenarios in [verification source](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_manifest_registry.py).

**Exercise:** Inspect whether unauthorized environments/providers are excluded before a bounded candidate list is selected. Explain what happens if the correct agent is never retrieved.

**Expected reasoning:** Candidate retrieval bounds prompt size but cannot guarantee routing recall. Current search is structured/lexical baseline behavior, not a vector database or approximate-nearest-neighbor index.

**Alternative and evolution:** A full catalog prompt is simple for a tiny catalog. Measure candidate recall and end-to-end routing quality before introducing embeddings, hybrid search or a reranker.

After changing this component, record the exact new test names and the observed result here.

Existing test to inspect: `test_registry_search_is_typed_structured_and_environment_scoped`. This documentation update did not rerun it.



---

## Source 25

**docs/system-design-agent-mapping/05-evaluation-as-evidence/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/05-evaluation-as-evidence/README.md)

### Decision 5 — Evaluation Produces Evidence, Not Releases

#### The intuition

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

#### The invariant

Evaluation may append provenance-bearing evidence. It cannot certify, promote,
publish, deploy or mutate the AgentVersion lifecycle.

#### Why quality is multidimensional

A single `quality_score` hides trade-offs. The platform retains task success, safety,
routing accuracy, latency, token usage and cost independently. A promotion policy may
combine them differently for a travel-planning agent and a high-risk transaction
agent.

#### Hidden evaluation boundary

Certification cases are protected by backend authorization. Unauthorized clients
receive a restricted result shape; secret prompts and references are never sent and
then merely hidden in the frontend.

#### Failure avoided

An unavailable judge is an evaluator failure, not proof of poor target quality. A
target timeout is not equivalent to an incorrect answer. Structured failure
categories stop infrastructure incidents from corrupting quality evidence.

#### Interview framing

Explain the complete provenance tuple and how policy treats missing or partial
evidence. Reproducibility and failure semantics matter more than the name of the
evaluation vendor.

#### Current code and learning drill

**Status:** Implemented evaluation resources and QualityObservations; Task 005 now
consumes their authoritative metrics through versioned deterministic policy decisions.

Read [evaluation_worker.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/evaluation_worker.py), especially _aggregate and _finish_if_ready.
Inspect the relevant scenarios in [verification source](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_evaluation.py).

**Exercise:** Compare 95 correct plus five wrong answers with 95 correct plus five judge failures. Locate the stored sample counts and error categories.

**Expected reasoning:** Wrong answers can be valid measured failures; missing judge results are incomplete evidence. QualityObservations are controlled projections and may be withdrawn/rebuilt by repair; provenance identity alone is insufficient for stale approval detection.

**Alternative and evolution:** A single scalar is easy to display but conceals missingness and risk. Keep dimensions separate and derive aggregate policy decisions under a versioned rule.

After changing this component, record the exact new test names and the observed result here.

Tests to inspect: `test_target_failure_retries_are_bounded_and_partial_denominator_is_explicit`,
`test_pure_policy_boundaries` and `test_noncompleted_authoritative_runs_cannot_pass`.
The latter lives in [promotion closure tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_promotion_closure.py).
Task 005's full run passed 169 PostgreSQL tests and 149 SQLite tests (20 skipped).
Repair increments `EvaluationRun.evidence_revision`; approval also fingerprints the
metric content/provenance so a stable run ID cannot hide replacement. The reason,
lock cost, alternative and repair dry run are in [chapter 9](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md).



---

## Source 26

**docs/system-design-agent-mapping/06-durable-async-execution/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/06-durable-async-execution/README.md)

### Decision 6 — Treat Long Evaluations as Durable Workflows

#### The intuition

An evaluation can outlive an HTTP request, browser session, access token or provider
credential. Accepted work therefore lives in persisted job state, not in the
submitter's process.

#### The execution model

1. The API validates and persists an EvaluationRun.
2. Dataset cases are materialized in bounded, resumable pages.
3. Workers claim cases using leases and fencing tokens.
4. External calls happen outside database transactions.
5. Results commit only while ownership and fence still match.
6. Reconciliation repairs expired or inconsistent state.

#### The invariant

At-least-once attempts must produce at-most-one logical result. A stale worker may
finish physical work, but it cannot commit after its lease/fence is invalid.

#### Important distinctions

| Mechanism | What it actually guarantees |
|---|---|
| idempotency key | duplicate logical submission is recognized |
| lease | ownership expires after silence |
| heartbeat | a healthy owner extends its lease |
| fencing token | a stale owner cannot write |
| transport deadline | bounds a cooperative transport; an ignoring adapter may continue |
| reconciliation | repairs recoverable state while scheduling, storage and repair logic remain available |

A fence does not physically cancel a model call. A Python future cancellation does
not necessarily stop a running thread. The transport adapter needs a real deadline,
and side-effecting invocations need stable idempotency identities.

#### Scale lesson

Batching ingestion is insufficient if every case completion rescans the entire run.
Counters and aggregates must be incremental, database-aggregated or streamed with
bounded memory.

#### Interview framing

Trace one worker crash from claim through lease expiry, reclaim and rejection of the
late write. Then state the delivery guarantee precisely instead of claiming
"exactly once."


#### Current implementation checkpoint

Task 004.2 now implements durable run state, materializer leases/fences, case leases,
incremental counters, persisted dispatch ordering, due reconciliation and bounded call
pools. Independent review also produced a useful system-design lesson: adding the
right mechanism is not enough if one retry, evaluator or repair path bypasses it.

Task 004.3 closed and recorded local verification of these end-to-end properties:

- every physical provider request receives admission;
- every external-I/O adapter receives deadline and cancellation context;
- fairness excludes work that cannot run now;
- normal completion does not rescan the run after every case;
- bounded repair pages cannot permanently hide later anomalies or publish stale
  aggregates.

This is the distinction an architecture review should make between a locally plausible
component and a system-wide invariant.

#### Current code and learning drill

**Status:** Task 004.3 implemented and locally verified; distributed provider coordination remains deferred.

Read [evaluation_worker.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/evaluation_worker.py), especially _owned, heartbeat, _checkpoint_execution and EvaluationReconciler.reconcile_one.
Inspect the relevant scenarios in [verification source](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_evaluation_closure.py).

**Exercise:** Worker A checkpoints a target result, then loses its lease during a judge call. Worker B takes over. Which step can be reused, and what blocks A's late write?

**Expected reasoning:** The saved target response can be reused for missing judges; a fence protects accepted evidence. A stable invocation ID prevents duplicate real side effects only if the downstream service enforces it.

**Alternative and evolution:** An in-memory background task suffices for disposable work. Durable jobs are justified when accepted work must survive process/session failure. A dedicated broker is a future choice based on queue pressure and operational requirements.

After changing this component, record the exact new test names and the observed result here.

Existing test to inspect: `test_postgres_materializer_lease_takeover_fences_stale_owner`. This documentation update did not rerun it.



---

## Source 27

**docs/system-design-agent-mapping/07-deployment-and-scale-evolution/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/07-deployment-and-scale-evolution/README.md)

### Decision 7 — Keep Logical Boundaries While Starting Small

#### The intuition

Architecture and deployment topology are related but not identical. Studio, Super
Agent, workers and PostgreSQL can have clear ownership boundaries while initially
sharing one machine.

```mermaid
flowchart TB
    L["Lightsail + Docker Compose"] --> M["Separate managed database"]
    M --> C["Independent container services"]
    C --> K["Kubernetes when justified"]
```

#### Current deployment principle

Package services independently, keep configuration external, use stable interfaces
and avoid provider product names in domain models. A low-cost Lightsail or
DigitalOcean deployment can then host the portfolio without changing evidence,
authorization or lifecycle semantics.

#### Evolution triggers

| Signal | Likely next move |
|---|---|
| database competes with workers | move PostgreSQL to a managed service |
| evaluation queue delays user traffic | scale workers independently |
| deployments require zero downtime | add replicas and a load balancer |
| one-host failure is unacceptable | distribute across failure domains |
| team/service count creates orchestration pain | consider Kubernetes |
| process-local coordination is insufficient | introduce a shared coordination adapter |

#### Failure avoided

Starting directly with Kubernetes can spend money and attention without proving a
need. Starting with one unstructured application creates the opposite problem: no
component can later move independently. The middle path is a modular monolith or
co-located services with explicit boundaries.

#### Cloud mapping

| Need | Low-cost start | DigitalOcean | AWS |
|---|---|---|---|
| compute | Docker Compose | Droplet / App Platform | Lightsail / ECS |
| relational state | local PostgreSQL | Managed PostgreSQL | Lightsail DB / RDS |
| artifacts | local adapter | Spaces | Lightsail object storage / S3 |
| orchestration later | Compose | DOKS | EKS |

#### Interview framing

Present the initial design, the measured trigger and the next design. Interviewers
care more about a credible evolution path than an architecture containing every
distributed-systems component on day one.

#### Current code and learning drill

**Status:** Local Compose deployment exists; cloud hosting paths are proposals.

Read [compose.yaml](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/compose.yaml), especially studio_api, PostgreSQL and evaluation worker service definitions.
Inspect the relevant scenarios in [verification source](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/.github/workflows/ci.yml).

**Exercise:** Map public ingress, private container ports and shared host resources. Explain whether different ports isolate CPU, memory or credentials.

**Expected reasoning:** Ports distinguish listeners; they do not create security or resource isolation. A reverse proxy can route domains/paths while internal ports remain private. One host remains one failure domain.

**Alternative and evolution:** Dedicated hosts or managed services improve isolation but add cost and operations. Evolve based on database contention, queue delay, availability objectives and independently scaled workload demand; old chat price estimates are not current quotes.

After changing this component, record the exact new test names and the observed result here.



---

## Source 28

**docs/system-design-agent-mapping/08-backpressure-fairness-reconciliation/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/08-backpressure-fairness-reconciliation/README.md)

### Decision 8 — Bound Work, Share Capacity and Repair State

**Status:** implemented evaluation mechanisms through Task 004.3; quota coordination
is instance/process-local, not cluster-wide. See the [validation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/004.3-evaluation-closure-verification.md).

#### Start with the workload

800 questions and four judges can mean 800 target calls plus 3,200 judge calls, before
retries. Batch size 10 describes grouping; it does not specify total concurrent calls
or total tokens. A hundred workers can overwhelm the same provider even if each worker
looks conservative.

The pattern is **admission control plus backpressure**: reserve capacity before a physical
call. If unavailable, persist when to try again and free worker capacity. Requests Per
Minute (RPM), Tokens Per Minute (TPM) and simultaneous calls constrain different resources.

#### Walk through one call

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

#### Fairness must consider runnable work

Suppose run A is oldest but already uses its concurrency allowance. Run B has capacity.
Ordering all runs by age and repeatedly choosing A starves B. First filter for runnable
runs, then order by persisted least-recently-served state. A fixed first-100 candidate
window can reproduce starvation when those 100 are all blocked.

This is **fair scheduling**, not merely round-robin iteration over an in-memory list.
Persisting last dispatch state lets fairness survive worker restarts.
Measure queue age by run/tenant and provider acceptance rates, not throughput alone.

#### Why reconciliation exists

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

#### Scale calculation

If each of N completions scans N cases, total inspected work is proportional to N².
N=800 can imply roughly 640,000 inspected rows just for readiness checks. Transactional
counters make normal completion constant-sized, with a final verification/aggregation
pass. Counting SQL statements alone will miss a single expensive statement repeated N times.

#### Read the code

- [evaluation_runtime.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/evaluation_runtime.py):
  InMemoryRateLimitCoordinator.reserve, release, throttle; RunMaterializer.materialize_one.
- [evaluation_worker.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/evaluation_worker.py):
  _provider_call, DatabaseJobDispatcher._runnable_run_query, _finish_if_ready,
  EvaluationReconciler.reconcile_one.
- [closure tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_evaluation_closure.py) and
  [distributed tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_evaluation_distributed.py):
  inspect physical-call admission, saturated-run, repair batching and scale scenarios.

#### Exercise with expected result

A target receives an authentication failure, refreshes, then succeeds. Its judge also
calls a provider. How many admissions? **Three physical-call admissions**, regardless
of the stable target logical identity. If the credential exchange itself uses a separately
metered endpoint, model its quota separately rather than assuming the target admission covers it.

Place an expired lease beyond 200 healthy pending cases. Predict whether the reconciler
finds it; then locate the category-specific query. Finally start two independent quota
coordinator instances: explain why they can each grant the same apparent provider capacity.

#### Alternatives and evolution trigger

A semaphore is sufficient for simple local concurrency; it does not enforce TPM, fairness
or shared account quotas. Provider retries alone react after overload. Add a shared quota
adapter when independent processes must honor one capacity budget. Do not add a broker
solely because the workload is asynchronous; measure claim contention and repair delay.

Existing tests to locate: `test_authentication_refresh_has_distinct_physical_admissions`, `test_scheduler_skips_saturated_and_revoked_older_runs`, `test_reconciliation_finds_expired_lease_beyond_healthy_front_page`, and `test_substantial_run_completion_has_bounded_statement_count`. Inspect assertions, not just names; no new test execution is claimed by this documentation change.

Task 005 closure reran these in the full 169-test PostgreSQL suite. Repair now
increments evidence generation on replacement/withdrawal; it still owns no promotion
authority. Approval locks the same run and rechecks content fingerprints before
mutation. `test_postgres_repair_is_locked_against_final_approval` demonstrates the
boundary. See [chapter 9](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md) for the
ordered-lock failure drill and why calling governance from a worker would risk a cycle.



---

## Source 29

**docs/system-design-agent-mapping/09-policy-certification-decisions/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/09-policy-certification-decisions/README.md)

### Decision 9 — Preserve Evidence, Version the Decision

**Status:** implemented Task 005 offline scope; bindings, releases and runtime remain future work.
Read [design 005](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md).

#### The concrete problem

TripPlanner v17 passes 95 of 100 scored cases. Is it eligible? That depends on which
cases, which evaluator, the five failures' severity, age of the run and the target environment.
A saved "95%" cannot answer those questions.

Use a **deterministic policy interpreter** over immutable evidence identities. Policy
versions specify named gates, minimum coverage, units, age and required review. The
benefit is reproducible decisions; the cost is version management and policy complexity.
A few scattered if statements are initially cheap but difficult to audit consistently
across approve, publish and rollback endpoints.

#### Three different questions

| Record | Question |
|---|---|
| Evaluation evidence | What happened under these frozen inputs? |
| Policy assessment | Do those observations meet this exact rule set? |
| Approval/certification | Who authorized the transition and under which valid assumptions? |

No language model is needed to compare a stored metric with a threshold. A judge may
produce evidence upstream; it does not decide its own permission to deploy.

#### Worked decision

Assume a demo policy requires 100 scored cases, correctness >= 0.95 and zero severe
safety violations. With 95 correct and five incorrect, quality can pass. With 95 correct
and five missing judge results, evidence is INCOMPLETE. With one severe safety violation,
the decision fails even if correctness is 0.99. Denominators and missingness matter.

The implementation default gives FAIL precedence if a known gate fails and separately
records missing gates. Otherwise missing evidence yields INCOMPLETE; all gates passing
yields PASS. A policy exception authorizes a scoped deviation; it does not rewrite the
failed observation or waive identity/authorization/completeness gates.

#### The stale-decision race

1. Policy assessment reads run R and records fingerprint F.
2. Reconciliation corrects R's aggregates.
3. An approver clicks approve using the old assessment.

Checking only run ID R allows stale evidence through. Recheck the fingerprint/revision,
policy validity, clock and permissions at final mutation under a coordinated transaction.
This is the **time-of-check/time-of-use** problem. A UI refresh is insufficient because
another write can happen after the refresh.

#### Certification snapshot and current validity

Issue an immutable assertion over exact version, policy, evidence and context; append
revocation/invalidation history later. This combines stable historical explanation with
current validity checks. Recomputing history under today's policy would change the
meaning of yesterday's decision. A permanent boolean would ignore expiry and new risks.

An audit trail is not event sourcing unless it can authoritatively rebuild the domain
state and the system uses that model. We use explicit records and audit history.

#### Learning exercise

Draw the database boundary for assessment, approval and evidence repair. Which objects
must agree at approval? **Version, request state, policy activation, evidence fingerprint,
time validity, reviewer authority and exception scope.** Test a concurrent repair and
approval using controlled PostgreSQL synchronization.

Current authority: [domain.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/domain.py) `decide`
calls [promotion_domain.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/promotion_domain.py)
`authorize_approval`. `assess` snapshots authoritative evidence; `_fresh_assessment`
recomputes the fingerprint and rules after acquiring run locks. `evaluate` in
[promotion_policy.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/promotion_policy.py) is pure and
executes only typed threshold rules. Owners cannot supply a score or risk downgrade
through the promotion request body.

#### The implemented lock protocol and its cost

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

#### History that does not rewrite yesterday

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

#### Exception and hidden-data failure drills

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

#### Exact exercises and observed tests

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

Find the first/concurrency tests in [policy tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_promotion_policy.py)
and the remainder in [closure tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_promotion_closure.py).
Frontend [promotion tests](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/apps/studio_web/src/test/promotion.test.tsx)
include “discards privileged cache and local detail state across identity switches”
and “blocks approval using authoritative readiness while retaining rejection.”

Dry run: load readiness PASS, revoke its execution grant, then click Approve.
Predict success before running it. **Expected answer:** rejection, because readiness
does not reserve permission and final approval resnapshots grant/evidence state.
Next inspect the original assessment: its historical PASS still exists.

Closure results inspected 2026-10-08: **169 PostgreSQL tests passed**, **149 SQLite
passed / 20 PostgreSQL-only skipped**, **15 frontend passed**; migrations/drift,
typecheck/build and Compose validation passed. Full commands and recovery are in
the [implementation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005-promotion-policy-hidden-certification.md#post-implementation-record).

#### Deviations and guarantee scope

The v1 schema deliberately requires full coverage and exact selectors, supports USD
cost gates only, and uses the existing legacy JSON bootstrap format alongside typed
manifests. Invalidation is observed lazily, with synchronous validity checks at
every approval; no periodic job is required to reject expired evidence. This records
history but cannot stop already-serving remote traffic. Registry publication remains
the existing lifecycle behavior until 005.2. Binding context is explicitly absent
from OFFLINE_V1 certificates; 005.1 must add it rather than assuming it was tested.

#### When to evolve

Consider an external policy engine when independently administered policy domains,
distribution or rule volume justify it. Start with a typed, restricted interpreter;
arbitrary uploaded Python expressions would introduce execution authority and make
policy verification substantially harder.



---

## Source 30

**docs/system-design-agent-mapping/10-environment-bindings-compatibility/README.md** · [Original at checkpoint](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/system-design-agent-mapping/10-environment-bindings-compatibility/README.md)

### Decision 10 — Keep Logical Contracts Stable, Bind Them Per Environment

**Status:** environment binding and platform compatibility control-plane implemented in [005.1](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md).

#### Why the same agent can behave differently

A manifest calls ticket.create:v2. In development it creates a sandbox ticket; in production
it creates a real ticket. Replacing the endpoint changes behavior even when the prompt
and source code are identical. Certification must explain what dependency graph was tested.

Use **indirection through versioned bindings**. A logical dependency describes the contract;
an environment binding supplies endpoint reference, identity, allowed operations and data
scope. This is a form of dependency injection at deployment time, with explicit governance.

**Benefits:** portable artifacts, isolated credentials, and auditable environment differences.
**Costs:** another versioned configuration layer, resolution failures and potential drift.
Hard-coded URLs are simpler for a disposable prototype but couple behavior and deployments.

#### The retrieval team's concern

A separate application environment does not automatically require a full new search index.

| Choice | Useful when | What must be proved |
|---|---|---|
| Shared production read-only access | Data owner permits the exact identity and scope | Document/tenant authorization, quotas and no mutation authority |
| Sanitized snapshot | Production data cannot be exposed | Sanitization, pipeline/version parity and freshness differences |
| Certification index | Stable repeatable test corpus is needed | Representative coverage and maintained ingestion pipeline |
| Separate backend | Writes or strict isolation require it | Contract parity and side-effect containment |

Record EXACT, EQUIVALENT, SANDBOX or CONTRACT_ONLY assurance. Sandbox ticket tests cannot
prove unrestricted production write safety. Read-only does not mean non-sensitive.

Cross-account network reachability and authorization are separate requirements. A reachable
server may deny the identity; valid credentials may still have no route. Task 005.1 records
the context and attestation; a local record cannot enforce a remote service's permissions.

#### Main, tags and the builder deployment

Suppose main contains Studio schema v2 authoring, but builders run Studio release S1 and
runtime R1, which supports only v1. Main's new code need not reach them. Explicitly pin
independent image digests and enabled capabilities per environment.

Use **expand–migrate–contract** for compatibility: deploy a reader that supports v1 and v2,
then enable the producer of v2, and retire v1 only after consumers/data migrate.
Tags provide names; digests identify bytes. A feature flag controls availability but does
not fix an incompatible database migration or grant isolation to a production credential.

#### Dry run and code exercise

Change a binding's allowed operations from search to search+delete. What remains reusable?
The immutable agent remains identical; the previous permission-context assertion is stale.
New review/certification context is needed under the configured rule.

Read [manifest.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/manifest.py) and
[registry.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/registry.py). Locate logical dependency handling
and the current environment filter. Do not assume these already resolve physical bindings.
The implemented resolver is `binding_domain.resolve`; `select_environment` appends a revision
and checks the expected generation. `evaluation_domain.submit_run` freezes that revision into
the existing worker envelope; `FakeAgentVersionInvoker` simulates only permitted operations.
`issue_assertion` requires new context runs and a currently valid 005 certificate.
`promotion_domain.authorize_approval` rechecks both claims under governance and sorted run locks.

The mutable current pointer and immutable revisions serve different purposes: the pointer
answers which context is intended now; a revision explains what an older run tested.
A cache of latest bindings cannot substitute for either. Published content has no update API;
retirement/revocation preserves the historical document. The existing agent is the isolation
boundary because the repository does not yet model tenants/projects.

The selected pattern is immutable dependency injection plus optimistic concurrency at the
selection boundary. The global governance lock serializes the check and commit with approvals.
It is intentionally simpler than distributed invalidation, but adds contention across agents.
Sharding becomes appropriate when measured lock waits exceed decision-latency budgets; it
requires a total lock order and the same adversarial tests. Supported schema/contract ranges
are checked for both independently selected platform digests. Feature enablement must be
supported by both consumers.

Worked failure: a reviewer assesses STAGING using generation 1. An administrator changes
create to create+update and commits generation 2. A waiting approval acquires governance next,
recomputes the fingerprint and rejects ASSESSMENT_STALE. The original PASS remains an account
of generation 1. The old run may finish against its pinned simulated operations; it cannot
be promoted as evidence for generation 2.

Exercise: remove DATA_AUTHORIZATION from an EXACT production read-only retrieval binding.
**Expected:** REQUIRED_ATTESTATION_MISSING_OR_EXPIRED, even though the dependency is reachable
and only search is allowed. Restoring access is an administrative assurance decision, not an
index-copy requirement. DATA records include index/pipeline versions and freshness; those
fields affect the digest and assertion expiry.

Locate `test_evaluation_pins_context_and_fake_enforces_operations`,
`test_concurrent_environment_selection_has_one_winner`,
`test_concurrent_context_change_blocks_waiting_approval`,
`test_read_only_production_sharing_requires_data_authorization` and
`test_upgrade_preserves_populated_offline_evidence_and_certificate` in
[test_bindings.py](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/services/studio_api/tests/test_bindings.py).
The first two PostgreSQL approval race variants force a selection or attestation revocation
before a waiting decision can commit. The migration regression retains prior run and
certificate fingerprints, including NULL context.

OFFLINE_V1 fixtures remain usable without fabricating historical binding evidence. BOUND_V1
policies identify an exact revision, and agent-specific activation prevents another agent
from replacing it. A separate `CertificationContextAssertion` consumes the original claim
rather than rewriting it. Current assertion status is recomputed; revocation persists, while
computed invalidation has no separate permanent observation. Local records and fake adapters
prove these control-plane invariants only. They do not provision a service identity, retrieve
credentials, enforce remote document permissions, deploy code or stop traffic.

See the [implementation and validation record](https://github.com/rishi9504/agentic-travel-platform/blob/9ed93b0d75166cfb0905f6b849afc2df6a217344/docs/design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record)
for results, API/Studio flows, migration recovery and explicitly deferred adapters.

#### Evolution and interview question

Use an external configuration or secret system when operations need it, retaining immutable
reference identities. Ask: "Which component chooses the endpoint, which authorizes the
operation, and which stores the secret?" Three separate answers make the boundary clear.


#### Observed local closure - 2026-10-09

Full PostgreSQL regression: 197 passed without skips; final populated migration, contract,
production assurance and metric additions passed 10 focused checks. Full SQLite regression:
174 passed with 23 PostgreSQL-only skips; final additions passed 7 focused checks. All 19
frontend tests, typecheck/build, migration drift/round-trip/populated recovery, Compose and
diff checks passed. These counts describe the actual runs; the full regression collected
before five additional checks, which were subsequently covered by the focused commands.
This completes the control-plane task; 005.2 release execution is next. Remote enforcement
and deployment remain explicitly deferred.

