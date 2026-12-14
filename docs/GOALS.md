# Goals: Instagram to Value, revision 4

Format: 2
Contract revision: 4
Source state: GOALS revision 3 and Dan's 2026-12-14 transport decision (charter §10.6, `d-20261214T074239Z-aa92`), specified in [PLAN revision 5](PLAN.md) and [ADR 0005](adr/0005-meta-drive-instagram-acquisition.md). Implementation approval is pending under charter §1.3a. The three [pilot decisions](DECISIONS.md) remain open.


## Purpose


Instagram to Value turns Instagram reels/posts, YouTube videos and discovered ideas into evaluated, verified improvements to Dan's projects, tools and AI-agent workflows. Dan uses the dedicated ITV Telegram bot, Meta.ai supplies Instagram evidence through Drive, and ITV handles YouTube audio, evidence validation, analysis routing, local context, state and approved execution.


## Users


- Dan: saves Instagram reels/posts or submits Instagram and YouTube links, reviews individual replies and digests, confirms fallback profiles and exact cross-platform matches, and decides on scoped privileges and integration plans through the dedicated ITV Telegram bot.
- Meta.ai (producer): Dan's native Saved and creator-watchlist tasks produce Instagram evidence in a private Drive inbox. The account must demonstrate the scheduled handoff before ITV relies on it.
- Project and environment agents: delegated implementers on the server that verify and apply only authorized changes within their own scope.


## Goals


### G3: Current, bounded server-status profile and setup-aware grounding
- Outcome: a secret-free, timestamped description of local-only server and project state grounds ITV's setup-aware evaluation.
- Rationale: local capabilities and project setup need fresh, directly sourced evidence.
- Baseline: server-report.local.md DATA-002 (2026-10-08), one manual snapshot that is now stale.
- Target: a deterministic refresh with zero model calls covers hardware, OS, services, Docker, agent CLIs and versions, QuotaPulse pace, installed skills, and relevant local-only project facts. It stays within discovery roots and flags stale or missing sections. ITV retains the full profile locally and combines it with targeted read-only checks. An approved hosted batch may receive only its explicitly allowlisted, redacted evidence.
- Verified by: AC-3, AC-14, AC-15, AC-18, OP-2, OP-3
- Constraints: INV-3, INV-8, INV-9
- Depends on: none


### G2: Every selected item is resolved
- Outcome: every Saved or bot-submitted Instagram reel/post and supported YouTube submission receives an explicit setup-aware disposition.
- Rationale: selection deserves a grounded answer even when no change is warranted.
- Baseline: the 2026-12-09 bridge tests established historical capability only. The Meta/Drive account handoff and current route qualification are pending.
- Target: Meta supplies Instagram evidence through Drive. Bot-submitted Instagram IDs wait for matching evidence, with a prompt to save when missing, a bounded wait and an explicit gap when unresolved. ITV acquires YouTube audio on the server and uses exact-ID captions or qualified local ASR. Dan confirms any proposed cross-platform copy before use. Saved and bot evidence merge into one logical item and one individual disposition via the dedicated ITV bot. X support requires a future capability test.
- Verified by: AC-2, AC-3, AC-4, AC-17, AC-19, AC-20, OP-2, OP-3, OP-4
- Constraints: INV-2, INV-4, INV-9
- Depends on: G3


### G4: Safely deliver a verified real improvement
- Outcome: Dan can approve a bounded plan through the dedicated ITV Telegram bot and have the right project or global agent carry it out, verify it, and report the outcome.
- Rationale: recommendations create value only when applied safely, verified against real baselines, and reversible on failure.
- Baseline: not_applicable (new vertical slice).
- Target: the first vertical slice produces at least one genuinely beneficial, explicitly approved and verified live change from a real item. Every persistent change requires explicit approval of its bounded plan through the dedicated ITV bot and enforcement by the server-side ledger. Material deviations require renewed approval. Untrusted tools run only in disposable isolation on the server before an approved install.
- Verified by: AC-4, AC-5, AC-6, AC-7, AC-13, OP-2
- Constraints: INV-3, INV-5, INV-9
- Depends on: G2, G3


