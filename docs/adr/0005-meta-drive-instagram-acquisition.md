# Acquire Instagram evidence through Meta.ai and private Drive

**Status** — Accepted transport decision, 2026-12-14. Supersedes [ADR 0003](0003-credentialless-instagram-acquisition.md).

Dan selected native Meta.ai acquisition in charter §10.6. The initial hourly Saved task writes reports into the private Drive inbox and emits separate first-seen creator requests. The creator-watch task reads the approved roster, reports new posts and supplies bounded backfill. Routine watch and backfill start after first value.

ITV reads the inbox through pinned rclone with a dedicated read-only Drive scope. Meta.ai owns Instagram access and extraction. ITV holds no Instagram credentials or sessions. Any future authorized Drive publication requires a separately scoped writer.

[ADR 0006](0006-pointer-first-workflow-registry.md) and [PLAN revision 7](../PLAN.md) define the Google Doc text contract, downstream processing and account qualification. Dan approved PLAN revision 7 for implementation in charter §10.8 (2026-12-15).
