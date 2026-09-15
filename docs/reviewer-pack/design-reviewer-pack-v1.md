# Design Reviewer Pack v1

**Classification:** personal, code-free architecture reference  
**Coverage:** Studio control plane and Evaluation Platform through Task 004, plus the proposed Task 004.1 hardening design  
**Review status:** conditionally accepted; hardening findings are listed below

## 1. Purpose

This document provides a concrete comparison architecture for design reviews. It is
not a claim that one architecture fits every product, and it is not an
implementation template to copy verbatim.

Use it to ask:

- Which invariants transfer to the system under review?
- Which constraints differ?
- Which complexity is justified today?
- Which failure, security or ownership boundary is missing?
- What evidence would justify evolving to another component?

## 2. System context

The platform separates three responsibilities:

~~~mermaid
flowchart TB
    B["Builders and reviewers"] --> S["Studio control plane"]
    S --> R["Versioned capability registry"]
    U["End users"] --> A["Super Agent runtime plane"]
    R --> A
    A --> E["Expert agents, tools and data"]
    A --> P["Product experience"]
~~~

| Plane | Owns | Must not own |
|---|---|---|
| Studio control plane | authoring, immutable versions, authorization, evaluation evidence, promotion workflows and audit | user-request routing and live execution |
| Capability Registry | environment-scoped, approved capability discovery contracts | physical secrets or arbitrary draft configuration |
| Super Agent runtime | request understanding, candidate retrieval, policy filtering, planning, execution and verification | authoring or promotion decisions |
| Product plane | user experience and domain workflows | platform governance |

The strongest boundary is that the runtime consumes published capability contracts;
it does not inspect mutable drafts or maintain an independent hard-coded catalog.

## 3. Core invariants

1. Behavior-changing configuration belongs to immutable AgentVersions.
2. A submitted version cannot be edited; behavior changes require a new version.
3. Promotion workflow state is separate from resource lifecycle state.
4. Evaluation produces evidence; it cannot promote, certify, publish or deploy.
5. Promotion policy consumes evidence and approvals before lifecycle changes.
6. Authentication identifies a principal; persisted Role-Based Access Control
   (RBAC) assignments authorize actions.
7. Production runtime discovers only explicitly published Production capabilities.
8. Logical capability identity is separate from physical deployment binding,
   endpoint, secret and quota configuration.
9. Candidate retrieval reduces the capability set before a model performs final
   routing; prompt size must not grow linearly with registered capabilities.
10. Sensitive mutations and their audit records commit or roll back together.
11. External model, queue, object-storage and observability products are adapters,
    not domain owners.
12. Hidden evaluation material must not cross an unauthorized backend response
    boundary.

## 4. Control-plane lifecycle

~~~mermaid
flowchart TB
    D["Draft Agent Version"] --> F["Frozen immutable version"]
    F --> E["Evaluation evidence"]
    E --> PP["Promotion policy — next phase"]
    PP --> AP["Independent approval"]
    AP --> LS["Lifecycle transition"]
    LS --> CR["Environment registry publication"]
    CR --> DB["Deployment binding — later"]
~~~

Lifecycle eligibility and physical deployment are deliberately separate. A
Production lifecycle state does not imply that an endpoint exists, and an endpoint
must not make a draft capability discoverable.

## 5. Capability discovery and runtime boundary

~~~mermaid
flowchart TB
    Q["Normalized request and entities"] --> CS["Capability search"]
    CS --> K["Top-k candidates"]
    K --> PF["Authorization and policy filter"]
    PF --> HF["Quality and health filter"]
    HF --> PR["Planner and router"]
    PR --> EX["Capability invocation"]
~~~

The registry contains logical contracts, routing metadata, provider identity and
evidence-derived quality observations. A later environment binding resolves:

~~~text
logical capability
→ approved provider version
→ environment deployment
→ service identity and secret reference
→ timeout, retry and circuit-breaker policy
→ physical invocation
~~~

Physical URLs and credentials do not belong in immutable manifests or discovery
records.

## 6. Evaluation as an evidence subsystem

