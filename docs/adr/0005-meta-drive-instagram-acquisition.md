# Acquire Instagram evidence through Meta.ai and private Drive

**Status:** Accepted transport decision, 2026-12-14. Supersedes [ADR 0003](0003-credentialless-instagram-acquisition.md).

**Revision 6 update** — [ADR 0006](0006-pointer-first-workflow-registry.md) supersedes the contract, setup and qualification details below. Meta.ai and private Drive remain the Instagram acquisition boundary.

Dan selected native Meta.ai acquisition in charter §10.6 (`d-20261214T074239Z-aa92`). [PLAN revision 5](../PLAN.md) defines implementation and qualification. Charter §1.3a requires Dan's plan approval before implementation. Analysis routing, pilot data scope and the read-only planning pilot are [open](../DECISIONS.md).

## Decision

- Meta.ai owns Instagram extraction. Start with the hourly Saved task, which emits Saved batches and separate requests for first-seen creator backfill. The second task reads the approved creator roster and emits new posts and bounded backfill results. General watch and backfill processing follows first value. ITV holds no Instagram credentials or sessions and makes no Instagram collection requests.
- The private Drive inbox at `ITV/inbox/{saved,backfill,watchlist}/` contains immutable, versioned, sealed batches. Complete empty runs are heartbeats. Partial and blocked runs record gaps. Corrections append new evidence. Prefer UTF-8 JSON Lines and allow a Google Doc plain-text export only after proving the same framing on Dan's account. Keep the roster in `ITV/control/`.
- ITV lists and stages the inbox through pinned rclone and a folder-scoped `drive.readonly` remote. It checks remote identity, size, digest, schema, count and seal. A transactional SQLite receipt ties the canonical item and evidence revision to each new job or delivery. Failed polls and incomplete evidence remain visible and ineligible for executable planning. Any later authorized Drive publication uses a separate scoped writer.
- The dedicated ITV bot remains the human channel. Bot-submitted Instagram links wait for matching Meta evidence by canonical ID. Saved and watched evidence shares item identity. Keep YouTube on the qualified server route and require Dan's confirmation before replacing a selected item with a cross-platform copy. A fallback creator profile requires separate verification after Instagram backfill failure and a qualified route.
- Drive and other external content are untrusted evidence. The full server profile and approval ledger stay local. Only a qualified, QuotaPulse-admitted local read-only agy or Claude Code drafts or revises executable plans for shortlisted items. [ADR 0001](0001-live-mutation-approval-boundary.md) governs approval and [ADR 0004](0004-delegated-integration-ownership.md) governs execution.

## Evidence required before live reliance

Keep the whole-corpus validation intent of ADR 0003. Use the applicable existing Dan-supplied corpus or representative Saved items he supplies. Report each case with evidence and require complete coverage of required cases, including annotated material code, UI, diagrams and confusable copies. A required failure leaves the route unqualified. The qualification target is the native Meta/Drive handoff. The earlier anonymous downloader gate and GitHub mailbox tasks are parked.

The intended account must demonstrate both tasks, repeated runs, multiple saves, a complete empty run, a visible failure or gap, roster readability, cadence and timestamps, and an on-screen code or diagram case. Use a controlled roster to qualify the watch task before first value. Capture exact export framing and read-only ingestion. [AC-19, AC-20 and OP-4](../GOALS.md) distinguish offline behavior from account acceptance.
