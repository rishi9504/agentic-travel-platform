# Codex Prompt 004 — Evaluation Platform

This task runs after Task 003.5 and before Task 005.

Read first:

- `README.md`
- `codex/README.md`
- `docs/design/004-evaluation-platform.md`
- `docs/architecture/00-system-overview.md`
- `docs/architecture/01-studio.md`
- `docs/architecture/04-promotion-environments.md`
- `docs/architecture/05-rbac.md`
- `docs/architecture/06-capability-registry-routing.md`
- `docs/architecture/07-roadmap.md`
- current Studio API domain, models, authorization, registry, migrations, tests and Studio Web code

Preserve every invariant and test established by Tasks 001–003.5.

## Goal

Build the provider-neutral quality and evidence subsystem for the platform. It must run reproducible offline evaluations against an exact immutable target, persist trustworthy evidence, expose only authorization-safe views, and provide contracts that Tasks 005 and 006 can reuse.

Task 004 measures and records evidence. It must never promote, certify, deploy or mutate the lifecycle of an AgentVersion.

## Architectural invariants

1. Every run targets an exact immutable AgentVersion. Never resolve `latest` during execution.
2. Every run snapshots exact DatasetVersion, EvaluationSuiteVersion, EvaluatorVersion and execution configuration identities.
3. Dataset versions, evaluator versions, suite versions, run inputs and completed evidence are immutable.
4. Offline evaluation, certification evidence and future online observations are distinct concepts.
5. Hidden evaluation data is protected by backend response shaping and authorization; it must not be sent and hidden with CSS.
6. Execution is asynchronous. HTTP creates or reads work; it does not stay open while model/tool execution runs.
7. External calls occur outside database transactions and outside row locks.
8. Retries are bounded, observable and idempotent. Retry a failed case/attempt, not every completed case in the run.
9. Target failures, evaluator failures and infrastructure failures remain distinguishable.
10. Evaluation success cannot directly change AgentVersion lifecycle or registry publication status.
11. Provider services such as OpenAI or LangSmith are adapters, never the evaluation system of record.
12. Continuous Integration (CI) is deterministic and requires no paid external service.

## Part A — Domain model

Implement first-class resources rather than one opaque EvaluationRun JSON document.

### Datasets

- `EvaluationDataset`: logical benchmark identity and metadata.
- `DatasetVersion`: immutable numbered/content-addressed snapshot with content hash, case count, visibility/classification and creator provenance.
- `EvaluationCase`: stable identity within a DatasetVersion, deterministic ordinal, input, optional reference/expected data and metadata.

Support dataset purposes such as `DEVELOPMENT`, `REGRESSION`, `HOLDOUT` and `CERTIFICATION`. Purpose and visibility are explicit and are not inferred from names.

Publishing a DatasetVersion freezes its ordered cases. Changes require a new version. Calculate a deterministic content hash from canonical content and reject mutation after publication.

Initial small case payloads may live in PostgreSQL. Keep large payload/artifact access behind an `ArtifactStore` interface with a local/test adapter so a later S3 adapter does not alter domain semantics.

### Evaluators and suites

- `EvaluatorDefinition`: logical evaluator identity.
- `EvaluatorVersion`: immutable versioned configuration and implementation reference.
- `EvaluationSuite`: logical suite identity.
- `EvaluationSuiteVersion`: immutable ordered collection of exact EvaluatorVersion references plus aggregation configuration.

Support provider-neutral evaluator families:

- deterministic/code-based
- Large Language Model (LLM)-as-judge
- trajectory/tool-use
- safety/policy
- run-level aggregate/summary

Each EvaluatorVersion declares at least its metric key, family, configuration, whether it requires reference data, visibility, severity and implementation adapter key. Never execute arbitrary source code uploaded through an API. Resolve only trusted evaluator adapter keys registered by the application.

### Targets and execution results

Create a generic `EvaluationTargetRef` and `EvaluationTargetInvoker` boundary. Task 004 implements an AgentVersion target adapter; the contract must allow Super Agent, workflow and tool targets later without changing the evaluation domain.

Task 004 does not yet have the deployment/environment-binding subsystem. The
initial deterministic AgentVersion adapter may execute a trusted local fixture or
configured provider adapter against the exact manifest, but it must not insert
physical endpoints, credentials or secrets into Agent Manifest or Capability
Registry records. Persist the chosen invocation adapter/configuration identity in
the run snapshot so the execution remains reproducible. A later deployment-binding
adapter must fit behind the same invoker contract.