The evaluation domain separates logical resources, immutable versions, execution
and evidence:

~~~mermaid
flowchart TB
    D["Evaluation Dataset"] --> DV["Immutable Dataset Version"]
    ED["Evaluator Definition"] --> EV["Immutable Evaluator Version"]
    S["Evaluation Suite"] --> SV["Immutable Suite Version"]
    EV --> SV
    T["Exact target version"] --> R["Evaluation Run"]
    DV --> R
    SV --> R
    R --> C["Case Executions and Attempts"]
    C --> ER["Evaluator Results"]
    ER --> M["Run Metrics"]
    M --> Q["Quality Observations"]
~~~

An EvaluationRun binds:

- exact immutable target version
- exact DatasetVersion
- exact EvaluationSuiteVersion and EvaluatorVersions
- invocation adapter/configuration identity
- execution policy
- optional compatible baseline
- stable provenance and trace identities

No worker resolves a mutable "latest" target during execution.

### Evaluator families

The abstraction supports deterministic/code checks, model-as-judge checks,
trajectory/tool-use checks, safety checks and run-level aggregation. Trusted adapter
keys are resolved by application configuration; an API cannot submit an arbitrary
import path or executable evaluator.

Quality remains multidimensional: task success, routing, safety, groundedness,
schema compliance, latency, token usage and cost remain separate observations.
Composite scores belong to explicit policy.

## 7. Asynchronous worker design

Submission returns a run identity immediately. Workers process cases independently:

~~~mermaid
sequenceDiagram
    participant C as Client
    participant API as Evaluation API
    participant DB as PostgreSQL
    participant W as Worker
    C->>API: Submit run + idempotency key
    API->>DB: Persist run and cases
    API-->>C: Accepted + run ID
    W->>DB: Claim case + lease + fence
    W->>W: Invoke target and evaluators
    W->>DB: Fenced checkpoint/finalize
    C->>API: Poll safe result view
    API-->>C: Status and authorized evidence
~~~

The intended claim algorithm is:

1. Claim eligible work in a short transaction using concurrent-safe row selection.
2. Record owner, expiry, attempt and fencing token.
3. Commit before external work.
4. Execute outside database transactions.
5. Checkpoint/finalize in short transactions only when owner and fence still match.
6. Reclaim expired work while preventing stale-worker writes.

Three idempotency concerns remain distinct:

| Concern | Intended rule |
|---|---|
| submission retry | the same caller and request fingerprint return the same run |
| duplicate delivery | a case/evaluator produces at most one logical result |
| intentional experiment | a new key may create a new run with identical inputs |

Target retry and evaluator retry are separate. Evaluator retry should reuse the
checkpointed target output. A wrong answer is evaluation evidence; an unavailable
judge or database is infrastructure/evaluator failure, not a low-quality answer.

## 8. Failure and aggregation semantics

Failures are categorized as target, evaluator, infrastructure, timeout, rate limit,
invalid output, policy or cancellation failures. Retryability is independent of the
category.

Run outcomes distinguish:

- COMPLETED: every required case/evaluator completed under policy
- PARTIAL: usable evidence exists but required work failed
- FAILED: no usable completion exists
- CANCELLED: cancellation reached a deterministic terminal state

Metrics carry their aggregation method and sample count. Missing evaluator output
must not silently become either a pass or a target-quality zero. QualityObservations
are created only from evidence eligible under the relevant policy.

## 9. Security and visibility

Visible development evaluations and hidden holdout/certification evaluations have
different authorities.

| Surface | Builder/owner | Evaluator | Administrator |
|---|---|---|---|
| visible dataset/suite metadata | read | manage/read | full |
| visible case evidence | authorized agent scope | read | full |
| hidden inputs, references and evaluator configuration | none | authorized manage/read | full |
| hidden run summary | restricted status-only view | detailed view | full |
| lifecycle mutation from evaluation | none | none | none |

Hidden content must be absent from unauthorized list/detail responses, errors, audit
details, frontend state and artifact references. Frontend button visibility is a
usability feature, never enforcement.

