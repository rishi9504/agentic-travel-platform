# Task 004 Design — Evaluation as the Platform's Evidence Subsystem

Companion implementation prompt: [`codex/004-evaluation-platform.md`](../../codex/004-evaluation-platform.md)

## Why this task deserves a design document

Task 004 is not merely an "offline evaluation page." It establishes the quality and evidence substrate that later work will depend on:

- Task 005 consumes evidence to decide whether promotion policy is satisfied.
- Task 006 reuses the target invocation and trace contracts for the Super Agent runtime.
- Task 007 contributes real travel datasets and compares agent versions.
- online evaluation later contributes production observations without being confused with controlled offline experiments.
- observability integrations export traces without becoming the platform's system of record.

The core design principle is:

> Evaluation measures and records. Policy decides. Promotion changes lifecycle. Deployment binds artifacts to infrastructure. These are separate responsibilities.

If Task 004 directly promotes versions, embeds provider logic, leaks hidden cases or performs long work inside HTTP requests, every later task inherits the mistake.

## Requirements and constraints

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

## Domain model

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

### Why logical resources and versions are separate

`travel-core` is a human-friendly dataset identity. `travel-core:v7` is evidence-grade input. Updating a case creates `v8`; it must not rewrite the meaning of an old score.

The same applies to evaluator prompts, thresholds, rubrics and suite composition. A result such as `task_success = 0.94` is uninterpretable unless we know:

- exact target version
- exact dataset version
- exact suite/evaluator versions
- execution configuration
- model/tool/runtime configuration
- aggregation method and denominator

The EvaluationRun snapshots these references once. Workers do not re-resolve "latest" after submission.

### Dataset purpose is explicit

A dataset can serve `DEVELOPMENT`, `REGRESSION`, `HOLDOUT` or `CERTIFICATION` purposes. These labels establish intended policy and visibility; names such as `secret-final-v2` do not.

DatasetVersion publication canonicalizes ordered case content, calculates a stable hash and freezes the version. Content addressing detects accidental drift; human-readable version numbers make the history navigable.

### Evidence is decomposed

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

## Evaluation target boundary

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

## Evaluator boundary

The platform needs multiple types of evidence:

- deterministic checks for schema, exact values and invariants
- Large Language Model (LLM)-as-judge checks for semantic quality
- trajectory checks for tool choice/order and prohibited actions
- safety/policy checks
- summary evaluators for dataset/run-level properties

An EvaluatorVersion names a trusted application adapter key plus immutable configuration. It does not accept an arbitrary Python import path or uploaded executable code. That prevents the evaluation feature from becoming a remote-code-execution service.

Evaluator results preserve raw dimensions rather than collapsing everything into `quality_score`. Different capabilities have different policy priorities: a payment agent may treat correctness and safety as hard gates, while a discovery agent may tolerate small quality deltas for much lower latency.

LLM judges are not ground truth. The model leaves room for human annotations and calibration runs that measure judge-human agreement, without requiring the full annotation product in Task 004.

## Asynchronous execution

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

### Why PostgreSQL first

The project already requires PostgreSQL. A database-backed queue is sufficient for learning and for the initial workload, and it keeps local operation simple. The domain depends on `EvaluationJobDispatcher`, so SQS, Kafka or Temporal can replace job delivery later without changing what an EvaluationRun means.

Kafka would be justified by requirements such as a replayable shared event log, many independent consumer groups or sustained stream throughput. SQS would be justified when managed queue isolation and independent worker scaling outweigh another infrastructure dependency. Temporal would be attractive for durable multi-step workflow orchestration. None is required merely to execute bounded offline cases today.

### Claim, lease and fencing algorithm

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

### Three kinds of idempotency

These are easily confused:

| Concern | Rule |
|---|---|
| submission retry | same caller-scoped idempotency key returns the same run |
| duplicate delivery | same logical case/evaluator cannot create duplicate results |
| intentional re-run | a new idempotency key can create a new experiment using identical inputs |

A uniqueness constraint only on target + dataset + suite would incorrectly prevent intentional repeated experiments. A uniqueness constraint only on worker attempt would permit duplicate logical evidence.

### Run retry versus case retry

Target timeouts and provider rate limits normally retry one case. Restarting the entire run wastes cost and can change already completed stochastic outputs. Attempt history remains append-only so the final evidence does not erase the failures that preceded it.

Target and evaluator retry budgets are separate. Retrying a broken judge should not necessarily invoke the target again, provided the immutable execution artifact needed by the evaluator is available.

### Concurrency and backpressure

`max_concurrency`, timeouts, retry budgets and backoff are part of the run's frozen execution policy. A 10,000-case dataset must not produce 10,000 simultaneous model calls. Later adapters may add tenant/provider quotas, but bounded worker concurrency is required now.

## State and failure semantics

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

## Hidden evaluation security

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

## Comparison as a first-class operation