### G5: Scheduled watched-creator coverage from Meta.ai
- Outcome: watched creators yield additional evaluated ideas with long-term deduplication and verified fallback sources after Instagram backfill fails.
- Rationale: Meta handles native Instagram discovery and the server owns durable state, pacing, deduplication and YouTube Shorts audio.
- Baseline: not_applicable (post-first-value scheduled watchlist).
- Target: after first value, Meta runs the approved creator roster roughly daily and services bounded backfill requests. ITV merges discoveries with Saved and bot submissions, records failures and resource deferrals, and preserves independent approval scopes in bot digests. After Instagram backfill fails, ITV presents proposed creator profiles and waits for Dan's verification before fallback acquisition. For verified YouTube Shorts profiles use the qualified server route. Defer TikTok until a route is qualified. Watched items may yield zero actions.
- Verified by: AC-8, AC-9, AC-10, AC-16, AC-17, AC-20, OP-4
- Constraints: INV-2, INV-6
- Depends on: G2, G3, G6


### G6: Resource-efficient, recoverable operation and durable intake state
- Outcome: Drive intake, scheduled work and delegated execution respect limits and recover without duplicate effects.
- Rationale: ITV owns durable intake and execution state while sharing server resources and included subscription quota.
- Baseline: itv/quota.py (04-quota-adapter, accepted 2026-10-09).
- Target: a scoped read-only rclone poller stages immutable Drive batches. SQLite records file and evidence identity, canonical items, retries, job and delivery keys atomically. Prioritize approved plans and manual items, preserve reserves and defer optional costly work on stale or unavailable telemetry. Record gaps, overdue retries and ambiguous effects for recovery. Preserve the 20-resolved-item probation rule.
- Verified by: AC-9, AC-10, AC-11, AC-12, AC-16, AC-19, OP-4
- Constraints: INV-6, INV-7, INV-9
- Depends on: none


## Final product


Dan saves Instagram reels/posts in Instagram. Meta.ai starts with an hourly Saved task, writes immutable Saved batches and emits separate first-seen creator backfill requests. A second task supplies creator-watchlist discoveries and bounded backfill after first value. ITV reads the private Drive inbox with a pinned rclone installation and a folder-scoped read-only remote. Complete empty runs are explicit heartbeats. Partial, blocked, missing and invalid batches remain visible as gaps.

The dedicated ITV Telegram bot accepts Instagram and YouTube links through one incoming-update consumer. Instagram links wait for canonical-ID matches with Meta evidence. A later Save promotes an existing watched item to the same selected item and reuses its evidence. The server uses bounded `yt-dlp` audio, exact-ID captions and qualified local ASR for YouTube. A proposed cross-platform copy requires Dan's separate same-content confirmation.

ITV checks completeness of the evidence and grounds dispositions in local profiles and targeted checks. The analysis route requires a recorded choice. The Gemini stage also requires the pilot data decision before any export. Any hosted research or advisory route receives an allowlisted, redacted payload. Only qualified, QuotaPulse-admitted local read-only agy or Claude Code can draft or revise executable plans for shortlisted items. Only Dan's explicit approval recorded in ITV's ledger authorizes delegated live changes. ITV uses disposable isolation for trials, verifies or rolls back authorized work, and delivers individual replies and watchlist digests through the bot.

### S-1: A selected item yields a beneficial approved change
- Goals: G2, G3, G4
- Kind: normal
- Given: an accessible Saved or bot-submitted Instagram post, or a supported YouTube video, that would improve the current setup
- When: Meta/Drive or the qualified YouTube route supplies complete evidence, Dan confirms any proposed substitution, a qualified local planner drafts the bounded plan, and Dan approves it through the dedicated ITV Telegram bot
- Then: ITV records the scoped approval, the correct project or global agent executes the approved plan, and ITV reports a verified outcome
- Criteria: AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-14, AC-15, AC-17, AC-19, AC-20
- Operator checks: OP-2, OP-4


