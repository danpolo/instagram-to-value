# Instagram to Value — Implementation plan, revision 7

**2026-12-14, Asia/Jerusalem.** ITV turns Saved Instagram posts into a shortlist of verified improvements to Dan's global AI workflow. Meta.ai supplies discovery pointers through Google Drive. ITV extracts and deduplicates candidate tools/techniques into a local Tool/Idea Registry, audits public evidence against Dan's workflow profile, and brings promising changes to Telegram for approval and a passive trial on real work.

Dan's live Saved audit (90 AI/tech posts in 271 saves) showed that ~90% of recent saves target global coding-agent workflows, ~1/3 are listicles, repeated tools appear alongside rebuttals (e.g., Graphify), and Meta.ai outputs a Google Doc with occasionally truncated or blank fields. Those findings and Dan's fixed decisions in charter §§10.6–10.7 govern this revision. Dan's Saved audit (private Google Doc, link kept outside the repository)

[GOALS revision 5](GOALS.md) is the acceptance contract, [ADR 0006](adr/0006-pointer-first-workflow-registry.md) records the design, [DECISIONS](DECISIONS.md) tracks runtime tuples and pilot caps, and [ROADMAP](ROADMAP.md) holds the implementation task graph.

---

## Gate 0: Meta.ai scheduled smoke test (OP-4a)

> **Cancelled 2026-12-22:** Muse replaced Meta.ai. See [DECISIONS](DECISIONS.md). The text below is kept as history.

Run this live account check **before** implementing the Drive poller and parser so ingestion is coded against real scheduled output rather than assumptions:

1. **Saved schedule test:** Run at least two scheduled executions of the Meta.ai Saved task (including overlapping/new saves, an empty/no-new-saves run, one visible gap, and a separate first-seen creator backfill request). Verify whether Meta.ai can write into target subfolders (`ITV/inbox/saved/`, `ITV/inbox/backfill/`), whether it creates a new Google Doc per run or overwrites/appends a single Doc, and what exact plain-text structure `rclone` exports (`--drive-export-formats txt`).
2. **Control-file read test:** Verify whether Meta.ai can read a roster Doc/file under `ITV/control/`.
3. **Lock parser contract:** Freeze the Drive folder layout, mutable-vs-immutable Doc handling, and parser rules based on the observed output before writing the poller.

---

## Drive intake and evidence