The invocation contract returns a typed `ExecutionResult` containing, where available:

- output
- structured trajectory/tool calls
- latency
- model/tool call counts
- input/output token usage
- estimated cost and currency
- trace ID and correlation ID
- structured evidence/artifact references
- normalized error category and retryability

Do not put OpenAI-, Anthropic-, LangSmith- or LangGraph-specific branching in evaluation orchestration.

### Runs and evidence

- `EvaluationRun`: exact target + DatasetVersion + EvaluationSuiteVersion + immutable execution-policy snapshot + optional baseline run/target reference.
- `CaseExecution`: one logical case execution and its current/terminal state.
- `ExecutionAttempt`: bounded attempt history so retries do not erase earlier failures.
- `EvaluationResult`: one exact EvaluatorVersion result for one CaseExecution.
- `RunMetric`: aggregate metric with sample count and aggregation method.
- `EvaluationArtifact`: metadata/reference for large traces, outputs, judge evidence or logs.
- `QualityObservation`: provenance-bearing metric derived from a completed run for controlled registry/policy consumption.

Use uniqueness constraints to prevent duplicate logical case executions and duplicate evaluator results while retaining attempt history.

Do not reduce quality to one mutable score. Preserve named dimensions such as task success, routing accuracy, safety, groundedness, schema compliance, latency and cost. Composite scores are derived policy, not the only stored evidence.

## Part B — State machines and failure semantics

Use explicit run states:

```text
QUEUED -> RUNNING -> COMPLETED
                  -> PARTIAL
                  -> FAILED
QUEUED/RUNNING -> CANCELLING -> CANCELLED
```

Use explicit case states such as:

```text
PENDING -> CLAIMED -> RUNNING -> COMPLETED
                            -> RETRYABLE_FAILURE -> PENDING
                            -> TERMINAL_FAILURE
PENDING/CLAIMED -> CANCELLED
```

Define and test allowed transitions in domain code. A terminal run is immutable except for append-only audit/operational records explicitly justified by the design.

Use structured failure categories at minimum:

- `TARGET_FAILURE`
- `EVALUATOR_FAILURE`
- `INFRASTRUCTURE_FAILURE`
- `TIMEOUT`
- `RATE_LIMIT`
- `INVALID_OUTPUT`
- `POLICY_FAILURE`
- `CANCELLED`

Record retryability separately from category. A wrong agent answer is valid evaluation evidence; a broken evaluator or unavailable database is not an agent-quality failure.

Define and test terminal aggregation semantics. Denominators, missing results, partial runs, evaluator errors and failed target executions must never be silently treated as zero-quality scores or successful passes.

## Part C — Asynchronous execution

Implement a provider-neutral `EvaluationJobDispatcher` and a local/PostgreSQL-backed adapter suitable for CI and local development.

The API creates an EvaluationRun in `QUEUED` state and returns immediately. A worker command/process claims and processes work independently.

For the PostgreSQL adapter:

- claim work in a short transaction using safe concurrent-claim semantics such as `FOR UPDATE SKIP LOCKED`
- assign a lease owner and lease expiry
- commit the claim before invoking the target or evaluator
- perform external work without holding a database transaction/row lock
- finalize with a short compare-and-set transaction that verifies ownership/attempt state
- allow expired leases to be reclaimed
- prevent a stale worker from overwriting a newer attempt

SQLite tests may use a deterministic compatible implementation, while PostgreSQL integration tests must exercise the real concurrent claim/recovery semantics.

Separate:

- submission idempotency: repeated POST with the same caller-scoped idempotency key returns the same logical run
- delivery idempotency: duplicate worker delivery cannot create duplicate case/results
- case retry: only retry the failed case/attempt
- explicit new experiment: a new idempotency key may intentionally create another run against the same inputs

Execution policy is snapshotted on the run and includes at minimum:

- maximum concurrency
- per-case timeout
- maximum target retries
- maximum evaluator retries
- retry/backoff policy
- deterministic sampling/seed when sampling is used

Implement bounded local concurrency. Do not issue unbounded provider calls for large datasets.

