# Studio UI overhaul: backend progress made usable

Status: 006.1 and 006.2 implemented/verified, 2026-10-26; 006.3-006.5 remain planned. Original source-level gap review: 2026-10-25.
Baseline: commit `3d86bdba4f5c47462401587271f07b91f5ddb4f1` (Task 006 closure).
This is the single reading page for the overhaul. The current frontend was inspected in
source, not launched or visually tested during this planning pass. Relevant project-chat
decisions were retrieved; that does not mean every historical chat was available.

## Outcome and boundaries

Make the implemented agent lifecycle usable from a browser: author a version, prepare
environment context, evaluate, review, release, run, and inspect the result. Keep the
backend authoritative for permission, state, eligibility, identity and execution.
The frontend mirrors backend stages without reimplementing the orchestrator.

Tasks 001–006 stay DONE within their existing local/simulated scope. The current runtime
uses fake adapters; a polished interface must retain LOCAL_SIMULATED labeling.
Real provider transport, Model Context Protocol (MCP) servers, production authentication,
cloud deployment, online evaluation and the travel vertical are separate work.
Cross-installation transfer is a new full-stack feature, not an existing API awaiting a button.

The existing React, TypeScript, React Router and TanStack Query stack is sufficient.
Refactor incrementally; preserve existing routes through redirects and focused regression
tests. No framework replacement or paid design dependency is needed.

## Evidence-backed gap review

| Area | Current source evidence | Gap and consequence | Delivery |
|---|---|---|---|
| Navigation | App.tsx has dashboard, agent/version, registry and audit routes; Shell.tsx has four static navigation entries | No runtime/evaluation/governance workspaces; runtime-only users land in Studio queries | 006.1 |
| Runtime | runtime_api.py supports submit, clarification, owner read and metrics; client.ts has no runtime methods | Task 006 cannot be exercised from the browser | 006.1 |
| Runtime history/progress | No list API; public trace contains node/status/elapsed/code only | Refresh/recovery and honest stage inspection need narrow backend projections | 006.1 |
| Agent authoring | CreateVersion.tsx has a form, but parameters/permissions/risk require JSON; VersionDetail.tsx edits only raw manifest JSON | Editing and creating revised versions is too technical; no guided comparison/derivation flow | 006.4 |
| Evaluation assets | evaluation_api.py supports datasets/cases/evaluators/suites; EvaluationPanel.tsx selects existing assets | Users cannot prepare the assets required to run an evaluation | 006.2 |
| Evaluation inspection | Runs, cancellation, metrics and baseline delta exist; case details are raw JSON; expanded queries do not continuously track list refreshes | Long-running evaluation progress and readable case/artifact inspection are incomplete | 006.2 |
| Governance | PromotionPolicyPanel.tsx implements assessments, review readiness, certification and exceptions | Important behavior already exists, but policy editing is raw JSON; limit/revocation paths and readable history need completion | 006.3 |
| Bindings | BindingPanel.tsx supports selection, validation, publishing and retirement | Dependency/attestation documents are raw JSON; details and attestation revocation are missing from client | 006.3 |
| Releases | ReleasePanel.tsx has environment matrix, local rollout and history | Request form requires manually copied context/approval/assertion IDs; history is bounded; readiness needs guided resolution | 006.3 |
| Operations and access | AgentDetail.tsx has scoped roles; Audit.tsx has an audit viewer | Platform role administration and evaluation/runtime/binding/release metrics lack dedicated UI | 006.4 |
| Pagination | API lists have limits/offsets; several client methods have no pagination arguments | First-page rows are presented as totals; older versions/evidence can be missed | Every task, closed in 006.4 |
| Retry semantics | Many client methods generate a fresh random key on each call | Re-click after a lost response can create another operation rather than recover its receipt | Every mutation owner |
| Identity isolation | IdentityQueries.tsx already remounts and clears queries on identity change | Preserve this safeguard; add coverage for late responses, new forms and transfer previews | Every task |
| Environment transfer | No export/preview/confirm routes in reviewed routers; models use local IDs and capability keys | Portable identity and validated import require backend implementation | 006.5 |