1. **Saved posts (hourly initially).** Meta.ai writes Saved reports to the verified Drive inbox location (`ITV/inbox/saved/` if subfolders are supported, otherwise the verified Doc/path from OP-4a). Request overlapping coverage since the last completed scan, plus a first-seen creator backfill request (`ITV/inbox/backfill/` or dedicated section) recording the creator handle and triggering post URL. Backfill requests may accumulate prior to first value without launching routine watches.
2. **Creator watchlist (roughly daily after first value).** After `OP-2` clears, Meta.ai reads the operator-maintained roster in `ITV/control/` and emits new creator posts (`ITV/inbox/watchlist/`) and bounded backfill results using overlapping windows. A first-seen backfill request alone never adds a creator to the active roster. ITV stays read-only on Drive and records pending roster additions or capacity-driven removals locally for Dan (the roster owner) to apply to `ITV/control/`.
3. **Read-only Drive poll.** Use a pinned `rclone` installation with a dedicated `drive.readonly` remote scoped to the narrowest verified folder-sharing boundary. Export native Google Docs as UTF-8 plain text (`txt`) and accept plain-text/Markdown files through the same parser. Track stable Drive document ID, path, modified time, and local content digest. Download to a bounded local temp file and promote only complete exports before parsing. Re-read mutable Docs when modified time changes, retry if a Doc mutates mid-export, and never checkpoint a failed read. ITV never writes to or deletes Meta.ai source files.
4. **Parse realistic Meta.ai output.** Split optional tabs and numbered entries containing `Link`, `Creator`, `Media Type`, `Category`, `Scope`, `Summary`, and `On-Screen Details`. Preserve multiline, truncated, and blank text, recording tab and ordinal as provenance. Normalize canonical Instagram shortcodes (case-preserved) across `/p/`, `/reel/`, and `/tv/` URLs, stripping tracking parameters and fragments and validating hostnames. Treat producer date ranges, counts, and notes as optional hints; treat explicit no-new-posts notes as heartbeats. Stage valid sibling entries even if one block is malformed; quarantine only unparseable blocks with a visible gap.
5. **Pointer-first completeness rule.** A post is actionable whenever its title, summary, or details name a searchable tool, repository, or technique, or contain a standalone prompt/rule—even if `On-Screen Details` is truncated, `Summary` is blank, or the post includes a comment CTA. Split listicles into individually named candidates and ignore unnamed slots. Classify posts whose only content is "comment for the list/link" as `comment_bait` (zero entities, zero research jobs, one reasoned disposition). Keep weak or ambiguous pointers as explicit unresolved items; allow a constrained disambiguation search for generic names, leaving them unresolved if unverified.
6. **Selected links & YouTube scope.** One dedicated ITV Telegram update consumer records manually submitted Instagram URLs as pending until the same shortcode arrives from Meta.ai. If missing, ask Dan once to save it in Instagram and report a visible gap after 24 hours; a later match resumes the same selection and sends a keyed follow-up if an initial gap notice was already sent. Every Saved post counts as user-selected. When a watched post is later saved/selected, reuse its existing evidence and entity outcomes. Acquire YouTube when Dan explicitly submits a YouTube URL, or when a saved post refers to the video (Dan, 2026-12-24, [DECISIONS](DECISIONS.md#recorded-2026-12-24-referenced-videos)), using the exact video ID and an existing qualified bounded audio/caption path (acknowledging any gap if unavailable). Cross-platform copy matching (TikTok/Shorts), ITV-side Instagram scraping, Instinct, and the GitHub mailbox are out of scope for v1.

---

## Tool/Idea Registry (pragmatic v1)

Store durable state in one local SQLite database with foreign keys and unique constraints. Reuse existing durable interfaces where they fit.

| Record | Required fields and identity |
| --- | --- |
| `drive_receipt` | Stream, Drive document ID, modified time, local content digest, observed timestamp, parse state, and gap reason. Unique by `(doc_id, content_digest)` so retries do not reprocess unchanged exports. |
| `post`, `post_evidence` | Post key `(platform, external_id)`, canonical URL, creator, first/last seen, `selected` flag, and current disposition. Evidence rows carry receipt/bot update ID, locator, extracted fields, and payload hash. |
| `entity` | Stable internal ID, type (`tool` / `technique` / `prompt_rule`), display name, canonical key (canonical host + `owner/repo` for GitHub, or scoped normalized concept key), verified homepage/repo URL if known, and lifecycle status (`Untried`, `Tried`, `Adopted`, `Rejected`, tracked separately from advisory dispositions). |
| `alias` | Exact normalized name or URL variant mapped to an `entity_id`, with original spelling and source pointer. |
| `entity_save` | Unique `(entity_id, post_id)`, mention snippet, and evidence pointer. Listicles create multiple links for one post; repeat saves append attribution to the same entity. |
| `claim` | Entity, source pointer (post snippet or dated public link), claim text, stance (`supports`, `counters`, `context`), metric/conditions, and verification state. Keep multi-tool bundle claims attached to the post/bundle rather than attributing an aggregate result to one tool. Store rebuttals (e.g., Graphify #28) alongside supporting claims without overwriting lifecycle status. |
| `audit`, `entity_event` | Dated research findings, profile facts checked, alternatives, uncertainty, disposition, and lifecycle transition log (`Untried` / `Tried` / `Adopted` / `Rejected`) with actor and reason. |
| `approval`, `trial`, `outbox` | Immutable versioned plan approval, bounded effect key, baseline and session-count trial target, trial result/decision, and unique logical delivery/work intent. |

**Pragmatic v1 deduplication & merging.** Automatic merges in v1 apply **only** to exact canonical repo/URL matches or exact normalized-name matches. Do not build autonomous fuzzy graph-merge or complex transactional redirect chains upfront; when two candidates look like an ambiguous duplicate, keep them separate and surface a quick merge confirmation prompt in Telegram. Replaying an unchanged post produces zero new research. Additional saves attach attribution and reuse prior audits unless a material counter-claim, resolved identity, stale upstream evidence, workflow-profile change, or explicit revisit triggers one re-audit.

**I9 (idempotency & reconciliation).** Commit receipts, post revisions, and outbox intents transactionally. Guard dispatch with unique delivery/execution keys. If an external Telegram send or live apply may have succeeded before local confirmation, mark it uncertain and reconcile on resume before retrying.

---

## One global workflow profile

Maintain a single local `WORKFLOW-PROFILE.md` in ITV's runtime data directory (outside the repo and Drive root) with fixed headings, owner, and `Reviewed on` dates. The SQLite registry owns lifecycle history; a deterministic refresh renders the `Tried / Adopted / Rejected` table from SQLite so the file and database cannot diverge. Defer per-repo `PROJECT-PROFILE.md` rollouts until actual repo-specific saves warrant them.

| Section | Contents |
| --- | --- |
| Harnesses | Active harnesses (`Claude Code`, `agy`, etc.), versions, supported plugin/skill paths, and permission modes. Inventory presence does not authorize model spend. |
| OS / server | OS family/architecture, resource envelope, shell, Docker/service capabilities, and compatibility constraints (coarse labels in shared exports). |
| Global rules & skills | Canonical source paths, installed rule/skill names, supported harnesses, enabled state, and owner. |
| Installed tools | Canonical names, aliases, versions, active state, and role (seeded with confirmed local tools such as `OmniRoute` and `Herdr`). |
| Tried / Adopted / Rejected | Rendered deterministically from SQLite (`entity`, lifecycle status, scope, date, short reason/outcome). Known installed tools seed as `Adopted` with provenance. |
| Constraints & evidence | Quota/privilege constraints, allowlisted fixed checks, source/date per row, and explicit unknowns. |

Scripts validate headings, schemas, and staleness (flag facts stale after 30 days or version/config drift) using strictly allowlisted, short-timeout local checks (`PATH` binaries, version flags, named services, approved global config paths). Never scan arbitrary home or project trees. Keep the full profile local; generate the curated outbound workflow bundle (`pilot data: bundle`) strictly from an explicit allowlist of harnesses, coarse OS/server capabilities, installed global tool/skill names, and constraints, verified with secret-canary checks (no secrets, private repo contents, hostnames, home paths, account/share IDs, or raw logs).

---

## Skeptical audit, listicle cap, and routing

Use deterministic scripts for Drive polling, parsing, registry lookups, public page fetching, citation checks, SQLite state, and Telegram rendering.

* **Local-first $0 analysis stack (`analysis: C`).** Start with one ITV-owned Python runner, self-hosted **SearXNG** (Docker) with a qualified free **Tavily** fallback (and direct page fetch / keyless Jina Reader fallback), and one verified zero-spend text endpoint (e.g., `gemini-3.5-flash-lite` or short-prompt Groq, plus one independent free failover such as OpenRouter `:free` within its 50 RPD cap). Enforce model allowlists, hard request/token/credit caps, and zero metered fallback. The hosted text endpoint is strictly advisory with zero local write/exec tools. Reuse narrow pinned components from `hive-assistant` only if cleanly isolated as a library; do not run ITV inside Hive's live coding loop.
* **Optional daily Gemini batch (disabled until proven).** Keep the optional daily Gemini scheduled task disabled during the local vertical slice. Enable only after proving unattended Drive handoff, exact entity-ID/version reconciliation, secret-free curated bundle export, and fallback to local routing across two successive runs plus one empty/failed run.
* **Listicle fan-out cap.** Cap automatic deep research at **5 new/untried entities per post**. For larger listicles (e.g., 10–20 tool carousels like `#58`), extract and register all named entities, deduplicate against the registry (marking already-owned or previously audited items immediately), and send a compact Telegram summary letting Dan pick which specific entities to deep-audit so a single carousel cannot burn free search/LLM quotas.
* **Skeptical audit checklist.** For each researched entity, persist dated primary evidence covering:
  1. **Identity & maintenance:** Upstream repo/official docs, maintainer, latest release/commit recency, license, archive status, and meaningful open issues/regressions.
  2. **Claims & real overhead:** Tie hyped numbers (e.g., "71.5× fewer tokens") and counter-claims to primary sources and test conditions. Check prompt/tool-schema token overhead, indexing/hook latency, compaction loss, and storage/cost. Mark unsupported claims unverified.
  3. **Workflow fit & risk:** Check harness/version support, OS compatibility (filtering out Mac-only/Cursor-only items), permissions, external data access, and overlap with `WORKFLOW-PROFILE.md`.
  4. **Alternatives & disposition:** Compare against native features, current setup, and credible alternatives. Output a sourced `shortlist`, `compare`, `defer`, or `no_action` disposition. Viral repetition carries zero evidential weight.

---

## Approval, passive trial, and check-in

* **Prepare a reviewable change.** For straightforward global rules, skills, or standard plugin installs, deterministic scripts assemble a reviewable diff or install recipe directly from verified inputs. Where local inspection or multi-step planning is genuinely needed, route to a **read-only local planner**: qualify **both** `agy` and **Claude Code** with strict read-only boundaries (verified write/command denials and canary tests—never relying on chat instructions alone) and select between them per launch using **QuotaPulse** weekly-pace and headroom routing. Record exact allowed model/effort tuples and a Dan-authorized pilot launch cap (e.g., 5–10 launches) in `DECISIONS.md` once read-only enforcement and live headroom are verified. Codex and paid API spend remain excluded unless explicitly authorized per run.
* **Telegram approval gate.** Present source links, expected benefit and alternatives, exact versioned diff/commands, target write scope, required privileges, trial criteria, stop conditions, and rollback plan via the dedicated ITV Telegram bot with `Approve`, `Decline`, and `Approve with notes`. Any note altering executable scope creates a new immutable plan version requiring fresh approval. Privileged evaluation and persistent apply keep separate approval scopes.
* **Apply once & run a passive trial on natural work.** Capture before-state and reversible backup first, then apply via deterministic steps or the owning environment agent (selected per run via Telegram for complex applies). Do **not** invent synthetic tasks or disposable sandboxes for ordinary vetted global rules, skills, or plugins—reserve strict disposable isolation only for untrusted code execution or risky system changes.
  * **Trial window (strictly session-based):** Never use calendar-day or time-based trial windows. Every trial is bounded strictly by an explicit count **N** of comparable real sessions—defaulting to a larger count (e.g., **10–15 real sessions**) for noisy/quantitative claims (e.g., token-saving plugins) and a **short session trial (e.g., 3–5 real sessions + smoke verification)** for clear, low-risk rule/skill improvements so initial value is not artificially delayed.
  * **Pragmatic telemetry:** Treat QuotaPulse account-wide pace and local session logs (where exposed) as coarse sanity checks alongside concrete qualitative criteria and explicit failure/stop conditions—do not assume clean per-skill statistical attribution from shared logs. Note overlapping changes explicitly.
* **Stop, rollback & Keep/Revert check-in.** A scope violation, startup failure, breakage, or stop threshold triggers the pre-authorized restore and verifies restored state against baseline (stopping for operator recovery approval if subsequent edits make rollback unsafe). Once the target session count is reached, send one idempotent Telegram check-in showing baseline/observations, any issues, and the restore path. Mark the entity `Tried` during observation; `Keep` records `Adopted`, `Revert` runs and verifies the restore and records `Rejected`, and silence stays pending (never auto-adopting). Before the count is reached, Dan may check the current session count and Keep or Revert by hand (approved 2026-12-22); there is still no timer.

---

## Runtime entry points, lean qualification, and release

**Runtime architecture.** The pilot runs through one bounded Saved poll-and-process CLI entry point wired into the existing scheduling path, connecting Drive intake, registry updates, profile-backed research, approved apply, trial callbacks, and replies through the single dedicated ITV Telegram consumer. Routine watching adds a separate bounded Watch entry point reusing those same services. Merge the reviewed offline implementation to `main` before starting the authorized live pilot so live runs execute a pinned `main` revision.

**Offline qualification fixture.** Use a frozen 15-post offline fixture drawn directly from Dan's Saved audit (private Google Doc, link kept outside the repository) (`#1`, `#2`, `#3`, `#5`, `#6`, `#14`, `#18`, `#21`, `#22`, `#28`, `#29`, `#47`, `#48`, `#54`, `#55`) against offline Drive/search/LLM doubles and a fixed workflow profile:

* **What it must prove:** Listicle splitting and fan-out cap behavior (`#3`, `#18`, `#21`, `#47`), `comment_bait` handling with zero research jobs (`#2`), truncated/blank-detail pointer retention (`#1`, `#22`), already-owned filtering (`Herdr` in `#18`, `OmniRoute` in `#21`), repeated-entity linking + rebuttal preservation without overwriting status (`Graphify` across `#28`, `#29`, `#47`, `#48`, `#54`, `#55`), replay/restart idempotency (zero duplicate jobs), secret-canary compliance on outbound payloads, and grounded primary citations on strong candidates (`#1`, `#5`, `#6`, `#14`).
* **Anti-overfitting rule:** Validate core behaviors (correct entity extraction, exact-key dedupe, claim stances, no hallucinated savings, no duplicate replay effects) rather than requiring brittle forward/reverse graph isomorphism on ambiguous aliases.

### Release gates

1. **OP-4a (Pre-parser gate):** Live scheduled Meta.ai Saved + control-file smoke test confirms real Drive export format, folder behavior, visible gaps, and separate first-seen creator requests before parser coding.
2. **Offline vertical slice & merge:** 15-post fixture, approval/scope/version checks, rollback checks, restart replay, and read-only boundary tests for both `agy` and `Claude Code` pass locally, and the reviewed implementation is merged to a pinned `main` revision.
3. **OP-4b & OP-3:** Confirm steady-state scheduled Drive polling on pinned `main` and sign off a sample of live dispositions via the single ITV Telegram bot consumer.
4. **OP-2 (First value — unlocks watchlist):** Complete one real, approved, beneficial workflow improvement through a verified short session-based trial (e.g., 3–5 real sessions for clear rule/skill changes; larger session counts remain available for quantitative claims).
5. **Watchlist smoke & rollout:** Run a controlled creator-watch smoke test exercising Meta.ai watch output against the shared read-only parser (independent of the routine watch worker) before enabling the routine Watch entry point. Keep per-proposal approval scopes in digests, 20-resolved-item creator probation with capacity-only eviction, operator-applied roster updates from ITV's pending add/remove queue, and bounded retention of raw exports.