Provide graceful cancellation: stop claiming new work, do not pretend in-flight external calls were cancelled if they were not, safely finalize/ignore late results according to the state machine, and reach a deterministic terminal state.

Do not add Kafka, SQS, Celery, Temporal or Kubernetes in this task. Preserve the dispatcher boundary so one can replace the initial adapter later.

## Part D — Security, visibility and RBAC

Reuse Task 002 centralized authorization. Extend its permission vocabulary deliberately rather than checking role names inside routes.

Keep at least these authorities distinct:

- manage visible datasets/suites/evaluators
- execute visible development/regression runs
- read visible case-level evidence
- manage holdout/certification assets
- execute certification runs
- read hidden case-level evidence
- read approved certification summaries
- cancel/recover runs

Builders/owners may use and inspect visible development evaluations for agents they can access. Hidden/holdout inputs, references, evaluator prompts/configuration and case-level feedback are restricted to explicitly authorized evaluator/admin identities.

Return dedicated public/summary/detail response models. Do not serialize an Object-Relational Mapping (ORM) graph and delete fields afterward. Unauthorized clients, audit metadata, error messages, logs returned by APIs, artifact URLs and relationship expansion must not reveal hidden content or allow case-count/content inference beyond the approved summary surface.

Every dataset/evaluator/suite version publication, run submission/cancellation/recovery and sensitive certification action must create scoped audit events in the same transaction as its state change.

Task 004 may produce certification-grade evidence, but Task 005 owns promotion-gate policy, final certification rules, overrides and lifecycle changes.

## Part E — Comparison, metrics and provenance

Support an optional baseline relationship so a candidate can be compared with an earlier target/run using the same compatible DatasetVersion and EvaluationSuiteVersion.

Expose absolute and delta metrics without allowing incomparable runs to masquerade as a valid comparison. Validate compatibility explicitly and document any allowed exceptions.

Capture at case and/or run level when available:

- success/failure/pass counts
- task/routing/safety and other evaluator metrics
- average and percentile latency, including p95
- token usage
- model/tool call counts
- estimated cost and currency
- target errors, evaluator errors and retry counts
- wall-clock run duration

Every result and metric must retain provenance to exact target, dataset, suite, evaluator and execution configuration versions. Use stable run/case/execution/trace/correlation identifiers.

Create QualityObservations only through a controlled domain service from eligible completed evidence. Registry quality fields remain a read-optimized projection with source provenance; builders cannot write them directly. If updating registry projections is too broad for this task, implement and test the QualityObservation source model/service and leave projection consumption explicit for Task 005/006. Do not add a public arbitrary-quality-write endpoint.

Leave an explicit extension seam for human annotations and evaluator calibration. The schema/contracts must not assume an LLM judge is ground truth; a full calibration UI is a non-goal.

## Part F — APIs and Studio UI

Add coherent REST APIs for authorized management and use of datasets, versions, evaluators, suites and runs.

At minimum support:

- create/list/read logical datasets
- create a draft DatasetVersion, add/import cases, publish/freeze it, read authorized metadata/cases
- create/list/read evaluator and suite versions
- create a run with an idempotency key and optional compatible baseline
- list/read runs for an AgentVersion
- read run status and safe aggregate metrics
- read case-level results where authorized
- cancel an eligible run

Use pagination and bounded page sizes for cases/results/runs. Do not assume a dataset fits in one response.

Extend the existing Studio Web shell. On Agent Version detail, add:

- available visible evaluation suites/dataset versions
- start run
- queued/running/terminal status
- aggregate metrics, latency and cost
- prior runs and optional baseline comparison
- authorized case-level failures
- certification summary appropriate to permission

Polling is acceptable for V1. Do not add WebSockets solely for run progress.

Hidden content must never be sent to unauthorized clients. Frontend permission-aware rendering improves usability but is not enforcement.

Do not expand the manually duplicated TypeScript contract indefinitely. Generate or mechanically derive the frontend API types/client from the FastAPI OpenAPI schema, or add a tested drift guard with a clear migration path if generation is impractical in this task. Commit deterministic generated artifacts if the chosen workflow requires them.

## Part G — Adapters and local developer experience

Provide deterministic built-in adapters for local use and CI:

- fake AgentVersion target invoker
- deterministic output/schema evaluator
- deterministic trajectory evaluator
- deterministic safety evaluator
- local artifact store
- PostgreSQL/local job dispatcher

