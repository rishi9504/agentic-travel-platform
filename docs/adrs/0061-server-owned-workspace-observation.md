# ADR 006.1: Observe server-owned work through bounded, authorized workspaces

Status: implemented locally; final verification recorded in the 006.1/006.2 designs.
Date: 2026-10-26.

## Problem and constraints

A runtime submit can finish on the server while its HTTP response is lost. An
800-case evaluation continues after its browser closes. A UI that invents progress
or automatically resubmits either operation can misreport state or duplicate work.
The API also distinguishes caller-owned runtime receipts from agent-scoped evaluation
evidence. An administrator must not acquire another caller's runtime history.

## Decision and invariant

React renders server projections, never a second orchestrator. The existing
IdentityQueries boundary remounts query caches, form drafts and in-flight action
observers when identity changes. GET /workspace-permissions/me exposes the union
of existing permissions for navigation; that union is not proof of permission on
any particular agent. Each server read/mutation still checks its exact scope.

Runtime history/detail call Store.read_in_transaction under the governance lock.
Owner equality, current consume/preview authority and selected-agent permissions
are checked before shaping output. History advances a bounded owner-row scan;
revoked rows can leave a page empty while next_offset still exists. Trace events
have stable IDs/timestamps, repeat naturally and are not synthesized from absent nodes.
Raw input, private context and candidate/reasoning data are absent.

Evaluation workspace_runs applies readable_agent_ids to SQL before pagination and
reuses run_summary for hidden-data shaping. Restricted certification omits asset IDs,
counts, metrics and observation publication flags. Artifact listing omits store_key;
content retrieval checks current run and artifact classification and verifies hash/size.

useIntent keeps one cloned body/key in memory for a run submission. Recovery retries
that exact intent; a new intent explicitly gets another key. Asset writes have no
receipt contract: useAssetAction blocks another write after an uncertain response,
refreshes the affected lists and requires inspection before another intentional action.
This is bounded reconciliation, not exactly-once asset creation or durable client memory.

## Alternatives, benefits and cost

A frontend workflow engine would be cheaper to animate but could disagree with
runtime short circuits and repeated nodes. Streaming could reduce observation latency
but requires event sequencing, reconnect and authorization semantics; two-second active
polling fits the current API. Automatic new-key retries risk duplicates. Persisted raw
drafts would ease refresh but widen sensitive-data retention and identity boundaries.

The benefit is an explainable, recoverable view with one backend authority. Costs are
projection maintenance, bounded page navigation, poll requests and manual reconciliation
for receipt-less assets. Introduce streaming when measured active poll traffic or p95
observation delay exceeds the two-second target enough to justify a protocol. Add
idempotent asset receipts when observed uncertain asset writes require frequent manual
reconciliation (for example more than 1% of write attempts). Add server-side search when
ordinary asset selection regularly needs more than five pages.

## Failure drill and exercise

The runtime completes request R, but the response disappears. The browser has no ID,
so it shows submitting/uncertain without polling a fabricated resource. Retry with the
retained body/key returns R. Switch identity first: the old observer is unmounted,
its completion is ignored and the new identity cannot read R.

Exercise: an evaluation has 25 cases, one completed sample and a quality average of 1.
Can the UI call that a pass? No. It shows total/completed/failed and n=1; current policy
assessment decides eligibility. Closing the tab does not request cancellation.

## Source and verification

- apps/studio_web/src/components/IdentityQueries.tsx, useIntent.ts, AssetActions.tsx
- apps/studio_web/src/pages/Runtime.tsx: RuntimeComposer, RuntimeResult
- apps/studio_web/src/pages/EvaluationRuns.tsx: EvaluationLaunch, RunDetail, Artifact
- services/studio_api/runtime_views.py: history, detail
- services/studio_api/evaluation_api.py: workspace_runs, artifacts, run_summary
- services/studio_api/evaluator_metadata.py: metadata, validate
- services/studio_api/tests/test_runtime_workspace.py
- services/studio_api/tests/test_evaluation_workspace.py
- apps/studio_web/src/test/evaluation-workspace.test.tsx
- apps/studio_web/e2e/workspaces.spec.ts

All adapters remain LOCAL_SIMULATED. No remote cancellation, IAM enforcement,
deployment, write transport or permanent authorization guarantee is claimed.

## Repository links

- [apps/studio_web/src/components/IdentityQueries.tsx](../../apps/studio_web/src/components/IdentityQueries.tsx)
- [apps/studio_web/src/components/useIntent.ts](../../apps/studio_web/src/components/useIntent.ts)
- [apps/studio_web/src/components/AssetActions.tsx](../../apps/studio_web/src/components/AssetActions.tsx)
- [apps/studio_web/src/pages/Runtime.tsx](../../apps/studio_web/src/pages/Runtime.tsx)
- [apps/studio_web/src/pages/EvaluationRuns.tsx](../../apps/studio_web/src/pages/EvaluationRuns.tsx)
- [services/studio_api/runtime_views.py](../../services/studio_api/runtime_views.py)
- [services/studio_api/evaluation_api.py](../../services/studio_api/evaluation_api.py)
- [services/studio_api/evaluator_metadata.py](../../services/studio_api/evaluator_metadata.py)
- [services/studio_api/tests/test_runtime_workspace.py](../../services/studio_api/tests/test_runtime_workspace.py)
- [services/studio_api/tests/test_evaluation_workspace.py](../../services/studio_api/tests/test_evaluation_workspace.py)
- [apps/studio_web/src/test/evaluation-workspace.test.tsx](../../apps/studio_web/src/test/evaluation-workspace.test.tsx)
- [apps/studio_web/e2e/workspaces.spec.ts](../../apps/studio_web/e2e/workspaces.spec.ts)
