# SuperAgentStudio Documentation and Learning Map

This project is both an application and a system-design learning exercise. Follow one
decision from its problem, through alternatives, into code and an adversarial test.

## Choose a reading path

| Need | Start here |
|---|---|
| Learn the architecture in order | [System design chapters](system-design-agent-mapping/README.md) |
| Read a continuous explanation | [System design guide](system-design-agent-mapping/agent-platform-system-design-guide.md) |
| Understand current component boundaries | [Architecture overview](architecture/00-system-overview.md) |
| Implement a task | [Codex task index](../codex/README.md), then its paired [design note](design/README.md) |
| Understand why a choice was made | [Architecture Decision Records](adrs/README.md) |
| Recover project discussion context | [Discussion and decision ledger](project-context.md) |
| Review whether learning documentation is complete | [Documentation contract](learning-documentation-contract.md) |

## Status vocabulary

- **Implemented:** inspect linked code and tests; read the validation record for what was actually run.
- **Ready for implementation:** an executable design/prompt exists; the behavior is not yet built.
- **Proposed:** a discussion option that needs further design or validation.
- **Deferred:** deliberately outside the current checkpoint.

At the documentation review baseline `dd0a0da`, Tasks 001–004.3 are recorded implemented;
005/005.1/005.2 have prompts; runtime 006 and travel 007 remain planned.
Future implementers must update this paragraph and chapter status labels when behavior changes.
Do not infer deployment or a live provider integration from a deterministic local test.

## Study alongside implementation

Before running 005, read chapters 3, 5, 8 and 9. Before 005.1, read 10 and the platform
compatibility design. Before 005.2, read 11 and its migration/rollback design.
After each implementation, open the named domain function and one test, predict a failure,
then run the focused existing test. Record what the actual implementation changed.
