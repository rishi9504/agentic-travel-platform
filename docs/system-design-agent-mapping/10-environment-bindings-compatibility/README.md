# Decision 10 — Keep Logical Contracts Stable, Bind Them Per Environment

**Status:** environment binding and platform compatibility control-plane implemented in [005.1](../../design/005.1-environment-bindings-platform-compatibility.md).

## Why the same agent can behave differently

A manifest calls ticket.create:v2. In development it creates a sandbox ticket; in production
it creates a real ticket. Replacing the endpoint changes behavior even when the prompt
and source code are identical. Certification must explain what dependency graph was tested.

Use **indirection through versioned bindings**. A logical dependency describes the contract;
an environment binding supplies endpoint reference, identity, allowed operations and data
scope. This is a form of dependency injection at deployment time, with explicit governance.

**Benefits:** portable artifacts, isolated credentials, and auditable environment differences.
**Costs:** another versioned configuration layer, resolution failures and potential drift.
Hard-coded URLs are simpler for a disposable prototype but couple behavior and deployments.

## The retrieval team's concern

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

## Main, tags and the builder deployment

Suppose main contains Studio schema v2 authoring, but builders run Studio release S1 and
runtime R1, which supports only v1. Main's new code need not reach them. Explicitly pin
independent image digests and enabled capabilities per environment.

Use **expand–migrate–contract** for compatibility: deploy a reader that supports v1 and v2,
then enable the producer of v2, and retire v1 only after consumers/data migrate.
Tags provide names; digests identify bytes. A feature flag controls availability but does
not fix an incompatible database migration or grant isolation to a production credential.

## Dry run and code exercise

Change a binding's allowed operations from search to search+delete. What remains reusable?
The immutable agent remains identical; the previous permission-context assertion is stale.
New review/certification context is needed under the configured rule.

Read [manifest.py](../../../services/studio_api/manifest.py) and
[registry.py](../../../services/studio_api/registry.py). Locate logical dependency handling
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
[test_bindings.py](../../../services/studio_api/tests/test_bindings.py).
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

See the [implementation and validation record](../../design/005.1-environment-bindings-platform-compatibility.md#post-implementation-record)
for results, API/Studio flows, migration recovery and explicitly deferred adapters.

## Evolution and interview question

Use an external configuration or secret system when operations need it, retaining immutable
reference identities. Ask: "Which component chooses the endpoint, which authorizes the
operation, and which stores the secret?" Three separate answers make the boundary clear.


## Observed local closure - 2026-10-09

Full PostgreSQL regression: 197 passed without skips; final populated migration, contract,
production assurance and metric additions passed 10 focused checks. Full SQLite regression:
174 passed with 23 PostgreSQL-only skips; final additions passed 7 focused checks. All 19
frontend tests, typecheck/build, migration drift/round-trip/populated recovery, Compose and
diff checks passed. These counts describe the actual runs; the full regression collected
before five additional checks, which were subsequently covered by the focused commands.
This completes the control-plane task; 005.2 release execution is next. Remote enforcement
and deployment remain explicitly deferred.