Source anchors: [routes](../../apps/studio_web/src/App.tsx),
[client](../../apps/studio_web/src/api/client.ts),
[version page](../../apps/studio_web/src/pages/VersionDetail.tsx),
[runtime transport](../../services/studio_api/runtime_api.py),
[models](../../services/studio_api/models.py).
The [endpoint inventory](../frontend-api-coverage.md) lists every inspected application
route, its current client/screen reference and its owning task. Client presence is not
proof of complete UX or correctness.

## Proposed workspace and screen design

| Workspace | Main screens | What the user should understand |
|---|---|---|
| Overview | My agents, pending work, environment readiness, recent activity | What needs my attention next; only authorized, accurately scoped counts |
| Run | Request composer, my history, result, execution inspector | What ran, what happened, which release supplied evidence |
| Build | Agent catalog, agent detail, version editor, version comparison, access | What this agent does and what changed |
| Evaluate | Datasets, evaluators, suites, launch wizard, runs/case details | Which exact version/context was tested and whether evidence is complete |
| Govern | Promotion inbox, assessment, certification, policies, bindings, releases | Why a transition is allowed or blocked; who must act next |
| Transfer | Exports, upload, preview/diff, identity and owner mapping, receipt | What will be created locally from the reviewed package |
| Operate | Authorized metrics, audit, platform roles | What is failing and what authority the current identity has |

Overview and navigation are permission-shaped. Runtime consumers may have Run only.
Do not trigger privileged requests merely to populate invisible panels. Agent-scoped
permission must not be inferred from a platform role name.

Replace the long version page with a persistent version header and deep-linkable tabs:
Definition, Evaluation, Promotion, Environment, Releases and History. Ownership belongs
to the agent's Access page. Each tab loads its own authorized data. Preserve links to
existing version IDs.

Use a restrained console layout: the existing dark palette can remain, with consistent
spacing/type tokens, compact tables, clear section hierarchy, searchable selectors,
text-plus-icon status badges and a single primary action per workflow.
Keep local technical IDs copyable in detail drawers; display names, version and environment
in ordinary selectors. Distinguish platform installation from agent release target.
Never label a local PROD target as an actual cloud production deployment.

Desktop Run uses history, result/composer, and an optional inspector. At tablet/mobile
widths, history and inspector become accessible drawers or tabs. Forms use explicit labels,
inline validation, keyboard navigation, focus restoration and announced async status.
Status must not depend on color. Use safe text rendering for model/tool output.

## Runtime progress: exact correspondence, honest visibility

The inspector uses the backend's ten node names, in execution order:

| Backend node | Reader-facing label |
|---|---|
| request_processing | Validate request |
| query_classification | Classify query |
| intent_entity_extraction | Extract intent and entities |
| clarification_check | Check missing information |
| capability_retrieval | Find eligible capabilities |
| planner_router | Choose execution plan |
| execution | Execute tools or experts |
| evidence_aggregation | Collect evidence |
| result_evaluation | Check result |
| post_processing | Prepare response |

Nodes can repeat, and a request can exit before later nodes. Render an ordered event
timeline rather than one irreversible green check per node. Current traces are recorded
after node execution; absence means “not observed,” not “skipped” or “running.”
No animated synthetic progress percentage. While the initial synchronous POST is pending,
show “Submitting/processing”; the browser may not yet have a request ID to poll.
Use bounded polling only once an ID exists. Do not invent streaming or runtime cancellation.

Expose the result status, selected mode, evidence, provenance, missing entities, stage
errors and reported call/token counters. Do not expose hidden reasoning, raw credentials
or unrestricted intermediate state. Show an incomplete/blocked result distinctly from a
successful answer. Clarification creates a linked child request; it is not durable chat memory.

## Shared implementation contracts

- Typed API boundary and structured errors: distinguish loading, empty, forbidden,
  not found, invalid input, conflict, capacity, expired evidence and uncertain network outcome.
- Cache/query keys include identity boundary, relevant environment, version and pagination.
  Identity changes clear sensitive drafts and previews as well as fetched data.
- Retain one idempotency key with one exact request intent until the result is reconciled.
  A new intent gets a new key. Do not persist sensitive payloads in browser storage.
  Endpoints without idempotency require reconciliation or an explicitly added backend contract.
- On generation conflict, refresh and ask the user to review the changed state. Never
  silently retry a rollout with an updated generation.
- Poll only active data at a bounded cadence, pause when appropriate, stop on terminal or
  unauthorized state, and label last update/staleness. An aborted browser fetch does not
  mean backend work was cancelled.
