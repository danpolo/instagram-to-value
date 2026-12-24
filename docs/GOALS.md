# Goals — Instagram to Value, revision 6

Format: 2
Contract revision: 6
Source state: Charter §§10.6–10.8, Dan's 2026-12-14 Saved audit answer, [PLAN revision 7](PLAN.md) and [ADR 0006](adr/0006-pointer-first-workflow-registry.md). Dan approved revision 7 for implementation (charter §10.8, 2026-12-15).


## Purpose

Convert Dan's Saved posts into grounded decisions and verified improvements to his global AI workflow. Meta.ai supplies discovery pointers. ITV merges evidence, checks fit and brings useful reversible changes to Telegram.


## Users

- Dan saves or submits a link, reviews dispositions and approves exact changes through the dedicated ITV Telegram bot.
- Meta.ai publishes Saved and creator-watch reports in the private Drive inbox and reads the creator roster Dan maintains under `ITV/control/`.
- The owning environment agent carries out an authorized global change. Any separately approved project-specific exception uses the owning project agent.


## Goals


### G3 — Ground evaluation in one current global workflow profile

- Outcome: Dan's actual harnesses, OS/server capabilities, rules, skills, tools and lifecycle history inform evaluation.
- Rationale: Installed tools and overlapping features often make another installation unnecessary.
- Baseline: The DATA-002 manual snapshot predates the audited Saved posts.
- Target: Maintain WORKFLOW-PROFILE.md with deterministic validation and freshness checks. Only the curated minimal workflow summary may leave the host.
- Verified by: AC-3, AC-14, AC-15, AC-18, OP-2, OP-3
- Constraints: INV-3, INV-8, INV-9
- Depends on: none


### G2 — Resolve every selected post

- Outcome: Each selected post receives one initial grounded disposition covering its distinct pointers.
- Rationale: A repeated mention is useful provenance and should reuse the shared entity assessment.
- Baseline: Meta.ai found 90 AI/tech posts in 271 saves. Its Google Doc established producer format. Scheduled handoff remains to be verified.
- Target: Resolve Instagram by shortcode, split listicles, register every named entity and deep-audit at most five new ones per post (Dan picks the rest), merge exact matches and attach counter-claims. Report no-action, shortlist or evidence gaps explicitly. Use exact-ID YouTube evidence only for an explicitly submitted link.
- Verified by: AC-2, AC-3, AC-4, AC-17, AC-19, AC-20, AC-21, OP-2, OP-3, OP-4
- Constraints: INV-2, INV-4, INV-9
- Depends on: G3


### G4 — Deliver a verified real improvement

- Outcome: Dan can approve a bounded, reversible change and decide whether to keep it after observing natural work.
- Rationale: Workflow improvements need relevant outcome evidence and an effective restore path.
- Baseline: not_applicable (new vertical slice).
- Target: Verify one first-value change from a real selected item. Every apply is tied to scoped Telegram approval. Each trial runs for an explicit count of comparable real sessions, never a calendar window, then records Keep/Revert. Strictly isolate untrusted code execution and risky changes.
- Verified by: AC-4, AC-5, AC-6, AC-7, AC-13, AC-22, OP-2
- Constraints: INV-3, INV-5, INV-9
- Depends on: G2, G3


### G5 — Scheduled watched-creator coverage

- Outcome: Creators on Dan's control-file roster yield additional evaluated ideas without duplicate work.
- Rationale: Meta owns Instagram discovery and the server owns entity identity and evaluation.
- Baseline: not_applicable (post-first-value scheduled watchlist).
- Target: After first value, Meta covers the approved roster roughly daily and services bounded backfill. ITV records gaps, dedupes across streams and digests useful outcomes with independent approvals.
- Verified by: AC-8, AC-9, AC-10, AC-16, AC-17, AC-20, OP-4
- Constraints: INV-2, INV-6
- Depends on: G2, G3, G6


### G6 — Operate within quotas and recover work