## 10. Key decisions and trade-offs

| Decision | Why now | Evolution trigger |
|---|---|---|
| PostgreSQL-backed job dispatch | already operated, transactional claim semantics, simple local development | managed isolation, much larger throughput or complex durable workflows |
| immutable versioned evidence | reproducibility and auditability | invariant; storage representation may change |
| provider-neutral invoker/evaluator contracts | prevents model/vendor ownership of the domain | add adapters without changing evidence semantics |
| relational metadata plus ArtifactStore | queryable provenance with a path for large evidence | move artifacts to object storage such as S3 |
| polling for Studio progress | simplest adequate first interface | high update frequency or operational live-view requirements |
| lexical capability retrieval baseline | observable and measurable | measured routing quality or scale justifies hybrid/vector retrieval |
| separate quality dimensions | different capability risks require different policy | composite scores remain derived views |
| evidence separate from promotion | limits evaluator authority and preserves separation of duties | invariant |

Amazon Simple Queue Service (SQS), Kafka and Temporal are alternatives, not maturity
badges. SQS becomes attractive for managed queue isolation; Kafka for replayable
multi-consumer streams; Temporal for durable, multi-step orchestration.

## 11. Scale assumptions

The current design targets:

- hundreds to low thousands of registered capabilities
- evaluation datasets ranging from small developer sets to approximately 10,000
  cases
- horizontally replicated workers with bounded per-run concurrency
- PostgreSQL as the initial source of truth and work dispatcher
- local deterministic execution in Continuous Integration (CI)
- optional model/provider adapters that do not define correctness

These are planning assumptions, not measured production claims. An RFD must replace
them with the internal system's actual throughput, latency, retention, tenancy,
regional, privacy and compliance requirements.

## 12. Task 004.1 durability and scale target

Before evaluation evidence becomes a promotion-policy input, the platform will make
the following boundaries explicit:

- **Session versus job lifetime:** browser close, disconnect, token expiry and logout
  do not cancel accepted work. Reads and cancellation use current authorization;
  workers execute under a bounded durable grant and service identity.
- **Credential lifetime versus run lifetime:** workers acquire short-lived target or
  provider credentials just in time through a `CredentialProvider`, refresh before
  expiry and never persist the submitter's token or raw provider secrets.
- **Dataset size versus API transaction:** large immutable datasets are paged and
  materialized in bounded, checkpointed, idempotent batches after the API returns a
  run ID. A later object-store manifest can replace the PostgreSQL case source.
- **Provider quota versus worker concurrency:** admission is constrained by Requests
  Per Minute (RPM), Tokens Per Minute (TPM) and concurrent calls at provider/model/
  Region, tenant and run scopes. Quota delay becomes durable `not_before` state rather
  than a sleeping worker.
- **Capacity versus fairness:** large offline runs cannot consume the share reserved
  for production traffic or starve other tenants/runs. Throttling reduces the
  affected bucket and recovers cautiously after a stable window.
- **Partial failure versus permanent drift:** renewable leases, fencing, single-writer
  terminalization and idempotent reconciliation repair abandoned work without
  duplicating logical evidence.

No fixed Amazon Bedrock throttle belongs in the domain model. Quotas vary by account,
model, Region, operation and throughput mode. Deployment configuration supplies the
observed/granted quota and a conservative utilization policy; the scheduler records
which limit created backpressure.

## 13. Current Task 004 review findings

The implementation preserves the main architecture, but these items should be
resolved before evaluation evidence becomes a Task 005 promotion dependency.

### Blocking hardening

1. **Run-finalization concurrency:** workers lock their own cases but not the parent
   run while deciding terminal state and aggregating. Concurrent final cases can
   leave the run stuck or race aggregation. Lock the run and make finalization
   single-writer/idempotent, with a PostgreSQL test for two distinct final cases.
2. **Cancellation recovery:** a worker crash after claim can leave the run in
   CANCELLING; the dispatcher only reclaims work from queued/running runs. Add a
   cancellation reaper/reconciliation path that expires active leases and reaches
   CANCELLED.
