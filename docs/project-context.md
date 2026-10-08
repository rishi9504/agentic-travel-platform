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