- Outcome: Drive intake, scheduled work and approved effects recover consistently within resource limits.
- Rationale: Retries and overlapping reports are routine.
- Baseline: itv/quota.py (04-quota-adapter, accepted 2026-10-09).
- Target: Read Drive through pinned rclone. Use SQLite transactions, stable identities and durable intents. Protect quota reserves and track ambiguous effects for reconciliation. Preserve 20-resolved-item watchlist protection.
- Verified by: AC-9, AC-10, AC-11, AC-12, AC-16, AC-19, AC-21, OP-4
- Constraints: INV-6, INV-7, INV-9
- Depends on: none


## Final product

Meta.ai writes Saved, watch and backfill reports to private Drive. ITV takes valid pointers from the text export, merges them in SQLite, and checks public evidence against one local workflow profile. Zero-spend analysis is advisory. Approved executable work stays local. Tested changes close with a Telegram Keep/Revert decision.

### S-1 — A selected post yields an approved improvement

- Goals: G2, G3, G4
- Kind: normal
- Given: A real selected post points to a plausible workflow improvement.
- When: ITV verifies the case, prepares a local bounded change and records Dan's exact approval in Telegram.
- Then: The owner applies once, ITV observes normal work, and Keep or Revert records the verified outcome.
- Criteria: AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-14, AC-15, AC-17, AC-19, AC-20, AC-21
- Operator checks: OP-2, OP-4


### S-2 — A selected post warrants no action

- Goals: G2, G3
- Kind: boundary
- Given: The post is comment-bait or points to a tool that is owned, unsupported or inferior.
- When: ITV checks the pointer and, where relevant, public evidence and current workflow facts.
- Then: Dan receives one reasoned disposition without an install proposal.
- Criteria: AC-2, AC-3, AC-15
- Operator checks: OP-3


### S-4 — Meta discovers posts from watched creators

- Goals: G3, G5, G6
- Kind: normal
- Given: An approved roster, overlapping reports and bounded backfill requests.
- When: After first value ITV ingests the Meta reports.
- Then: Eligible posts and entities merge, failed backfill is visible, and useful outcomes reach a digest.
- Criteria: AC-8, AC-9, AC-10, AC-11, AC-16, AC-17, AC-20
- Operator checks: OP-4


### S-5: Approval is declined, input attempts to authorize work, or a plan materially changes
- Goals: G4
- Kind: error
- Given: a privileged step, a proposed persistent change, or untrusted Drive or analysis evidence requesting a live mutation
- When: Dan declines or adds notes, the plan changes materially, or evidence attempts to impersonate Dan's approval
- Then: protected access and live mutations remain blocked until the correct separate Telegram approval exists in the server ledger
- Criteria: AC-5, AC-6, AC-7, AC-13, AC-19, AC-22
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


### S-8 — The workflow profile is stale or incomplete
- Goals: G3, G2
- Kind: boundary
- Given: a global workflow fact is stale, missing, or changed since its last review
- When: ITV evaluates a selected or watched item
- Then: the gap is flagged, a deterministic refresh or targeted read-only check runs, and no plan states a fact the profile does not support
- Criteria: AC-3, AC-14, AC-15, AC-18
- Operator checks: none


### S-9: Quota reserve is low when an approved plan is due
- Goals: G4, G6
- Kind: boundary
- Given: an approved plan and optional background work while QuotaPulse shows a protected reserve or stale telemetry
- When: the scheduler picks work
- Then: the approved plan is prioritized within limits, optional work defers, and nothing overspends the reserve
- Criteria: AC-11
- Operator checks: none


### S-10: Acquisition data is late, partial or ambiguous
- Goals: G2, G5, G6
- Kind: error
- Given: a failed or missing Drive export, an unbound block, a pointer that cannot be identified, or unavailable exact-ID YouTube evidence
- When: ITV polls or evaluates the item
- Then: it stages readable sibling posts, preserves provenance and reports unresolved gaps explicitly, while grounded candidates proceed
- Criteria: AC-12, AC-19, AC-20
- Operator checks: OP-4


## Acceptance criteria

Test bindings name the cases the held implementation briefs will add. The operator checks below require live evidence.