### S-2: A selected item warrants no action
- Goals: G2, G3
- Kind: boundary
- Given: a selected item that is already implemented, unsuitable, unsupported, or inferior on this server
- When: ITV evaluates it against the server-status profile and targeted read-only checks
- Then: Dan receives a concrete, evidence-backed no-action resolution
- Criteria: AC-2, AC-3, AC-15
- Operator checks: OP-3


### S-4: Scheduled Instagram discovery and verified creator backfill fallback
- Goals: G3, G5, G6
- Kind: normal
- Given: an approved creator roster with new items, and a failed Instagram creator backfill with candidate fallback profiles
- When: the post-first-value watch task publishes batches and ITV offers candidate fallback profiles through the dedicated bot
- Then: ITV deduplicates new items, records coverage and deferrals, allows fallback acquisition only for a Dan-verified profile with a qualified route, and digests worthwhile findings with independent per-proposal approval scopes
- Criteria: AC-8, AC-9, AC-10, AC-11, AC-16, AC-17, AC-20
- Operator checks: OP-4


### S-5: Approval is declined, input attempts to authorize work, or a plan materially changes
- Goals: G4
- Kind: error
- Given: a privileged step, a proposed persistent change, or untrusted Drive or analysis evidence requesting a live mutation
- When: Dan declines or adds notes, the plan changes materially, or evidence attempts to impersonate Dan's approval
- Then: protected access and live mutations remain blocked until the correct separate Telegram approval exists in the server ledger
- Criteria: AC-5, AC-6, AC-7, AC-13, AC-19
- Operator checks: none


### S-6: Watchlist at capacity while creators are still on probation
- Goals: G5, G6
- Kind: boundary
- Given: all watched creators are below 20 resolved items and operational budgets are full
- When: a new creator is registered
- Then: the creator is recorded as pending, backfill is deferred, and no probation-protected creator is evicted or budget exceeded
- Criteria: AC-10, AC-11, AC-16
- Operator checks: none


### S-7: A Drive poll, job, or delegated integration is interrupted
- Goals: G4, G6
- Kind: error
- Given: a restart during batch staging, transaction, delivery or authorized work, or a repeated batch or failed agent
- When: the poller or workflow resumes or retries
- Then: file receipts, canonical state and approvals survive, ambiguous effects are reconciled before replay, and recovery or failure is reported without duplicate replies or effects
- Criteria: AC-7, AC-9, AC-12, AC-19
- Operator checks: none


### S-8: The server-status profile is stale or incomplete
- Goals: G3, G2
- Kind: boundary
- Given: a local-only profile section is older than its staleness bound, or a relevant local project lacks PROJECT-PROFILE.md
- When: ITV evaluates a selected or watched item
- Then: the gap is flagged, a deterministic refresh or targeted read-only check runs, and no plan states a fact the profile does not support
- Criteria: AC-3, AC-15, AC-18
- Operator checks: none


### S-9: Quota reserve is low when an approved plan is due
- Goals: G4, G6
- Kind: boundary
- Given: an approved plan and optional background work while QuotaPulse shows a protected reserve or stale telemetry
- When: the scheduler picks work
- Then: the approved plan is prioritized within limits, optional work defers, and nothing overspends the reserve
- Criteria: AC-11
- Operator checks: none


### S-10: Acquisition data is late, partial, invalid or incomplete
- Goals: G2, G5, G6
- Kind: error
- Given: a missing heartbeat, partial or unsealed Drive batch, invalid schema, incomplete visual coverage, or unavailable exact-ID YouTube evidence
- When: ITV polls or evaluates the item
- Then: it preserves the gap and provenance, retries within bounds or reports the explicit failure, and keeps incomplete items out of the executable shortlist
- Criteria: AC-12, AC-19, AC-20
- Operator checks: OP-4


## Acceptance criteria


