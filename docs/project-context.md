# Project Discussion and Decision Ledger

Reviewed 2026-09-27 against `dd0a0da`, project conversation retrieval, existing architecture
and the 23 September Evaluation Flow and Stage 5 workbook. This is a synthesis, not a
verbatim archive. Conversation retrieval is incomplete; all-message coverage is not claimed.
No implementation status is inferred solely from a recalled assistant answer.

## Chronology and consequences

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

## Established foundations

Exact immutable targets and evidence, backend hidden-data shaping, independent approval,
auditable rejected attempts, logical dependencies, provider-neutral adapters, and incremental
implementation with deterministic tests. Evaluation never gains deployment authority.

## Recommended defaults now encoded in the 005 prompts

Certification identifies version + policy + evidence + context + validity; approvals recheck
evidence; hidden launch attempts are controlled; release, certification and traffic are
separate concepts. Environment bindings permit authorized shared read-only retrieval as
well as snapshots/sandboxes. Same application environment need not mean same dependency
environment. Independently selected platform digests prevent main from automatically
changing the builder deployment.

These are development defaults, not claims of a production policy approved by an enterprise.
Demo thresholds and attempt budgets are configurable examples.

## Open/deferred matters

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

## Keep context usable

Update this ledger after a material decision. Put detailed rationale in the linked task
design/ADR and actual behavior in its implementation record. Do not paste sensitive
credentials, proprietary workplace details or full chat transcripts into the repository.

## Task 005 closure — 2026-10-08