An absolute score rarely answers the production question.

```text
Candidate v5: task success 95%, p95 latency 2.9 s, average cost $0.094
Baseline  v4: task success 91%, p95 latency 1.7 s, average cost $0.031
```

The useful decision is whether four percentage points justify approximately three times the cost and materially higher tail latency.

Runs may therefore reference a baseline and expose deltas. Comparisons require compatible dataset and suite versions unless a deliberate future comparison policy says otherwise. Comparing scores from different datasets without marking the incompatibility creates false regression conclusions.

Pairwise judge evaluation can be added as an evaluator type; baseline metadata is still useful for deterministic metric deltas.

## Cost, latency and provenance

The evidence model treats tokens, model/tool calls, latency and estimated cost as evaluation output, not optional logging trivia. A version that is slightly more accurate but too slow or expensive may be a regression.

Every case gets stable run, case, execution, trace and correlation identities. Task 006 can later emit the same trace contract across request processing, retrieval, planning, expert invocation and tool execution. Trajectory evaluators can then inspect runtime behavior without coupling to one tracing vendor.

QualityObservation is the controlled bridge into registry quality metadata. It includes metric, value, source run, target version, environment/context and timestamp. Builders cannot post arbitrary observations. Registry values are projections and must remain traceable to evidence.

## Storage strategy

PostgreSQL stores relational metadata, state, scores, small payloads and provenance. Large traces, documents, screenshots, judge evidence and debug bundles go through ArtifactStore.

Task 004 supplies a local/test ArtifactStore. A future S3 adapter can return opaque internal references. Authorization is checked before resolving or issuing access; storing a presigned URL directly in broadly visible metadata would bypass the intended boundary.

The initial implementation may keep small case inputs in PostgreSQL for simplicity. The version/content model and ArtifactStore prevent that convenience from becoming a permanent requirement for every large dataset.

## API and Studio shape

The API exposes versioned resource management plus asynchronous run operations. Case/result/run lists are paginated with bounded sizes.

Studio extends the existing Agent Version page with visible datasets/suites, run creation, status, aggregate metrics, authorized failures, previous runs and baseline comparison. Polling is sufficient initially; WebSockets do not improve domain correctness.

Backend response shaping remains authoritative. Hiding a button or table cell is only usability.

Task 003.5 introduced handwritten TypeScript API models. Task 004 will substantially enlarge the contract, so the prompt asks Codex to generate/mechanically derive types from FastAPI OpenAPI or add a deterministic drift guard. The backend schema should remain the source of truth.

## Promotion boundary

The required flow is:

```mermaid
flowchart LR
    E["Evaluation Evidence"] --> P["Promotion Policy — Task 005"]
    P --> A["Approval / Override"]
    A --> L["Lifecycle Transition"]
    L --> D["Deployment / Registry Binding"]
```

Task 004 ends at evidence. Even a perfect score does not set `CERTIFIED`, `STAGING` or `PRODUCTION`, and it does not publish a registry entry. This separation keeps measurement independently auditable and prevents one compromised evaluator from becoming a deployment authority.

## External integrations

LangSmith can receive/export traces or mirror experiments through an observability adapter. OpenTelemetry can do the same at a lower-level telemetry boundary. Neither owns the authoritative EvaluationRun, permissions or promotion evidence.

Real model adapters read credentials from environment variables and remain optional. Deterministic fake target/evaluator adapters make local learning and CI reproducible.

## Rejected shortcuts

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

## Evolution path

### Task 005

Promotion Policy queries immutable Evaluation Evidence and QualityObservations, applies risk-dependent thresholds, baseline regression rules, separation of duties and explicit override policy, then participates in promotion decisions. It does not reinterpret raw hidden data in route handlers.

### Task 006

Super Agent implements/reuses EvaluationTargetInvoker and ExecutionResult/trace contracts. Its production path resolves certified capabilities and later deployment bindings; evaluation can compare router/planner versions using the same datasets and evaluator suites.

### Online evaluation

Production traces later enter a separate observation/feedback ingestion path. Online observations can suggest new regression cases and update time-windowed quality views, but they are not mislabeled as controlled certification runs. Promoting a production failure into a dataset creates a new DatasetVersion with provenance and privacy review.

### Infrastructure scale-out

- replace PostgreSQL dispatcher with SQS when managed queue isolation and independent scaling are warranted
- consider Kafka when replayable multi-consumer streams are actually required
- consider Temporal when evaluation becomes a complex durable workflow rather than independent cases
- replace local ArtifactStore with S3
- add provider/tenant rate-limit schedulers and autoscaled workers
- add OpenTelemetry/LangSmith exporters without changing the evidence system of record

## Interview takeaways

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

## Implementation review checklist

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

## Implemented architecture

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

### Implemented authorization and response shaping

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

### Implemented API and Studio surface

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

### Operations, deviations and known limitations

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