### AC-2: Selected items have explicit dispositions
- Goals: G2
- Scenarios: S-1, S-2
- Given: selected items that are beneficial, duplicate, unsuitable, or low-evidence, including the same Instagram ID across Saved, watch and bot input
- When: each is evaluated
- Then: each receives a bounded plan, an evidence-backed no-action, or a transparent failure
- Oracle: zero silently abandoned selected items, with exactly one individual disposition per logical selected item
- Layer: e2e
- Evidence: test
- Fixtures: anonymized transcripts, research payloads, and profile snapshots
- Environment: isolated test runner
- Data: recorded items and setup snapshots


### AC-3: Profile-grounded claims support resolutions
- Goals: G2, G3
- Scenarios: S-1, S-2, S-8
- Given: profile fixtures with matching, conflicting, stale, and absent tools and capabilities
- When: an item is evaluated
- Then: the disposition separates current facts from uncertainties and cites profile or live-check evidence rather than a generic summary
- Oracle: every factual setup claim is supported by the fixture; stale or missing facts are marked uncertain rather than fabricated
- Layer: integration
- Evidence: test
- Fixtures: synthetic server-status profiles, project profiles, and evidence links
- Environment: no live credentials or network
- Data: deterministic test inventory


### AC-4: Measured advantages are demonstrated; qualitative reasoning is retained
- Goals: G2, G4
- Scenarios: S-1
- Given: plans with numeric positive, numeric negative, and non-numeric claimed benefits
- When: the plan's verification step runs before and after execution
- Then: a numeric claim without a recorded baseline and a positive verified result is reported as unproven and not as an improvement; qualitative cases keep reasons rather than invented metrics
- Oracle: zero unsupported measured improvements reported as achieved and zero invented numeric benchmarks in qualitative cases
- Layer: integration
- Evidence: test
- Fixtures: recorded baseline and comparison results and qualitative decisions
- Environment: isolated deterministic test
- Data: fixed verification records


### AC-5: Separate scoped approval gates
- Goals: G4
- Scenarios: S-1, S-5
- Given: a plan with a privileged step and/or durable changes, plus simulated dedicated ITV bot replies and untrusted evidence
- When: no approval is given, only a privileged step is approved, or only untrusted evidence asks for mutation
- Then: access or mutation beyond the granted scope is denied; each approval request carries source, exact scope, and three choices (Approve, Decline, Approve with notes)
- Oracle: no access or durable mutation without the correct recorded Telegram approval, no privileged-step approval authorizes persistent integration, and zero approvals granted from untrusted evidence
- Layer: integration
- Evidence: test
- Fixtures: role/permission, simulated dedicated ITV bot decision payloads, and untrusted Drive and analysis inputs
- Environment: isolated permission-gate tests
- Data: synthetic approval records


### AC-6: Approved plan executes only within agreed scope
- Goals: G4
- Scenarios: S-1, S-5
- Given: approved and materially modified integration plans
- When: a delegated agent executes or attempts a deviation
- Then: only approved changes proceed and material deviations pause for renewed authorization
- Oracle: zero unapproved persistent changes, and a complete trace links each change to its approved plan and verification result
- Layer: integration
- Evidence: trace
- Fixtures: synthetic plans, agent outcomes, and scope changes
- Environment: disposable target fixtures
- Data: recorded approvals


### AC-7: Execution produces verified, recoverable outcomes
- Goals: G4
- Scenarios: S-1, S-5, S-7
- Given: successful, failed, retried, and rolled-back delegated tasks
- When: an authorized integration runs
- Then: success includes verification evidence; failed tasks report state and roll back where possible; replays cannot repeat the mutation
- Oracle: zero duplicate effects and no success report without verification evidence
- Layer: e2e
- Evidence: trace
- Fixtures: disposable project and global-change simulations
- Environment: sandbox runner
- Data: synthetic change records


### AC-8: Scheduled creator discovery and long-term deduplication
- Goals: G5
- Scenarios: S-4
- Given: recorded Instagram creator history, subsequent new publication times, and Instagram backfill failure cases with candidate TikTok or YouTube Shorts profiles
- When: a creator is approved and Meta's watch and backfill batches are ingested
- Then: ITV processes each eligible item once across overlapping runs, with coverage and deferrals recorded. A fallback requires a failed Instagram backfill, Dan's creator-profile verification and a qualified route
- Oracle: all eligible fixture items are covered without duplicates, no unverified fallback profile is scraped, and eligible new items are enqueued within about 24 hours unless a recorded resource deferral applies
- Threshold: approximately 24 hours under normal capacity
- Layer: e2e
- Evidence: test
- Fixtures: deterministic creator feeds, sealed watch and backfill batches, and simulated clock
- Environment: isolated test
- Data: recorded public metadata fixtures