Offline policy/certification is implemented and locally verified; next is 005.1.
The [implementation record](design/005-promotion-policy-hidden-certification.md#post-implementation-record)
documents the exact boundary: pinned policies, transactional approval rechecks,
append-only observations, scoped exceptions, hidden limits, identity-isolated Studio
views, deterministic seeds and migration recovery. Global governance serialization
is an intentional v1 correctness trade-off; no distributed policy engine or runtime
traffic control is claimed. Certificate renewal and finer-grained lock sharding remain
future work. Current results: 169 PostgreSQL tests; 149 SQLite tests plus 20 skips;
15 frontend tests and build passed. These are local observations, not remote CI.


## Task 005.1 closure - 2026-10-09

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
See the [implementation record](design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record),
[chapter 10](system-design-agent-mapping/10-environment-bindings-compatibility/README.md) and
[ADR 005](adrs/005-immutable-environment-context.md) for rationale and failure exercises.
Task 005.2 is next; no 005.2 or 006 implementation is claimed.


## Task 005.2 closure - 2026-10-12

Implemented immutable exact environment release intent, durable DEPLOY/SMOKE work with
stable operation identity, leases/fences, deadline, retry and cancellation; fake adapters
produce explicitly LOCAL_SIMULATED readiness at zero initial exposure. Separate audited
rollout revisions implement INTERNAL/CANARY/FULL/ROLLBACK/PAUSE. Full activation swaps
complete capability bundles atomically; rollback reuses unique descriptors with new
activation history and current eligibility. Different environment versions survive
lifecycle progress. Current approval, role/owner independence, bound policy, evidence,
certificate and compatibility are rechecked at every exposure path and exact retry.

Migration preserves legacy registry history as LEGACY_UNVERIFIED; active serving search
excludes it without manufactured evidence. Studio shows environment matrix, blockers,
safe certificate/smoke context and permitted actions. Release metrics and the repeatable
local demo cover failed smoke, full activation, rollback, revocation and pause. Chapter
11, ADR 004 and architecture records explain actual symbols/tests, crash scenarios,
recovery and total lock order rather than presenting the planned cloud design as done.

Full SQLite: 203 passed / 30 skips. Full PostgreSQL: 233 passed. Final release/migration
SQLite: 28 passed / 9 skips plus 2 final authority checks; final PostgreSQL checks passed
3 + 2 + 6 cases, including all five additions after full-suite collection. Frontend:
24 passed and production build passed. Migrations/drift, populated legacy upgrade,
Compose and diff checks passed. No blocked verification. Exact runs:
[005.2 final validation](design/005.2-environment-release-rollout-rollback.md#final-local-validation).

The local registry/projection fails closed on expiry/revocation; it never proves that
remote traffic stopped. Task 006 must consume the current eligible primary/candidate,
exact context and live permissions, and honor PAUSE. Cloud controller signing/trust,
remote IAM, runtime invocation, Jev and online evaluation remain deferred. Next is 006.


## Consolidated learning edition — 2026-10-14

The owner requested updated documentation through 005.1 and one page containing the architecture, design rationale and system-design connections. [The handbook](handbook-through-005.1.md) provides an integrated walkthrough and full checkpoint sources pinned to `9ed93b0`. It preserves the now-completed 005.2 status in live indexes instead of rolling the repository back to the requested reading scope. This update consulted the visible project discussion and repository ledger; it does not claim access to every historical chat. No application test counts were generated by this documentation-only change.

## Task 006 prerequisite completion — 2026-10-19

The owner authorized preparation for Super Agent implementation after 005.2 closure.
The [006 design](design/006-super-agent-runtime.md), ordered prompt and ADR 006 now define
a provider-neutral bounded Python state machine, fake local adapters, exact primary/candidate
selection, live per-call authority, caller-scoped traces and safe synchronous recovery.
DIRECT_TOOL uses a released agent's authorized dependency context; no new ungoverned catalog.
Canary preserves the existing no-fallback semantics. Evaluation and public serving authority
remain separate; no borrowed execution grant or endpoint bypass is permitted.
Current runtime.consume is supplemented by explicit planned nonproduction preview permission.
Real writes, remote transport, durable human waits and graph-framework adoption are deferred.
006 is READY for implementation, not DONE; no application tests were run for this design edit.
The visible project discussion and repository ledger informed this preparation; exhaustive
historical chat coverage is not claimed. The pinned handbook through 005.1 remains unchanged.


## Task 006 implementation checkpoint - 2026-10-19

Integrated upstream 8abdc9f/68d225a before closure: those commits supplied the companion
missing from the initial checkout, plus the through-005.1 handbook. The runtime was
expanded to match the authoritative receipt, preview, schema, budget, capacity, recovery
and offline-evaluation requirements. No earlier checkpoint counts establish completion.

Actual package is services/super_agent with typed ports, deterministic providers,
release-aware admission, bounded sequential composition, concrete local operation
contracts, a shared physical call pool, canonical request receipts and explicit recovery.
The existing app exposes owner-only request/read/clarification APIs and administrator
aggregate metrics. Additive migrations preserve previous governance and runtime history.
The explicit demo covers tool/expert/workflow/clarification/canary/pause/context drift;
the offline harness evaluates unpublished typed fixtures without a serving release and
cannot grant public authority. No startup role/release mutations occur.

Focused final runtime SQLite checks passed 61 with 2 PostgreSQL-only skips; 8 targeted
PostgreSQL checks passed for replay/recovery/dispatch fencing and schema/plan validation.
All 24 frontend tests and production build passed. Full final SQLite/PostgreSQL suites
are running. Exact final results will be recorded in the [006 design](design/006-super-agent-runtime.md#final-validation).
Task remained IN PROGRESS at this checkpoint; see the completed closure below.

Real provider/MCP calls, remote IAM, distributed capacity, bookings/payments/tickets,
durable human waits, persistent memory, cloud deployment, Jev, online evaluation and
travel UI remain future work. Process-local fencing and result rejection do not prove
that a remote side effect stopped. Interrupted synchronous requests are status-repaired,
not replayed. See chapter 12 and canonical ADR 006 for failure drills and alternatives.


## Task 006 closure - 2026-10-19

Completed the authoritative bounded, release-aware local runtime design, including request
replay races, monotonic recovery, scoped consumption/preview, concrete contracts, exact
canary/rollout context, global call/capacity limits, private traces, safe metrics, offline
isolation and repeatable demos. The final implementation commit e8cb1d7 passed all CI jobs:
307 PostgreSQL tests; 273 SQLite tests / 34 skips; 24 frontend tests plus production build;
migrations/drift and Compose. Local complete/focused runs are separately recorded in the
[006 validation record](design/006-super-agent-runtime.md#final-validation); earlier checkpoint
counts were not substituted for final verification. No blocked checks remain.

Recovery command: `python -m services.super_agent.recovery`; expired requests become
INTERRUPTED without replay. Retention/purge is explicit and documented. All readiness and
runtime execution remain LOCAL_SIMULATED. Real transports, downstream IAM, distributed
quota storage, writes, durable HITL/graph execution, memory, Jev, online evaluation and
travel UI remain deferred. Next is Task 007 and its hardened companion design.


## Frontend overhaul and transfer decision — 2026-10-25

Source baseline: 3d86bdb. Relevant project conversations were retrieved and compared
with current source; retrieval is partial, not a claim that every historical chat was read.
The user wants the frontend to reflect backend runtime stages and expose completed
API/agent workflows, with design rationale for learning.

The [single-page overhaul plan](design/006-ui-overhaul-plan.md), endpoint inventory and
paired 006.1–006.5 prompts/designs now specify the work. 006.1 is next, followed by
evaluation, governance, interface parity and portable transfer. This supersedes direct
progression to 007 and earlier conversational numbering for live integration. All new
tasks are unimplemented; backend 001–006 completion remains unchanged.

Latest identity decision supersedes earlier advice requiring identical database IDs:
preserve a trusted portable agent/skill identity while allowing environment-local primary
keys. capability_key is a routing key, not automatically that identity. Export a fixed
snapshot; destination preview shows exact content/diff, identity resolution, owner mapping
and local bindings. Explicit confirmation creates a draft through the destination service.
It must bind to the reviewed snapshot, recheck authority/concurrency, and be atomic and
retry-safe. Import does not activate releases or copy source approvals/credentials.
Fork creates a new portable identity with lineage. Schema migrations establish mapping
tables once; per-agent transfers are product workflows, not migrations or SQL scripts.
006.5 adds these backend contracts and tests with two isolated databases.

## Runtime workspace checkpoint - 2026-10-25

User authorized 006.1 and 006.2 and periodic checkpoint pushes. Implemented the
006.1 permission-shaped shell, owner-safe paginated runtime projection, event detail
and in-memory exact-intent recovery. Current acceptance status and learning rationale
are in the 006.1 design/chapter 12. Browser initialization is currently unavailable;
no completed real browser journey or DONE status is claimed.

## Resumed workspace implementation - 2026-10-26

006.1 checkpoint 59260e6 was pushed before the usage-limit interruption. The owner
authorized resuming both tasks. 006.2 asset authoring, run launch/detail and safe API
projections now pass focused backend/component checks. Playwright against a fresh
disposable database provides the real-browser acceptance path because the bundled
browser plugin still fails initialization. It uses real local workers and fixture
adapters; no normal development database or live transport is involved.

## Task 006.1 / 006.2 closure - 2026-10-26

Completed and pushed the shared permission-aware shell, Run, and Evaluate within the
existing LOCAL_SIMULATED boundary. Checkpoints: 59260e6 (runtime), e3072d7 (evaluation).
The latter passed full CI: 314 PostgreSQL tests, 280 SQLite tests / 34 skips, 42 frontend
tests/build and six real API browser journeys. Guided entity entry and structured
validation follow-up passed 44 local frontend tests/build and all six browser journeys.
The complete local SQLite run separately passed 280 / 34 skips. Detailed validation is
in the 006.1/006.2 designs; no old Task 006 count establishes this closure.

Runtime receipt ownership and current consume/preview authority govern history and
detail even for administrators. Evaluation lists use SQL scope filtering and restricted
response shaping; artifact metadata/content retains authorization and integrity checks.
Exact run intent/key stays in memory only; receipt-less asset writes require explicit
list reconciliation. Raw prompts, private reasoning, storage keys and live permissions
are not newly persisted in browser storage. Chapter 5/6/12 and ADR 006.1 explain the
actual source, alternatives, transaction boundaries, failures, exercises and evolution
signals. The through-005.1 handbook remains unchanged. Next is 006.3; later parity,
transfer, travel and live integrations retain their authored/deferred status.

Final c351d3d CI [40326326766](https://github.com/rishi9504/agentic-travel-platform/actions/runs/40326326766) passed every job, including 44 frontend tests and all six browser journeys; 314 PostgreSQL tests and 280 SQLite tests / 34 skips passed. This supersedes the frontend-only local follow-up verification with complete final-source CI.

## December product fast path — 2026-12-20

The owner authorized creating ordered Codex prompts for a usable private travel companion and a review-later PR workflow. Planning baseline: main 41fb92e. The [master prompt](../codex/007-december-travel-mvp.md) batches permission preflight before work and instructs Codex to complete unblocked local implementation without waiting for intermediate PR reviews, keep separate stacked review PRs plus a main-target aggregate PR, and never auto-merge or deploy without explicit authority. Missing live keys/budget/target are separately tracked; no broad access or substitute simulated live evidence. The decision temporarily defers 006.3–006.5; their contracts remain unchanged.

007.0 addresses verified source-level concerns and audits additional DB integrity/digest findings without breaking historical evidence; 007.1 routes/places and read-only Maps MCP; 007.2 trip state and detour ranking; 007.3 mobile companion and governed runtime; 007.4 private deployment readiness and field acceptance. Global lock redesign, release joins, richer canary allocation and broader semantic routing should follow measured need and future Studio/transfer work. Provider and infrastructure choice remains contingent on actual configured access and evidence. No personal itinerary, location or credentials belong in the public repository. This is a documentation-only checkpoint, not implementation, new test results or deployed behavior.
