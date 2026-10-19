# Bounded runtime admission - superseded checkpoint record

Status: Superseded by [ADR 006: bounded release-aware runtime](006-bounded-release-aware-runtime.md).

The first local implementation used the older prompt because the companion design was
absent from that checkout. Upstream 68d225a supplied the authoritative design; the
implementation now follows its idempotency, preview, schema, lifecycle and global call
bounds. This pointer preserves the initial checkpoint link without maintaining two
conflicting ADR 006 decisions. See the canonical record and Task 006 validation.