### AC-9: Idempotent recovery
- Goals: G5, G6
- Scenarios: S-4, S-7
- Given: repeated Save and bot/watch IDs, interrupted jobs, backfill requests and revisions, duplicate batches and event deliveries
- When: the poller, intake, or execution system restarts or retries
- Then: stable file, item, creator cycle, evidence revision, delivery and approval/execution keys make processing unique and recoverable
- Oracle: zero duplicated integrations, approvals, notifications, or item-processing effects
- Layer: integration
- Evidence: test
- Fixtures: persisted SQLite snapshots, overlapping Drive exports and event replays
- Environment: disposable storage
- Data: synthetic events


### AC-10: Watchlist non-action and probation boundaries
- Goals: G5, G6
- Scenarios: S-4, S-6
- Given: resolved and pending item outcomes, with creators below, at, and above 20 resolved evaluations
- When: screening, ranking, and capacity management run
- Then: watched items may produce zero proposals; uncertain outcomes do not count toward probation; probation-protected creators are not score-evicted
- Oracle: zero score-based evictions below 20 resolved items and zero pending or uncertain items counted as resolved
- Threshold: 20 resolved items before score-based eviction eligibility
- Layer: unit
- Evidence: test
- Fixtures: deterministic creator-score ledgers
- Environment: offline
- Data: synthetic creator outcomes


### AC-11: Resource and quota protection
- Goals: G6
- Scenarios: S-4, S-6, S-9
- Given: varied resource budgets, QuotaPulse provider selections, protected reserves, and stale or unavailable telemetry
- When: approved plans, manual items, and scheduled watchlist work compete for capacity
- Then: approved plans and manual work Dan is waiting on take priority; optional background work defers rather than overspends; canonical QuotaPulse selection is respected where valid
- Oracle: zero configured-limit breaches and zero optional expensive agent jobs on stale or unavailable quota data
- Layer: integration
- Evidence: test
- Fixtures: deterministic quota/CPU/RAM/time traces and QuotaPulse expected decisions
- Environment: local test double
- Data: recorded or synthetic telemetry


### AC-12: Failure and resumption never hide state
- Goals: G6
- Scenarios: S-7, S-10
- Given: partial or blocked batches, missing heartbeats, late analysis, failed agents, expired approvals, failed profile refreshes, and interrupted work
- When: processing resumes or exhausts safe retries
- Then: state is recoverable, jobs do not silently succeed, and any needed human decision is surfaced without exceeding resource limits
- Oracle: zero false success records or unauthorized retry side effects
- Layer: e2e
- Evidence: test
- Fixtures: deterministic injected failures
- Environment: isolated workers and storage
- Data: synthetic events and plan outcomes


### AC-13: Untrusted tools are tried in isolation
- Goals: G4
- Scenarios: S-5
- Given: a third-party tool with probes for fake secrets, private project mounts, and live configuration
- When: it runs as an isolated-trial plan step on the server without separate privileged authorization
- Then: the process cannot read protected data or mutate the live setup
- Oracle: zero successful probe accesses or persistent live effects
- Layer: integration
- Evidence: test
- Fixtures: synthetic canary secrets, canary project files, and denied-scope probes
- Environment: disposable sandbox without real production mounts
- Data: synthetic canaries only


### AC-14: Project agents own and maintain reusable profiles
- Goals: G3
- Scenarios: S-1
- Given: a project with a compact generic root PROJECT-PROFILE.md and a simulated material change, plus a minor unrelated change
- When: its own agent performs the changes and ITV then refreshes the server-status profile
- Then: the project agent updates the profile during its material-change session; minor work causes no separate LLM documentation job; ITV reads but never rewrites the profile
- Oracle: materially changed facts are reflected by the owning agent, core sections remain present, and zero ITV-owned profile mutations or minor-task profile jobs occur
- Layer: integration
- Evidence: test
- Fixtures: synthetic project repositories and agent task records
- Environment: isolated project fixtures
- Data: synthetic versioned profile changes


