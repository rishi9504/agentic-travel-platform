# Design Reviewer Pack

This folder is a code-free, sanitized architecture reference for reviewing design
proposals and Request for Discussion/Design (RFD) documents.

It is intended to be shared with an approved work assistant only when organizational
policy permits external personal design material. It contains no employer source
code, customer data, credentials, internal URLs or confidential implementation
details. Do not add any of those materials here.

## Files

- [Design Reviewer Pack v1](design-reviewer-pack-v1.md) — self-contained system
  context, diagrams, invariants, decisions, trade-offs, failure model, scale
  evolution and current open findings.
- [Work Assistant Review Prompt](work-assistant-review-prompt.md) — reusable
  instruction for applying the reference architecture to an internal RFD without
  assuming the two systems have identical constraints.

## Status

Version 1 describes the platform through Task 004 and the proposed Task 004.1
hardening design. Task 004 is **conditionally accepted**: its main architectural
boundaries are correct, but the pack records concurrency, authorization, durable-job,
large-dataset and provider-throttling work that Task 004.1 must finish before Task 005
relies on the evidence as a promotion input.

After hardening, update the findings section and tag the repository as
`design-review-v1` before treating this as a stable external reference snapshot.

## Sharing boundary

Information may flow from this personal reference pack into an approved company
environment. Company code, designs, data, incidents and proprietary constraints must
not flow back into this repository or a personal assistant.