3. **Lease duration:** the lease is fixed at 60 seconds while configured case
   timeout can be much longer and evaluators have no timeout. Add heartbeat/renewal
   or derive a safe lease from bounded execution time; preserve fencing.
4. **Idempotency binding:** caller + key is unique, but the key is not bound to a
   canonical request fingerprint. Reusing a key with a different target/dataset/
   suite currently returns the old run. Store and compare the request hash and
   reauthorize access when returning an existing run.
5. **Baseline authorization:** compatibility is checked, but access to the baseline
   run's agent is not. Authorize both the candidate and baseline evidence before
   exposing metric deltas.
6. **Visible asset detail permissions:** some visible dataset-case, evaluator-version
   and suite-version detail routes authenticate without requiring the intended
   evaluation read permission. Apply centralized read authorization consistently.

### Important follow-up

1. Enforce evaluator requires_reference before execution; missing references must
   not become false target-quality failures.
2. Execute or reject declared suite aggregation configuration; it is currently
   stored while the worker always uses fixed mean/exclude behavior.
3. Implement retry backoff or remove it from the claimed execution policy until it
   is real.
4. Add evaluator timeout semantics and stable invocation idempotency identities for
   real adapters with possible side effects.
5. Replace the path/method-only frontend check with OpenAPI-derived response types or
   a schema-level compatibility test.
6. Remove or deprecate the older no-op evaluation-hook endpoint so the platform has
   one authoritative evaluation API.
7. Wire ExecutionResult artifacts through ArtifactStore and EvaluationArtifact when
   real adapters begin producing large evidence; verify content on retrieval.
8. Avoid dispatcher starvation when the first eligible case belongs to a run already
   at its concurrency limit.
9. Add database check constraints for evaluation state, visibility, purpose, family
   and failure-category columns, complementing domain validation.
10. Use decimal database types for monetary cost if cost becomes policy or billing
    evidence.

These findings do not invalidate the control-plane/evidence architecture. They
identify the difference between a strong deterministic vertical slice and a
large-scale production implementation.

## 14. RFD review questions

For any proposed architecture, ask:

### Requirements

- What traffic, data volume, latency, availability and retention are required?
- Which requirements are measured versus assumed?
- What must be synchronous, and what can be eventual?

### Ownership and boundaries

- Which component is the source of truth?
- Does any adapter or vendor accidentally own domain semantics?
- Are control-plane and runtime-plane responsibilities separated?
- Where do deployment endpoints, identities and secrets live?

### Data and evolution

- Which records must be immutable and reproducible?
- How are schema and evaluator changes versioned?
- Can historical evidence still be interpreted after configuration changes?

### Concurrency and failure

- What happens after duplicate delivery, timeout, process death or network
  partition?
- What is the idempotency scope and request fingerprint?
- Is there a lease, heartbeat and fencing mechanism?
- Can two workers finalize or aggregate the same logical resource?
- How does cancellation reach a terminal state after a crash?
- Does accepted work survive browser logout and short-lived credential rotation?
- Can a large input resume from a materialization checkpoint?
- Which request, token and concurrency quota scopes apply, and how is capacity shared
  fairly with latency-sensitive traffic?

### Security

- Does sensitive data cross the backend boundary and merely get hidden in the user
  interface?
- Are list, detail, error, audit, log and artifact surfaces all authorized?
- Can comparison or aggregation leak another resource's evidence?
- Is separation of duties preserved?

### Quality and operations

- Are target failures separated from evaluator/infrastructure failures?
- Are sample count, missing-data policy and aggregation visible?
- Are cost and tail latency evaluated with quality?
- What signals justify moving to another queue, database or retrieval system?
- Can operators correlate a user request, run, case, attempt and trace?

## 15. How to use this pack

Give this document and the companion work-assistant prompt to the approved assistant.
Provide the internal RFD separately inside the company environment. Ask the assistant
to compare constraints and principles, not source code.

Do not paste the assistant's confidential internal analysis back into this personal
repository. Record only generic lessons that are independently expressible and do
not reveal company systems, incidents or data.