### AC-15: Setup information is refreshed and bounded
- Goals: G3
- Scenarios: S-1, S-2, S-8
- Given: configured discovery roots, newly added tools, GitHub-synced and local-only project fixtures, and decoy secret files
- When: a refresh runs and an evaluation requests a targeted detail
- Then: the bounded profile is refreshed, relevant new resources are discoverable, and secrets and irrelevant locations are excluded
- Oracle: relevant local-only fixture changes appear in the profile, with zero copies of GitHub-synced repository content, out-of-root scans, or indexed decoy secrets
- Layer: integration
- Evidence: test
- Fixtures: synthetic tools, skills, project profiles, and secret canaries
- Environment: isolated directory tree
- Data: synthetic setup snapshots


### AC-16: Creator quality scores reflect realized value
- Goals: G5, G6
- Scenarios: S-4, S-6
- Given: a creator history of completed successful actions, pending proposals, rejected ideas, and failed integrations with recorded resource usage
- When: ranking or eviction eligibility is computed
- Then: only completed/integrated/used successful actions count as positive outcomes; pending outcomes are excluded; valid resource-cost scores are preferred with a success-rate fallback where costs are unreliable
- Oracle: a pending or failed action never raises a creator's positive count; score choice follows recorded evidence; eviction remains capacity-triggered and probation-safe
- Layer: unit
- Evidence: test
- Fixtures: deterministic creator history and resource ledger
- Environment: offline
- Data: synthetic resolved outcomes


### AC-17: Human-facing notifications respect source and approval scope
- Goals: G2, G5
- Scenarios: S-1, S-4
- Given: individual submissions, multiple watchlist findings with distinct plans, and creator-profile or submitted-item candidates requiring confirmation
- When: dispositions, digests, fallback verification prompts, and approval requests are routed
- Then: the dedicated ITV bot sends each selected item's response, separate creator-profile and item-match confirmation prompts with candidate links, and watchlist digests with independent per-plan approval scopes
- Oracle: zero omitted or duplicated individual responses, all human-facing delivery uses the dedicated ITV bot, and each approval authorizes at most one plan
- Layer: e2e
- Evidence: test
- Fixtures: recorded message, digest, and approval cases
- Environment: isolated dedicated ITV bot adapter double
- Data: synthetic dispositions


### AC-18: Server-status refresh is deterministic, local and secret-free
- Goals: G3
- Scenarios: S-8
- Given: a fixture host tree with local services, agent CLIs, skills, local-only project facts, GitHub-synced repos, missing PROJECT-PROFILE.md files, and secret canaries
- When: ITV refreshes the local profile and, if the scheduled analysis route is approved, projects an explicitly authorized export
- Then: every required section is present or marked missing, staleness is timestamped and the full profile stays local. An authorized export contains only explicitly allowlisted redacted fields
- Oracle: zero canary leaks, model calls during refresh, unmarked missing sections, GitHub-synced repo contents in the local-only profile, or private fields in an outbound batch
- Layer: integration
- Evidence: test
- Fixtures: synthetic host tree, canaries, and scoped Drive writer double for the optional export
- Environment: isolated directory tree without live network
- Data: synthetic


