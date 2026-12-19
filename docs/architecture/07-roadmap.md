# Roadmap

## Current sequence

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
005.2 Environment Release + Rollout + Rollback      DONE (local)
006  Super Agent Runtime                          DONE (local simulated)
006.1 Runtime workspace + UI foundation           DONE (local/simulated)
006.2 Evaluation workspace                        DONE (local/simulated)
006.3 Governance workspace                        AUTHORED (deferred)
006.4 Interface parity closure                    AUTHORED (deferred)
006.5 Portable agent transfer                     AUTHORED (deferred)
007.0 Foundation + live provider boundary          AUTHORED — next
007.1 Maps MCP + routes/places                     AUTHORED
007.2 Trip state + detour ranking                  AUTHORED
007.3 Mobile companion + governed runtime          AUTHORED
007.4 Private deploy + field acceptance            AUTHORED
```

## Why Task 003.5 exists

The backend now contains enough control-plane behavior that continuing to validate it only through raw API calls creates unnecessary friction.

Task 003.5 builds a thin Studio UI and a safe local-development identity flow before the Evaluation Platform is added.

The UI is not a detour from the architecture. Future evaluation, promotion and observability features will use the same Studio shell.

## Task 003.5 scope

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

## Task 004 — Evaluation Platform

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

The [Task 004 prompt](../../codex/004-evaluation-platform.md) and its
[companion design note](../design/004-evaluation-platform.md) now describe the
implemented evidence platform, operational behavior and known limitations.

## Task 004.1 — Evaluation Correctness and Scale Hardening

Task 004.1 makes accepted evaluation work independent of browser/session lifetime,
closes the Task 004 concurrency and authorization findings, adds renewable leases and
reconciliation, materializes large datasets in resumable batches, rotates short-lived
service credentials, and introduces fair provider-neutral RPM/TPM/concurrency
admission control. It now precedes Task 005 so promotion policy never relies
on evidence with ambiguous terminalization or execution authority.

See the [Task 004.1 prompt](../../codex/004.1-evaluation-correctness-and-scale-hardening.md)
and [companion design note](../design/004.1-evaluation-correctness-and-scale-hardening.md).

## Task 004.2 — Evaluation Distributed Correctness Closure

Review found that several Task 004.1 local mechanisms did not yet provide their
claimed distributed guarantees. Task 004.2 introduced hierarchical quota admission,
adaptive throttle wiring, materializer ownership/fencing, persisted scheduler state,
due-driven reconciliation, incremental accounting, deadline propagation and integrated
credential-rotation coverage. Independent review accepted those mechanisms but found
remaining adversarial-path gaps. Task 004.3 subsequently closed and verified those gaps.

The task adds no queue vendor or cloud infrastructure. Its contracts must remain
portable across low-cost local deployment, DigitalOcean Kubernetes/Managed
PostgreSQL/Spaces, and AWS EKS/RDS/S3.

See the [Task 004.2 prompt](../../codex/004.2-evaluation-distributed-correctness-closure.md)
and [companion design note](../design/004.2-evaluation-distributed-correctness-closure.md).

## Task 004.3 — Evaluation Closure Verification

Task 004.3 closes the remaining implementation/guarantee mismatch before promotion
policy consumes evaluation output: each physical provider call receives admission;
external evaluators receive the deadline/cancellation envelope; saturated or invalid
runs cannot block runnable work; normal completion avoids run-wide per-case counts;
reconciliation cannot hide later anomalies or publish stale aggregates; and a forced
materializer lease takeover proves fencing.

Implemented and locally verified: 121 PostgreSQL tests passed; SQLite passed 109 tests
with 12 PostgreSQL-only skips; migration drift, frontend tests/build and Compose
validation passed. The next task is 005; it is not part of this implementation.

See the [Task 004.3 prompt](../../codex/004.3-evaluation-closure-verification.md)
and [companion design note](../design/004.3-evaluation-closure-verification.md).

## Prompt and design-note convention

Beginning with Task 004, every executable `codex/NNN-*.md` prompt has one
same-numbered `docs/design/NNN-*.md` companion. The prompt constrains implementation;
the design note records rationale, alternatives, failure semantics, scale evolution
and interview takeaways. Codex must update the design note after implementation so
the repository retains both the proposed and actual architecture.

## Task 005 — Promotion Policies

The promotion phase has three ordered implementation checkpoints:

1. [005](../../codex/005-promotion-policies-hidden-certification.md): exact evidence eligibility, versioned deterministic gates, hidden certification, independent approval and bounded exceptions.
2. [005.1](../../codex/005.1-environment-bindings-platform-compatibility.md): environment-specific MCP/data bindings, certification context, independently pinned Studio/runtime releases and compatibility.
3. [005.2](../../codex/005.2-environment-release-rollout-rollback.md): release records, registry migration, local rollout/smoke checks and rollback.

Task 005 is complete for offline policy/certification (169 PostgreSQL tests; 149 SQLite tests with 20 PostgreSQL-only skips; 15 frontend tests; build, migrations/drift and Compose checks passed). The design record documents actual APIs, append-only history, recovery and limits. 005.1 is also complete for immutable bindings, independent platform selection, pinned evaluation context and certification context assertions. Its full PostgreSQL run passed 197 tests; final additions passed 10 focused PostgreSQL checks. SQLite passed 174 with 23 skips plus 7 focused final checks; all 19 frontend tests and build passed. See the [005.1 record](../design/005.1-environment-bindings-platform-compatibility.md#final-local-validation). 005.2 is also complete for local release reconciliation, verified registry authority, simulated canary/full activation, pause and eligible historical rollback. Full PostgreSQL passed 233 tests and SQLite passed 203 with 30 skips; final additions passed focused checks on both engines. All 24 frontend tests, production build, migrations/drift and Compose passed. See the [005.2 validation record](../design/005.2-environment-release-rollout-rollback.md#final-local-validation). Next is 006; READY still means authored instructions for subsequent tasks. Real cloud deployment and runtime traffic enforcement remain later work. Finish all three checkpoints before Task 006.

## Task 006 — Super Agent Runtime

**Local bounded runtime implemented; local/CI verification complete.** The [design](../design/006-super-agent-runtime.md), [ordered prompt](../../codex/006-super-agent-runtime.md) and [ADR 006](../adrs/006-bounded-release-aware-runtime.md) define exact release consumption, current invocation authority, bounded plans, local adapters, recovery and the required test matrix.

Consume the certified Capability Registry through the provider-neutral search interface. Implement query processing, classification, intent/entity extraction, candidate retrieval, planning, execution, evidence aggregation, result evaluation and response post-processing.

## Tasks 006.1–006.5 — Frontend overhaul and portable transfer

The 2026-10-25 [source review and plan](../design/006-ui-overhaul-plan.md) adds five
ordered checkpoints before travel: runtime/shell, evaluations, governance/releases,
authoring/operations parity, then portable export–preview–confirm. Each has a paired
prompt/design in the [task index](../../codex/README.md).
006.5 includes backend identity mapping and validated import transactions; it is not
merely wiring existing endpoints. Historical completion records above remain unchanged.
006.1 and 006.2 are complete for local/simulated workspaces, including full CI and real-browser acceptance. Governance 006.3–006.5 are deferred during the December product fast path. Live integrations remain separate from the previously completed local UI scope.

## Task 007 — Travel Vertical

The December 2026 owner-approved priority is a private, read-only travel MVP, not another Studio demo. Run the [master prompt](../../codex/007-december-travel-mvp.md); it defines permission preflight, ordered checkpoints, independent review diffs, final main-targeted review PR and no auto-merge/deploy. The fast path supersedes the previous ordering only; 006.3–006.5 are not cancelled.

- [007.0 — Foundation hardening and live provider boundary](../../codex/007.0-travel-foundation-live-provider.md) ([design](../design/007.0-travel-foundation-live-provider.md))
- [007.1 — Real routes, Maps MCP and places discovery](../../codex/007.1-maps-route-discovery.md) ([design](../design/007.1-maps-route-discovery.md))
- [007.2 — Durable trip state and route-aware recommendations](../../codex/007.2-trip-state-detour-ranking.md) ([design](../design/007.2-trip-state-detour-ranking.md))
- [007.3 — Mobile travel experience and Super Agent integration](../../codex/007.3-mobile-travel-companion.md) ([design](../design/007.3-mobile-travel-companion.md))
- [007.4 — Private deployment readiness and field acceptance](../../codex/007.4-private-deployment-acceptance.md) ([design](../design/007.4-private-deployment-acceptance.md))

Field readiness requires real provider, private HTTPS/login, actual phone + network/restart acceptance and safety/cost limits. Missing API keys, budget or deployment authority block corresponding live checks, not local contract development. The app is not turn-by-turn navigation or continuous background GPS tracking. After MVP, resume 006.3–006.5 and measured hardening (scoped governance locks/eligibility invalidation, normalized release components, broader canary controls, scalable routing and real remote enforcement). The work is authored, not implemented.
