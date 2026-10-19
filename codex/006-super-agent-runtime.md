# Codex Prompt 006 — Super Agent Runtime

Status: IN PROGRESS - 2026-10-19.
Companion: [design](../docs/design/006-super-agent-runtime.md).

Run this task only after RBAC, Agent Manifest/Capability Registry, evaluation foundations, and promotion policy work are complete.

Read the Super Agent and capability-registry architecture documents plus the implemented registry interfaces and existing tests.

## Goal

Implement a provider-neutral, observable Super Agent orchestration skeleton that consumes certified Capability Registry entries rather than maintaining its own hard-coded agent catalog.

## Nodes

1. request_processing
2. query_classification
3. intent_entity_extraction
4. clarification_check
5. capability_retrieval
6. planner_router
7. execution
8. evidence_aggregation
9. result_evaluation
10. post_processing

## Requirements

- structured RequestContext state
- typed node contracts
- provider interfaces for classification and planning
- consume the capability-search interface from the registry layer
- deterministic fake providers for tests
- tracing hooks around every node
- planner may choose direct response, direct MCP/tool invocation, one expert agent, or a multi-step workflow
- retries and replans are bounded
- persist only structured decisions, evidence, provenance, errors, and outcomes needed for observability
- clarification is modeled now
- HITL and ticket creation remain interfaces/hooks only
- production runtime retrieves only Production-eligible capabilities
- authorization and policy filters are respected before execution

## Tests

Cover at least:

- simple request chooses direct-tool path when an expert agent adds no value
- travel discovery chooses an expert-agent candidate
- required entity missing returns a clarification result
- candidate retrieval respects environment
- failed execution uses bounded retry/replan
- evaluator failure cannot cause infinite loops
- unavailable/unhealthy capability is excluded or falls back
- trace data identifies the stage where execution failed

## CI requirement

Run all existing tests, PostgreSQL integration tests, and migration checks. Keep `.github/workflows/ci.yml` green-compatible and do not weaken earlier Studio tests.

## Non-goals

Do not implement the full travel UI, HITL operations console, booking/payment execution, or production AWS deployment in this task.

## Learning and design prerequisite

Before implementation, harden the runtime design against the completed 005 release/binding
contracts and create its same-numbered companion design note. Read the
[learning contract](../docs/learning-documentation-contract.md) and
[runtime pattern chapter](../docs/system-design-agent-mapping/12-agentic-runtime-travel-patterns/README.md).
Explain each chosen agentic pattern, alternatives, benefit, bounded failure behavior,
actual node/adapter symbols and enforcing tests. Update the learning chapter after code;
do not implement every discussed agentic pattern merely because it appears in the table.