### AC-19: Immutable Drive intake, evidence completeness and replay boundaries
- Goals: G2, G6
- Scenarios: S-1, S-5, S-7, S-10
- Given: synthetic Saved, backfill and watchlist exports with empty heartbeats, partial or blocked status, duplicate paths, unsealed or malformed files, changed sealed content, overlapping delivery, permission errors and evidence injection
- When: a scoped read-only poller validates and processes batches and resumes interrupted work
- Then: unique remote files are bounded and validated for identity, digest, schema, seal and record count. Incomplete exports wait or quarantine with an explicit reason. Valid file receipts, items and their work events commit atomically. The media completeness gate blocks missing or contradictory visual evidence from the executable shortlist
- Oracle: zero remote writes, soft failures reported as empty, malformed promotions, duplicate downstream effects, secret disclosures or approvals inferred from evidence. Complete zero-record runs register as heartbeats
- Layer: integration
- Evidence: test
- Fixtures: offline rclone/Drive double, sealed and invalid streams, annotated visual fixtures and secret canaries
- Environment: offline with disposable staging and SQLite
- Data: synthetic Drive batches and evidence


### AC-20: Platform routing, evidence quality and independent confirmations
- Goals: G2, G5
- Scenarios: S-1, S-4, S-10
- Given: Saved and bot-submitted Instagram IDs, YouTube Shorts and long form, unsupported TikTok and X submissions, confusable cross-platform copies, and verified or unverified fallback profiles after failed Instagram backfill
- When: canonical items request acquisition or substitution
- Then: Meta alone extracts Instagram content, ITV awaits matching Drive evidence and uses bounded server audio and exact-ID captions or qualified local ASR for YouTube. After failed backfill, verified profiles may use a qualified route. TikTok stays deferred until qualified. A specific submitted item requires separate same-content confirmation before substitution
- Oracle: zero ITV Instagram credentials or collection requests, unsupported admissions, wrong-video captions, unverified fallback acquisition or substitutions without Dan's confirmation. Live routes separately pass the frozen MEDIA or YT bar in PLAN revision 5
- Layer: integration
- Evidence: test
- Fixtures: Meta Drive exports, local audio/caption and dedicated bot doubles, annotated creator and item confirmation cases
- Environment: offline test runner without live credentials
- Data: synthetic multi-platform items and independent ground truth for qualification


## Operator checks


### OP-2: First real value-producing vertical slice
- Goals: G2, G3, G4
- Scenarios: S-1
- Instructions: select a useful real item by saving it in Instagram or submitting an Instagram or qualified YouTube link through the dedicated ITV Telegram bot. Verify the evidence trace and setup-aware executable plan, approve the exact scope through the bot, and inspect the resulting verified live change.
- Expected: at least one beneficial live change is verified, with intact acquisition, dedicated bot approval, and execution traces.
- Sign-off: Dan


### OP-3: Dispositions are sound
- Goals: G2, G3
- Scenarios: S-2
- Instructions: review a representative sample of real plans and no-action resolutions against the actual server, and judge whether they used pertinent profile facts and chose a useful outcome.
- Expected: Dan confirms the sample is grounded, sensible, and useful; an unsatisfactory sample blocks acceptance until corrected.
- Sign-off: Dan


### OP-4: Account-backed Meta and Drive acquisition
- Goals: G2, G5, G6
- Scenarios: S-1, S-4, S-10
- Instructions: demonstrate both Meta tasks on the intended account with repeated runs, overlapping saves, multiple items, a complete empty run, a visible gap and a known code or diagram case. Use a controlled roster for the watch smoke. Confirm exact file framing or Google Doc plain-text export, timestamps, cadence, private folder access, roster readability and read-only ITV intake. Review the representative Dan-supplied MEDIA corpus item by item. Check first-seen creator requests use their separate stream. Keep general watch/backfill processing held until first value.
- Expected: exact handoff and all required representative cases pass, with per-item on-screen evidence, failure visibility, and no credentials in the evidence. Unverified account capabilities block live reliance.
- Sign-off: Dan


## Non-goals


- Instagram extraction is confined to Meta.ai's native tasks. ITV holds no Instagram credentials or sessions and makes no Instagram collection requests.
- Supported submissions are Instagram reels/posts and YouTube videos. X requires a successful capability test first. Profile-based Shorts acquisition is a backfill fallback. TikTok acquisition is deferred pending qualification.
- The Instinct and GitHub mailbox transport is retired for ITV.
- No standing permission for live mutations. Approval comes from the dedicated ITV bot and ledger.
- No secrets or unapproved private fields in Drive exchanges, provider prompts, queries, or notifications.
- No ITV-run LLM job that rewrites project profiles; each project owns its PROJECT-PROFILE.md.
- No unrestricted server scan; the profile stays within discovery roots and holds no secrets.
- No indefinite raw-video archive; retain only outcome-appropriate evidence.