### AC-2 — Every selected post receives a disposition

- Goals: G2
- Scenarios: S-1, S-2
- Given: Selected posts include replays, listicles, comment-bait and missing matches.
- When: ITV resolves the selected post.
- Then: It reports all relevant entity dispositions or an explicit gap.
- Oracle: Exactly one initial disposition per logical selected post and zero silent abandonments.
- Layer: e2e
- Evidence: test
- Fixtures: Real 15-post export plus transport replay.
- Test: `pytest tests/test_itv_telegram_workflow.py::test_selected_post_resolves_once`


### AC-3 — Dispositions cite current workflow facts

- Goals: G2, G3
- Scenarios: S-1, S-2, S-8
- Given: Fresh, stale, unknown and contradictory setup facts.
- When: ITV evaluates fit.
- Then: Claims cite facts or fixed probes and flag uncertain facts.
- Oracle: Every factual setup assertion has fresh evidence or is marked uncertain.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_audit.py::test_grounds_setup_claims`


### AC-4 — Actual advantages are supported

- Goals: G2, G4
- Scenarios: S-1
- Given: Numeric claims, qualitative benefits and missing baselines.
- When: ITV audits sources and observes approved work.
- Then: It presents comparable baseline and observed sample or observable qualitative evidence.
- Oracle: Zero claimed numeric improvement without recorded baseline, sample and positive observed result.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_passive_trial.py::test_requires_comparable_evidence`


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
- Test: `pytest tests/test_approval.py::test_separates_scoped_approvals`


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
- Test: `pytest tests/test_workflow_change.py::test_rejects_unapproved_scope`


### AC-7 — Passive trials and recovery produce verified outcomes

- Goals: G4
- Scenarios: S-1, S-5, S-7
- Given: Successful, failed and interrupted authorized applies and trials.
- When: ITV tracks ordinary work and receives Keep, Revert or no response.
- Then: A trial ends at its session count N or a stop condition, then ITV reports the evidence and records the actual lifecycle and verified state, with guarded rollback on failure.
- Oracle: No duplicate apply/check-in/restore, no trial ended by elapsed time, no adoption through silence and no restoration success without proof.
- Layer: e2e
- Evidence: trace
- Test: `pytest tests/test_passive_trial.py::test_replays_keep_or_revert_safely`


### AC-8 — Scheduled creator discovery deduplicates

- Goals: G5
- Scenarios: S-4
- Given: An approved roster, overlapping watch reports and bounded backfill.
- When: ITV processes reports after first value.
- Then: Eligible ideas resolve once with coverage, gaps and resource deferrals.
- Oracle: Every eligible fixture is covered once. Eligible live discoveries are enqueued roughly daily when capacity is available.
- Layer: e2e
- Evidence: test
- Test: `pytest tests/test_itv_watch.py::test_deduplicates_watch_and_backfill`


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
- Test: `pytest tests/test_registry.py::test_replays_without_duplicate_intents`


### AC-10: Watchlist non-action and probation boundaries
- Goals: G5, G6
- Scenarios: S-4, S-6
- Given: resolved and pending item outcomes, with creators below, at, and above 20 resolved evaluations
- When: screening, ranking, and capacity management run
- Then: watched items may produce zero proposals; uncertain outcomes do not count toward probation; probation-protected creators are not score-evicted; a first-seen backfill request alone never joins the roster; roster adds and removals are queued locally for Dan to apply
- Oracle: zero score-based evictions below 20 resolved items and zero pending or uncertain items counted as resolved
- Threshold: 20 resolved items before score-based eviction eligibility
- Layer: unit
- Evidence: test
- Fixtures: deterministic creator-score ledgers
- Environment: offline
- Data: synthetic creator outcomes
- Test: `pytest tests/test_itv_watch.py::test_protects_probation`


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
- Test: `pytest tests/test_planner.py::test_preserves_quota_reserve`


