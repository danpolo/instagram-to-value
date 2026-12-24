# Instagram to Value — Context

Meta.ai extracts pointers from Dan's Instagram Saved posts and watched creators into private Google Drive. ITV reads the exports, resolves pointers into shared Tool/Idea Registry records, and uses public sources and a local workflow profile to evaluate them. Dan approves changes and closes trials through the dedicated ITV Telegram bot. [PLAN revision 7](docs/PLAN.md) and [ADR 0006](docs/adr/0006-pointer-first-workflow-registry.md).

## Terms

### Selected post

An Instagram post or Reel Dan saves or submits to ITV, a YouTube link he explicitly submits, or a YouTube video such a post refers to. An Instagram submission waits for Meta evidence with the same shortcode. Saved, watch and bot references to that shortcode share one post. A selected post receives one individual disposition covering all its pointers.

### Pointer

A concrete searchable tool, repository or technique, or a self-contained prompt or rule. A title can supply the pointer when the other fields are empty. An empty comment solicitation receives a recorded no-action disposition. A pointer's claims remain evidence to verify.

### Tool/Idea Registry

The local SQLite record of canonical tools, techniques and prompts/rules, their aliases, source posts, claims, counter-claims and outcomes. Version 1 merges only exact canonical repo/URL or normalized-name matches and asks in Telegram about ambiguous pairs. A listicle can link to several entities and repeats can link to one entity. Lifecycle (Untried, Tried, Adopted, Rejected) describes actual use or an explicit decision. Advisory dispositions such as compare, shortlist, no action and unresolved describe the current evaluation.

### Watched creator

An Instagram creator on the approved roster for the Meta watch task. The roster is a control file under `ITV/control/` that Dan maintains; ITV only reads Drive and queues additions or removals for him. A first-seen creator request records a candidate for backfill and never adds them to the roster. Routine watch and backfill start after first value.

### Workflow profile

One local `WORKFLOW-PROFILE.md` describing Dan's harnesses, OS/server capabilities, global rules/skills and installed tools. Fixed checks verify relevant facts and surface unknowns. A deterministic view reflects registry lifecycle. The curated outbound bundle contains only allowlisted global setup facts.

### Setup-aware evaluation

A skeptical check of public claims against primary sources, Dan's existing workflow, compatibility, overhead and credible alternatives. A no-action disposition explains the grounded reason. An unresolved disposition identifies the evidence or capacity gap.

### Passive trial

An approved, reversible change observed during ordinary work for an explicit count N of comparable real sessions, never a calendar or time window. ITV records available baseline and observed evidence, then sends a Keep/Revert check-in. Dan may also check the count and Keep or Revert early by hand. Verified Keep records Adopted. Revert restores the approved baseline and records the verified outcome.

### Gate 0

Cancelled 2026-12-22 (Muse replaced Meta.ai). It was the live Meta.ai scheduled smoke test (OP-4a) meant to fix the Drive folder layout, Doc behavior and parser rules before the poller and parser are written.

### Listicle cap

At most five new or untried entities from one post get automatic deep research. All named entities are registered and Dan picks further audits.

### First value

One real selected item yields an explicitly approved improvement, with linked source, assessment, effect, observation and verified outcome. The account handoff smoke, offline qualification set and first-value evidence answer distinct acceptance checks.
