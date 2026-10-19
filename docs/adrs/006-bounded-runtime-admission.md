# Bounded runtime composition with exact release admission

Date: 2026-10-19. Status: Implemented local skeleton; regression closure in progress.

## Problem and decision

A runtime must not invoke a stale certified artifact simply because a planner retrieved
it earlier. Reuse CapabilitySearch for bounded discovery, then RuntimeAuthority for
current primary/candidate selection and deterministic authorization. Pin exact release,
version and binding fingerprint in Invocation. Admit before and after provider work;
revalidate every accepted evidence snapshot again before returning a response. Never
hold governance or row locks while invoking providers. Only read-only search contexts
are admitted by this local fake skeleton.

Use ten explicit typed/traced nodes and injectable providers. Two plans, at most three
sequential steps, two attempts per step and two evaluations bound work at twelve calls.
Clarification and human-required outcomes stop execution. No human or ticket hook is
called, and no booking/payment operation runs. Persist structured decisions/provenance
and safe stage outcomes, not private reasoning or raw conversation/provider content.

## Alternatives and consequences

A hard-coded catalog drifts from registry authority; trusting a planner ID skips policy.
A free-running agent loop lacks a defensible failure budget. Holding SQL locks during
network work blocks revocation without stopping the remote side effect. The selected
mechanism costs repeated SQL admission checks and global mutex contention. Measure
p95 admission wait, missed retrieval candidates, routing quality and interrupted RUNNING
requests before sharding, adding semantic retrieval or adopting a durable graph engine.

## Failure exercise and evidence

Accept a read, pause the release while evaluation fails, then replan. Expected: final
snapshot checks remove stale evidence and return FAILED, even after deadline exhaustion.
The provider deadline is cooperative; final deterministic safety checks can extend wall
time. Database admission cannot cancel remote work; real adapters need destination IAM,
revocation, quotas and idempotency before enabling writes. A process crash leaves RUNNING
and trace history; no runtime replay is implemented.

Code: [super_agent.py](../../services/studio_api/super_agent.py),
[runtime_authority.py](../../services/studio_api/runtime_authority.py),
[runtime_contracts.py](../../services/studio_api/runtime_contracts.py).
Tests: `test_replan_or_deadline_cannot_return_obsolete_evidence`,
`test_postgres_pause_commits_while_provider_is_inflight`,
`test_untrusted_planner_cannot_invent_targets_or_operations`, and
`test_runtime_api_permissions_privacy_and_strict_input` in
[test_super_agent.py](../../services/studio_api/tests/test_super_agent.py).

See [implementation and validation](../design/006-super-agent-runtime.md) and
[pattern walkthrough](../system-design-agent-mapping/12-agentic-runtime-travel-patterns/README.md).