- Implement pagination in every relevant workspace; distinguish page counts, bounded
  observation windows and authorized totals. Do not issue unbounded N+1 dashboard queries.
- Published/frozen content remains immutable. Guided forms preserve supported fields;
  advanced JSON is optional and validated, never the only ordinary path.
- Hidden certification data must be removed by the server before serialization. CSS,
  collapsed panels and browser-only filtering are not access controls.
- Link a blocker to its remediation screen where authorized. Do not duplicate policy
  evaluation in React or enable action solely because the last read said “ready.”

## Backend work needed for usable interfaces

006.1 adds owner-scoped paginated runtime history and typed safe detail/trace metadata.
Do not add raw prompt persistence merely to populate history. Clarification after a
reload may require re-entry because raw requests are not currently persisted.

006.2 may need safe aggregate run browsing or plugin metadata if existing version-scoped
lists cannot serve a bounded screen. Reuse existing contracts first.
006.3 may add permission-shaped action eligibility, selector/detail and history APIs.
006.4 closes aggregate dashboard and operations gaps with explicitly scoped, bounded reads.
All additions preserve current authorization and evidence invariants; they are not
permission bypass endpoints.

006.5 adds portable identity mappings, immutable export snapshots, prepared imports and
atomic confirmation. Existing capability_key is a routing key, not automatically a
trusted portable identity. Existing database primary keys stay local. Production import
creates a draft; it never imports production authority or activates traffic.

## Delivery order and demo milestones

| Task | Scope | Demonstrable exit |
|---|---|---|
| [006.1](../../codex/006.1-runtime-workspace.md) | Shell foundation and runtime workspace | Submit, inspect, clarify, refresh history, see blocked local execution |
| [006.2](../../codex/006.2-evaluation-workspace.md) | Evaluation asset authoring and evidence | Create assets, run a frozen version, monitor and inspect permitted results |
| [006.3](../../codex/006.3-governance-workspace.md) | Guided governance, context and releases | Explain blockers, approve independently, release at zero exposure, activate/pause/rollback |
| [006.4](../../codex/006.4-interface-parity-closure.md) | Authoring, operations, access and parity | Complete one browser journey across all implemented backend stages |
| [006.5](../../codex/006.5-portable-agent-transfer.md) | Export → preview → confirm with portable identity | Import from an isolated installation as an exact, reviewed local draft |

006.1 and 006.2 are complete; 006.3 is next. Later prompts depend on earlier closure. This sequence
supersedes the earlier conversational suggestion that 006.3 would be live integration;
no such prompt exists at the reviewed checkpoint. Travel 007 follows interface and
transfer closure. Real integrations still require their own design and scope.

## Verification and learning

For each task, test meaningful user journeys and backend authorization/conflict invariants.
Use component tests for interactions, contract tests for changed projections, and browser
tests against the real local API with deterministic workers/adapters. Do not rely only
on mocked screens. Exercise builder, evaluator, independent approver, administrator,
runtime consumer and unauthorized identity. Preserve current test gates, record actual
results, and distinguish local simulation from cloud verification.

At 006.4, every endpoint inventory row must have a screen/client/test link or an explicit
noninteractive disposition (for example health probes and compatibility aliases).
006.5 adds its new endpoints and a two-database round-trip suite.

The learning objective is to explain server authority, asynchronous job observation,
optimistic concurrency, immutable artifacts, local/portable identity and prepare–confirm
transactions. Each companion includes a failure drill; implementation must add real
symbols/tests and results under the [learning contract](../learning-documentation-contract.md).
The through-005.1 handbook stays a historical checkpoint; this page describes newer work.

## Delivered workspaces - 2026-10-26

The baseline gap table above is historical evidence. Run now has owner history,
complete clarification, recorded stage events, safe evidence and exact-intent recovery.
Evaluate now authors/publishes paginated assets, launches frozen targets and observes
scoped worker evidence/artifacts. The [coverage ledger](../frontend-api-coverage.md)
records actual client/screen/test links and equivalent immutable projections.
[006.1](006.1-runtime-workspace.md) and [006.2](006.2-evaluation-workspace.md) contain
precise final checks and limits. Shared rationale: [ADR 006.1](../adrs/0061-server-owned-workspace-observation.md).
No 006.3/006.4/006.5 implementation is claimed.
