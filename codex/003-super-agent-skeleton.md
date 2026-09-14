# Codex Prompt 003 — Super Agent Skeleton

Read `docs/architecture/02-super-agent.md` and implement a provider-neutral orchestration skeleton.

Nodes:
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

Requirements:
- structured request context
- typed node contracts
- provider interfaces for classification and planning
- capability registry interface
- deterministic fake implementations for tests
- tracing hooks around every node
- planner can choose direct response, direct tool, one agent, or multi-step workflow
- bounded retry and replan
- persist structured decisions and evidence, not hidden chain-of-thought
- clarification modeled now; HITL and ticket creation remain hooks only

Tests should cover direct tool routing, expert-agent routing, clarification for missing data, bounded replanning, and protection against infinite loops.
