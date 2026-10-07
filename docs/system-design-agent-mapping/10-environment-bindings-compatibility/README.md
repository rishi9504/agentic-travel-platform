# Decision 10 — Keep Logical Contracts Stable, Bind Them Per Environment

**Status:** logical manifest references implemented; physical binding and platform
compatibility models are planned in [005.1](../../design/005.1-environment-bindings-platform-compatibility.md).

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
After 005.1, link resolver/compatibility symbols and tests for changed binding scope and
old/new schema combinations here.

## Evolution and interview question

Use an external configuration or secret system when operations need it, retaining immutable
reference identities. Ask: "Which component chooses the endpoint, which authorizes the
operation, and which stores the secret?" Three separate answers make the boundary clear.
