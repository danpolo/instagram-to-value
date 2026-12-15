# Use Saved posts as pointers to a global workflow registry

**Status** — Design selected by Dan on 2026-12-14. Amended for PLAN revision 7 and approved for implementation on 2026-12-15 (charter §10.8). Supersedes the intake contract, analysis setup, cross-platform routing and qualification portions of [ADR 0005](0005-meta-drive-instagram-acquisition.md). ADR 0005 retains Meta.ai and private Drive as the Instagram acquisition boundary. [ADR 0002](0002-project-owned-itv-profiles.md) is deferred for any future project-profile work.

## Context

Dan's Meta.ai audit found 90 AI/tech posts in 271 saves. The Google Doc report frequently truncated visual details, listed multiple tools in a single post and repeated the same tools across reports, including both promises and a rebuttal for Graphify. Installed tools also appeared in the recommendations. Saved audit (private Google Doc, link kept outside the repository)

## Decision

- Use private read-only Google Doc text export or Markdown. Completeness is a searchable pointer or standalone prompt/rule. Empty comment-bait receives an explicit no-action result. Document and post identities, content hashes and SQLite transactions support replay and corrections.
- Split listicles and merge aliases, repeated saves and counter-claims into a canonical local Tool/Idea Registry. Automatic merges are limited to exact canonical repo/URL or normalized-name matches; ambiguous pairs stay separate and Dan confirms a merge in Telegram. No fuzzy graph merge or redirect chains in v1. At most five new or untried entities per post get automatic deep research. Preserve source attribution and distinguish lifecycle from analysis. One local workflow profile and deterministic checks supply setup facts. Share the explicitly curated secret-free summary only.
- Run zero-spend local research first using skeptical checks of public GitHub and documentation evidence. Keep daily Gemini disabled pending its demonstrated handoff. Prepare simple executable diffs/recipes locally. The optional read-only planner is qualified for both agy and Claude Code and chosen per launch by QuotaPulse, only after effective permission proof.
- Require exact-plan Telegram approval, scoped ownership and verified rollback for live changes under [ADR 0001](0001-live-mutation-approval-boundary.md) and [ADR 0004](0004-delegated-integration-ownership.md). Observe vetted workflow changes over a set number of real sessions, never a time window, and ask Keep/Revert. Strict isolation applies to untrusted code execution and risky changes.
- Qualify with 15 real posts and focused deterministic regressions. A live scheduled Meta.ai smoke test (Gate 0, OP-4a) fixes the Drive layout and parser contract before the poller and parser are written. The creator roster is a control file under `ITV/control/` that Dan maintains. Account-backed Drive readiness and verified first value are separate live checks. YouTube intake starts from a link Dan submits.

## Consequences

A truncated description can lead to useful research. A vague identity or unsupported claim remains provisional. Repetition provides provenance while new evidence can reopen the shared assessment. A trial stays open until natural work supplies its session count, so a quiet period delays the check-in. [PLAN revision 7](../PLAN.md) specifies the schema, checks and release gates.