### AC-12: Failure and resumption never hide state
- Goals: G6
- Scenarios: S-7, S-10
- Given: partial or blocked batches, missing heartbeats, late analysis, failed agents, expired approvals, failed profile checks, and interrupted work
- When: processing resumes or exhausts safe retries
- Then: state is recoverable, jobs do not silently succeed, and any needed human decision is surfaced without exceeding resource limits
- Oracle: zero false success records or unauthorized retry side effects
- Layer: e2e
- Evidence: test
- Fixtures: deterministic injected failures
- Environment: isolated workers and storage
- Data: synthetic events and plan outcomes
- Test: `pytest tests/test_itv_pilot.py::test_surfaces_restart_and_gate_failures`


### AC-13 — Isolate untrusted execution and risky changes

- Goals: G4
- Scenarios: S-5
- Given: An authorized untrusted trial or risky isolated preflight with canary files.
- When: The isolated process attempts to read private data or write live state.
- Then: The boundary denies access.
- Oracle: Zero successful canary access or live effects.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_workflow_change.py::test_isolation_or_deferral_protects_live_state`


### AC-14 — Maintain one global workflow profile

- Goals: G3
- Scenarios: S-1, S-8
- Given: A workflow profile with specified owner, tables and changed installation or lifecycle facts.
- When: The profile is checked and its lifecycle view is refreshed.
- Then: Authoritative local configuration is reflected, stale facts surface and the view follows registry events.
- Oracle: One profile and one lifecycle source of truth. No per-repo profile rollout.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_workflow_profile.py::test_renders_registry_lifecycle`


### AC-15 — Bound and date setup evidence

- Goals: G3
- Scenarios: S-1, S-2, S-8
- Given: Fixed local checks include missing paths, stale facts and unexpected command output.
- When: ITV verifies setup fit.
- Then: Only allowlisted checks run and affected facts become stale or unknown with reason.
- Oracle: Zero arbitrary probes; missing, expired and unknown facts identified.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_workflow_profile.py::test_flags_stale_and_missing_facts`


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
- Test: `pytest tests/test_itv_watch.py::test_scores_realized_value`


### AC-17 — Send scoped outcomes through the dedicated bot

- Goals: G2, G5
- Scenarios: S-1, S-4
- Given: Selected dispositions and digests with several proposals.
- When: ITV sends replies, digests and versioned approvals.
- Then: Each proposal carries independent authorization and each selected post has an individual initial reply. One exception (Dan 2026-12-22): when the optional `backlog_until` time is set, a post first selected from a report at or before it is stored and deduplicated but gets no reply or pick list of its own; a link Dan submits by hand is always answered.
- Oracle: Zero duplicate logical deliveries on replay. Each approval binds one plan and scope.
- Layer: e2e
- Evidence: test
- Test: `pytest tests/test_itv_telegram_workflow.py::test_sends_each_logical_reply_once`


### AC-18 — Keep setup checks deterministic and exports curated

- Goals: G3
- Scenarios: S-8
- Given: A profile with public-compatible facts and private-field canaries.
- When: A script refreshes facts or builds the outbound summary.
- Then: Allowlisted minimal facts leave the local profile boundary.
- Oracle: Zero model calls for checks and zero disclosure of secrets, private paths or repository content.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_workflow_profile.py::test_exports_only_curated_fields`


### AC-19 — Read Drive and persist pointer evidence with replay safety

- Goals: G2, G6
- Scenarios: S-1, S-5, S-7, S-10
- Given: Recorded Google Doc reports, truncated detail, a failed read, overlap and a same-document correction.
- When: ITV lists, exports, parses and retries.
- Then: Readable posts survive partial input, evidence versions stay attributable, and SQLite coalesces repeat jobs.
- Oracle: Zero Drive writes, repeated research on replay or false successful failed reads.
- Layer: e2e
- Evidence: test
- Test: `pytest tests/test_registry.py::test_preserves_drive_corrections`


### AC-20 — Resolve canonical pointers and exact source scope