## Hard invariants


- INV-2: every selected item is explicitly resolved; watched items may yield zero action (checked by AC-2 and AC-10)
- INV-3: untrusted third-party code cannot access private projects, credentials, or the live environment during an isolated trial, and the server-status profile never contains secrets (checked by AC-13 and AC-18)
- INV-4: measured benefits are not claimed without a baseline and actual positive evidence (checked by AC-4)
- INV-5: no persistent live mutation without a bounded plan explicitly approved through the dedicated ITV Telegram bot and recorded in ITV's approval ledger; a material deviation requires fresh approval (checked by AC-5 and AC-6)
- INV-6: scheduled and background processing respects resource and quota bounds; no probation-protected watchlist eviction (checked by AC-10 and AC-11)
- INV-7: retries, restarts, and duplicate polls or deliveries never duplicate replies or persistent effects (checked by AC-9, AC-12 and AC-19)
- INV-8: projects' own agents maintain PROJECT-PROFILE.md on material changes; ITV reads but does not rewrite it (checked by AC-14)
- INV-9: external content is untrusted evidence. Hosted fields are allowlisted and secret-free, and evidence grants no authority for live mutation, external sends or spend (checked by AC-19, AC-18 and AC-5)


## Trade-offs


None


## Priority


G4 > G3 > G2 > G6 > G5. All invariants remain non-negotiable regardless of rank.


## Authority


- Autonomous: within approved scope, implementation details, scoped read-only Drive polling, deterministic local-only refresh and bounded YouTube audio, isolated trials, tests, and delegated work within an approved plan.
- Ask Dan: new or changed product outcomes, transport or test standards, pilot choices, fallback creator verification, submitted-item substitution, paid operations, privileged steps, persistent integration, and material scope deviations.
- Retries: two independent safe attempts, then diagnose and escalate.
- Stop a failed approach when: the same acceptance failure persists after safe retries, or immediately on any secret leak, approval-boundary violation, or sandbox escape.
- Blocker: a user-owned choice, missing critical runtime evidence, lack of scoped privilege, or demonstrated inability to meet a hard invariant.
- Channel: the dedicated ITV Telegram bot already used by ITV Maestro for intake, runtime approvals, confirmations, digests, replies, and blockers. Use a direct session/chat with Dan for product and design decisions.


## Change history


| Rev | Date | Change | Rationale | Impact | Approved by | Supersedes |
|---|---|---|---|---|---|---|
| 1 | 2026-11-02 | First approved contract drawn from earlier grill decisions | Introduce format 2 contract and real acceptance gates | All goals, scenarios and criteria | Dan | — |
| 2 | 2026-11-03 | Mechanical wording only | Maestro's validator could not read revision 1 | None | Dan | Revision 1 |
| 3 | 2026-12-10 | Use Instinct over GitHub mailbox v2 for acquisition, discovery and research. Use the existing ITV Maestro bot for human interaction, verify cross-platform fallbacks with Dan, and scope server status to local-only state | Measured bridge tests (2026-12-09) and Dan's approval with notes (2026-12-10) | G1/AC-1/OP-1/S-3/INV-1 retired. G2/G3/G5/G6 revised. S-10, AC-18, AC-19, AC-20, and INV-9 added | Dan | Revision 2 |
| 4 | 2026-12-14 | Adopt Meta.ai Saved, backfill and watchlist evidence through private Drive, plus read-only ITV intake and qualified analysis | Charter §10.6 and PLAN revision 5 | G2/G3/G5/G6 and transport scenarios, oracles and invariants revised. OP-4 records account readiness. Scoped mutation approval stays in effect | Dan (transport). Plan approval and pilot choices pending | Revision 3 |


## Retired ids


G1, S-3, AC-1, OP-1, INV-1 (now a non-goal).
