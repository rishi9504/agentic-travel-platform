# SuperAgentStudio Documentation and Learning Map

This project is both an application and a system-design learning exercise. Follow one
decision from its problem, through alternatives, into code and an adversarial test.

**Single-page reading edition:** [Complete architecture and design handbook through 005.1](handbook-through-005.1.md). Read the narrative, then all checkpoint architecture/design/decision/learning sources without leaving the page. The edition is pinned to the 005.1 implementation; current status is separate below.

## Choose a reading path

| Need | Start here |
|---|---|
| Learn the architecture in order | [System design chapters](system-design-agent-mapping/README.md) |
| Read a continuous explanation | [System design guide](system-design-agent-mapping/agent-platform-system-design-guide.md) |
| Understand current component boundaries | [Architecture overview](architecture/00-system-overview.md) |
| Understand the UI overhaul and current gaps | [Single-page plan](design/006-ui-overhaul-plan.md) and [API coverage](frontend-api-coverage.md) |
| Implement a task | [Codex task index](../codex/README.md), then its paired [design note](design/README.md) |
| Understand why a choice was made | [Architecture Decision Records](adrs/README.md) |
| Recover project discussion context | [Discussion and decision ledger](project-context.md) |
| Review whether learning documentation is complete | [Documentation contract](learning-documentation-contract.md) |

## Status vocabulary

- **Implemented:** inspect linked code and tests; read the validation record for what was actually run.
- **Ready for implementation:** an executable design/prompt exists; the behavior is not yet built.
- **Proposed:** a discussion option that needs further design or validation.
- **Deferred:** deliberately outside the current checkpoint.

As of the 2026-10-19 implementation review, Tasks 001–005.1 are implemented within their documented local/control-plane boundaries. Task 005.2 also has a completed local release/rollout slice; runtime 006 has an implemented local bounded slice with completed local/CI verification; travel 007 remains planned. See the [current task index](../codex/README.md) and implementation records for exact scope and validation. The through-005.1 handbook intentionally excludes the later release/runtime slices.
Do not infer deployment or a live provider integration from a deterministic local test.

## Study alongside implementation

Before running 005, read chapters 3, 5, 8 and 9. Before 005.1, read 10 and the platform
compatibility design. Before 005.2, read 11 and its migration/rollback design.
After each implementation, open the named domain function and one test, predict a failure,
then run the focused existing test. Record what the actual implementation changed.


## UI planning checkpoint — 2026-10-25

The backend through 006 remains implemented locally; browser coverage is incomplete.
The [overhaul plan](design/006-ui-overhaul-plan.md) and paired 006.1–006.5 prompts/designs
include completed 006.1/006.2 workspaces. Continue with 006.3 before travel 007. Portable export/preview/confirm is a new
full-stack feature in 006.5, including separate portable identity and local database IDs.
This planning update does not implement those features or claim new application test results.
