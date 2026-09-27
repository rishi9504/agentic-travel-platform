# Learning Documentation Is Part of Task Completion

This is a project requirement, established in the September project discussions and
reaffirmed on 2026-09-27. Code generation must leave a design the owner can explain.

## Required for every material design decision

Document, in plain language:
1. The concrete problem and constraints, using an example from this project.
2. The pattern/mechanism and the invariant it preserves.
3. How it works, with a small request/state flow where useful.
4. Why it was selected over at least one plausible alternative.
5. Its benefit, operating cost and failure boundary.
6. Where it appears: repository-relative source links, actual symbols and test names.
7. One failure dry run and an exercise with a short answer or expected observation.
8. When a different design would become preferable; name a measurable signal.
9. Implemented/proposed/deferred status and precise guarantee scope.
10. What changed after implementation compared with the proposal.

A named pattern is insufficient. Explain the reason. Avoid labeling ordinary domain
code a saga, event-sourced system or distributed cache without those mechanisms existing.
An append-only audit trail is not proof of event sourcing; a SQL read projection is
not automatically eventually consistent; a fencing token does not cancel a remote write.

## Where each kind of explanation lives

- Architecture notes: current boundaries and target architecture clearly labeled.
- Task design: exact policy, state, data, security and concurrency decisions; implementation record.
- Learning chapters: transferable intuition, worked examples and code/test exercises.
- Architecture Decision Records (ADRs): durable choice, alternatives, consequences, status.
- Codex prompts: required implementation and verification; link the learning updates.
- Project context ledger: discussion constraints, unresolved/deferred matters and source status.

Extend existing chapters before duplicating an entire tutorial. Add a chapter for a new
concept that deserves its own walkthrough. Keep all entry indexes linked.

## Implementation workflow

Before code: inspect the task design, affected learning chapter and relevant ADRs.
Identify which assumptions are already implemented and which this task changes.
After code: replace hypothetical symbol references with real paths and symbols,
add exact test names and recorded results, explain deviations and remaining limits.
Do not copy previous test counts as new validation. Do not mark a task DONE until this
learning update is complete alongside the required functional checks.

## Review checklist

Can the owner explain one request, one crash and one rejected action without reading
the code aloud? Can they locate the transaction boundary and the test that races it?
Can they distinguish modeled cloud behavior from live enforcement? Can they explain
why a simpler alternative was insufficient, and when it would be sufficient?

## Project continuity

Before new project work, consult relevant project conversations when accessible, this
ledger, the current task index and current code. Search results are partial retrieval,
not proof that every historical message was reviewed. Record conflicts and prefer current
code for implementation facts and explicit user decisions for intent. Never silently
promote an old assistant proposal into an approved requirement.