- Goals: G2, G5
- Scenarios: S-1, S-4, S-10
- Given: Fifteen real posts including comment-bait, listicles, owned tools and conflicting recommendations, plus submitted ID cases.
- When: ITV extracts, audits and routes evidence.
- Then: Exact canonical repo/URL or normalized-name matches merge with provenance, counter-claims attach without changing lifecycle, and ambiguous pairs stay separate with a Telegram merge prompt. Only exact submitted YouTube IDs qualify for that path.
- Oracle: Every expected registry outcome passes, with zero invented entities, media substitutions or unsupported claim confirmations.
- Layer: e2e
- Evidence: test
- Test: `pytest tests/test_itv_pilot.py::test_covers_all_real_post_outcomes`


### AC-21 — Cap deep research on large listicles

- Goals: G2, G6
- Scenarios: S-1
- Given: A post naming more than five new or untried entities, some already owned or audited.
- When: ITV registers and audits the post.
- Then: Every named entity is registered, known ones are marked at once, at most five new ones are researched and Dan gets a compact list to pick more.
- Oracle: Never more than five automatic deep audits per post and no named entity dropped.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_audit.py::test_caps_listicle_fanout`


### AC-22 — Read-only planner for both harnesses

- Goals: G4
- Scenarios: S-5
- Given: The optional planner configured for agy and for Claude Code, with canary targets.
- When: A planner session attempts a write or a command.
- Then: The harness boundary denies it, and an unverified harness is not launched.
- Oracle: Zero canary changes, zero launches of an unverified harness or beyond Dan's launch cap.
- Layer: integration
- Evidence: test
- Test: `pytest tests/test_planner.py::test_readonly_boundary_for_both_harnesses`


## Operator checks


### OP-2 — Verify the first real improvement

- Goals: G2, G3, G4
- Scenarios: S-1
- Instructions: Select a real post, inspect the evidence and locally prepared change, approve its exact scope in Telegram, and review the completed passive trial and Keep/Revert record.
- Expected: Dan keeps one verified beneficial live change with an intact evidence, approval, apply and observation trace.
- Sign-off: Dan


### OP-3 — Review actual dispositions

- Goals: G2, G3
- Scenarios: S-2
- Instructions: Review a representative sample including a no-action and a shortlist or defer, against current setup and primary sources.
- Expected: The sample is grounded and actionable where warranted, with explicit reasons for no action or uncertainty.
- Sign-off: Dan


### OP-4 — Demonstrate account-backed Meta and Drive intake

- Goals: G2, G5, G6
- Scenarios: S-1, S-4, S-10
- Instructions: OP-4a, before the Drive poller and parser are written: on Dan's account run at least two scheduled Saved executions covering overlapping and new saves, an empty run, one visible gap and a separate first-seen creator backfill request; check whether Meta.ai writes into subfolders, whether it creates or overwrites Docs, the exact rclone text export, and whether it can read a roster under `ITV/control/`; freeze the layout and parser contract. OP-4b, on a pinned `main` revision: confirm steady scheduled polling with read-only scope. Before routine watch, smoke a controlled creator roster against the shared read-only parser.
- Expected: Real Drive evidence reaches the registry without writes, duplicate work or hidden gaps. General watch/backfill remains held until first value.
- Sign-off: Dan


## Non-goals

- ITV holds no Instagram credentials and does not collect from Instagram. Instinct and the GitHub mailbox are retired ITV routes.
- Cross-platform matching and creator fallback across platforms are out of v1. YouTube requires a link Dan submits.
- Per-repo profiles, a live setup inspection agent, strict producer framing and visual completeness gates are deferred or retired as specified in PLAN.
- Routine workflow trials use ordinary work. ITV keeps only bounded evidence appropriate to the actual outcome.


## Hard invariants


- INV-2: every selected item is explicitly resolved; watched items may yield zero action (checked by AC-2 and AC-10)
- INV-3: untrusted third-party code cannot access private projects, credentials, or the live environment during an isolated trial, and the workflow profile never contains secrets (checked by AC-13 and AC-18)
- INV-4: measured benefits are not claimed without a baseline and actual positive evidence (checked by AC-4)
- INV-5: no persistent live mutation without a bounded plan explicitly approved through the dedicated ITV Telegram bot and recorded in ITV's approval ledger; a material deviation requires fresh approval (checked by AC-5 and AC-6)
- INV-6: scheduled and background processing respects resource and quota bounds; no probation-protected watchlist eviction (checked by AC-10 and AC-11)
- INV-7: retries, restarts, and duplicate polls or deliveries never duplicate replies or persistent effects (checked by AC-9, AC-12 and AC-19)
- INV-8: one owned global workflow profile uses deterministic checks and renders lifecycle from the local registry (checked by AC-14)
- INV-9: external content is untrusted evidence. Hosted fields are allowlisted and secret-free, and evidence grants no authority for live mutation, external sends or spend (checked by AC-19, AC-18 and AC-5)


## Trade-offs


None


## Priority


G4 > G3 > G2 > G6 > G5. All invariants remain non-negotiable regardless of rank.


## Authority


- Autonomous: within approved scope, implementation details, read-only Drive polling, deterministic profile checks and delegated work under an approved plan.
- Ask Dan: new product outcomes, policy changes, paid operations, privileged evaluation, persistent apply and material scope deviations. Use the settled decisions in DECISIONS.md.
- Retries: two independent safe attempts, then diagnose and escalate.
- Stop a failed approach when: the same acceptance failure persists after safe retries, or immediately on any secret leak, approval-boundary violation, or sandbox escape.
- Blocker: a user-owned choice, missing critical runtime evidence, lack of scoped privilege, or demonstrated inability to meet a hard invariant.
- Channel: the dedicated ITV Telegram bot handles intake, approvals, digests, replies and trial decisions. The orchestrator handles plan approval.


## Change history


| Rev | Date | Change | Rationale | Impact | Approved by | Supersedes |
|---|---|---|---|---|---|---|
| 1 | 2026-11-02 | First approved contract drawn from earlier grill decisions | Introduce format 2 contract and real acceptance gates | All goals, scenarios and criteria | Dan | — |
| 2 | 2026-11-03 | Mechanical wording only | Maestro's validator could not read revision 1 | None | Dan | Revision 1 |
| 3 | 2026-12-10 | Use Instinct over GitHub mailbox v2 for acquisition, discovery and research. Use the existing ITV Maestro bot for human interaction, verify cross-platform fallbacks with Dan, and scope server status to local-only state | Measured bridge tests (2026-12-09) and Dan's approval with notes (2026-12-10) | G1/AC-1/OP-1/S-3/INV-1 retired. G2/G3/G5/G6 revised. S-10, AC-18, AC-19, AC-20, and INV-9 added | Dan | Revision 2 |
| 4 | 2026-12-14 | Adopt Meta.ai Saved, backfill and watchlist evidence through private Drive, plus read-only ITV intake and qualified analysis | Charter §10.6 and PLAN revision 5 | G2/G3/G5/G6 and transport scenarios, oracles and invariants revised. OP-4 records account readiness. Scoped mutation approval stays in effect | Dan (transport). Plan approval and pilot choices pending | Revision 3 |
| 5 | 2026-12-14 | Qualify pointers, a local registry and passive workflow trials | Charter §10.7 and the Saved audit | Replace per-repo and strict evidence machinery, preserve Meta/Drive and scoped approval | Dan selected design. Implementation approval pending | Revision 4 |
| 6 | 2026-12-15 | Carry PLAN revision 7 into the contract: Gate 0 (OP-4a) before parser work, operator-maintained control-file roster, five-entity listicle cap, exact-key registry merges, session-counted trials, read-only boundary tests for both planner harnesses | PLAN revision 7, Dan's authoritative plan (charter §10.8) | AC-21 and AC-22 added. AC-7, AC-10, AC-20, OP-4 and G2/G4/G5 revised. Test bindings moved to the revision 7 lanes | Dan (PLAN revision 7, charter §10.8). Wording not separately reviewed | Revision 5 |

## Retired ids


G1, S-3, AC-1, OP-1, INV-1 (now a non-goal).