Adapters are selected through trusted application configuration/registry keys, not arbitrary import paths submitted by clients.

An optional real model adapter may be included only if it is disabled by default. If enabled, read credentials from environment variables, provide `.env.example` placeholders only, never commit secrets, fail clearly when configuration is absent, and keep all tests independent of it.

Document exact commands to:

1. migrate a fresh database
2. seed identities
3. start API and Studio Web
4. start one or more evaluation workers
5. create/import a sample visible dataset
6. run a deterministic evaluation
7. inspect status/results/comparison
8. stop/restart a worker and demonstrate lease recovery

## Part H — Tests and CI

Add focused unit, API and PostgreSQL integration tests covering at least:

- exact immutable AgentVersion binding; mutable/ineligible target rejection
- dataset, evaluator and suite version immutability/content provenance
- deterministic content hashing and ordered cases
- visible evaluation authorization
- hidden/certification non-disclosure across list/detail/error/audit/artifact surfaces
- caller-scoped submission idempotency
- duplicate worker delivery idempotency
- two workers cannot finalize the same attempt
- lease expiry/reclaim and stale-worker fencing
- no transaction/row lock is held across target/evaluator invocation
- bounded target and evaluator retries
- case retry does not rerun completed cases
- cancellation and late-result behavior
- target vs evaluator vs infrastructure failure classification
- partial-run aggregation and denominator correctness
- concurrency limit enforcement
- cost/token/latency provenance
- compatible baseline comparison and incompatible comparison rejection
- QualityObservation provenance and lack of arbitrary builder writes
- evaluation cannot promote, certify, deploy or publish a version
- frontend safe rendering and hidden-data absence
- OpenAPI/frontend contract generation or drift guard

Use deterministic fake clocks/providers where timing/retry behavior is tested. Avoid flaky sleeps.

Keep existing CI jobs and tests active. Add worker/evaluation checks to SQLite and PostgreSQL jobs as appropriate, preserve migration drift checks, and keep Studio Web build/typecheck/tests green.

## Implementation discipline

Before coding, translate this prompt and the companion design note into a short
implementation plan ordered by domain/migrations, adapters/worker, APIs, Studio UI,
tests and documentation. Follow existing module conventions, but split the
evaluation subsystem into cohesive modules rather than expanding `main.py` or one
domain file into a god module.

Implement a complete deterministic vertical slice before optional real-provider
integration. Do not stop at interfaces, empty routes, placeholder UI or migrations
without working execution. Do not weaken an invariant merely to keep the task
small; if a lower-priority optional surface must be deferred, document the exact
deviation and preserve the contract.

## Required documentation output

Update `docs/design/004-evaluation-platform.md` after implementation with:

- final domain model and migrations
- actual state machines
- worker claim/lease/fencing algorithm
- authorization/visibility matrix
- failure and aggregation semantics
- target/evaluator/artifact/dispatcher contracts
- API and UI surface
- deviations from the proposed design and why
- trade-offs and rejected alternatives
- Task 005, Task 006 and online-evaluation extension points
- operational commands and known limitations

Do not replace the design rationale with a generated file list. The document must explain the implemented architecture.

Also update `docs/design/README.md`, `codex/README.md`, `docs/architecture/07-roadmap.md` and the root README status only after implementation and CI are complete.

## Non-goals

Do not implement:

- Task 005 promotion policy automation or lifecycle transitions
- production online-evaluation ingestion
- full human annotation/calibration UI
- arbitrary user-uploaded evaluator code execution
- Super Agent runtime
- deployment/environment bindings
- travel vertical
- production AWS infrastructure
- Kafka/SQS/Temporal/Celery
- mandatory OpenAI, LangSmith or other external APIs
- WebSocket progress streaming

## Completion criteria

A developer can create and freeze a versioned dataset and suite, submit a deterministic evaluation of an exact immutable AgentVersion, receive a run ID immediately, process it with restart-safe workers, inspect authorization-safe evidence and metrics in Studio, compare it with a compatible baseline, and trace every observation to its exact inputs and versions.

Crashing or duplicating a worker must not duplicate logical results. Hidden content must not cross its backend authorization boundary. A passing run must leave AgentVersion lifecycle and registry publication unchanged. All existing and new CI jobs must be green.
