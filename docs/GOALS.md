# Goals: Instagram to Value


Format: 2
Contract revision: 2 (approved 2026-11-03 by Dan)
Source state: Google Drive grill documents dated 2026-10-08 and prior-project GitHub main at ac5f0772981e65e7edad4742c9dca74d9b4d6bf5 (2026-09-30). Old repository implementation is reference evidence, not the architecture contract.


## Purpose


Instagram to Value turns Instagram Reel ideas into evaluated, actionable improvements to Dan's real projects, tools, and AI-agent workflows. It exists to capture useful ideas with minimal manual effort while testing their applicability, protecting the live setup, and avoiding wasteful resource or agent-quota consumption.


## Users


- Dan: submits selected Reel links in Telegram, receives per-Reel resolutions and watched-creator digests, grants or declines scoped permissions and bounded integration plans, and judges whether implemented changes are worthwhile.
- Project/environment agents: delegated implementers, not independent product users; verify and apply only authorized changes within their own scopes.


## Goals


### G1: Reliable credentialless Reel acquisition
- Outcome: eligible public Reel content and creator information can be retrieved for evaluation without Instagram credentials.
- Rationale: the previous account-cookie approach was blocked; data acquisition must not reintroduce that risk.
- Baseline: not_applicable (new acquisition design not yet validated; prior implementation relies on cookies).
- Target: 100% of the agreed representative public-Reel acquisition corpus is retrieved successfully, with analysis-sufficient artifacts and creator identification, using only free credentialless methods. Corpus and actual baseline remain pending DATA-003.
- Verified by: OP-1, AC-1
- Constraints: INV-1
- Depends on: none


### G2: Complete resolution of selected Reels
- Outcome: every manually submitted and successfully acquired Reel receives a useful, explicit disposition instead of disappearing after generic analysis.
- Rationale: an intentionally selected Reel deserves a setup-aware answer even if the correct outcome is not to integrate it.
- Baseline: not_applicable (new vertical slice).
- Target: every successfully acquired selected-Reel test case ends with at least one resolved, evidence-backed actionable outcome, including a reasoned no-change decision where warranted.
- Verified by: AC-2, AC-3, AC-17, OP-2
- Constraints: INV-2
- Depends on: G1, G3


### G3: Grounded and discriminating setup-aware evaluation
- Outcome: ideas are assessed against the actual setup; measurable improvements are tested, qualitative benefits are reasoned about, and weak proposals are rejected.
- Rationale: the value is improved existing projects and workflows, not simply extracting Reel summaries.
- Baseline: not_applicable (new evaluation design).
- Target: every proposed integration identifies its affected actual setup, relevant current evidence, and decision rationale; every claimed measurable benefit has a recorded baseline and positive result before integration. Before project acceptance, Dan explicitly signs off on a representative sample of real qualitative and no-change evaluations as grounded, sensible and useful. No numerical recommendation-accuracy threshold is required.
- Verified by: AC-3, AC-4, AC-13, AC-14, AC-15, OP-2, OP-3
- Constraints: INV-3, INV-4, INV-8
- Depends on: G1


### G4: Safely deliver a verified real improvement
- Outcome: Dan can approve a bounded proposal and have the right project/global agent carry it out, verify it, and report the outcome.
- Rationale: completing the value loop is essential; recommendation-only output is insufficient.
- Baseline: not_applicable (new vertical slice).
- Target: the first vertical slice produces at least one genuinely beneficial, explicitly approved and verified live change from a real selected Reel; no persistent change occurs without approval of its bounded plan, and material deviations require renewed approval.
- Verified by: AC-5, AC-6, AC-7, AC-13, OP-2
- Constraints: INV-4, INV-5
- Depends on: G2, G3


### G5: Discover value from watched creators with bounded coverage
- Outcome: creators encountered through selected Reels can yield additional ideas automatically without manually sending each Reel.
- Rationale: worthwhile creators often publish more useful material than the initially selected Reel.
- Baseline: not_applicable (new watchlist implementation).
- Target: each newly selected creator is registered for watching; a first backfill processes all currently retrievable eligible Reels once; subsequent normal daily checks ingest new Reels without duplication and usually within about 24 hours, subject to approved resource deferral. Watched-Reel analysis may correctly yield zero actions.
- Verified by: AC-8, AC-9, AC-10, AC-16, AC-17
- Constraints: INV-2, INV-6
- Depends on: G1, G2, G3, G6


### G6: Resource-efficient, recoverable operation
- Outcome: watchlist breadth adapts to real CPU/RAM/time and agent-quota limits, while manual work remains prioritized and interrupted jobs recover safely.
- Rationale: background screening must not compete uncontrollably with other projects or damage the server.
- Baseline: Open question: actual deployment runtime and QuotaPulse baseline need DATA-001 and DATA-002; no estimated values.
- Target: no background job exceeds its configured limits or protected agent-quota reserve; manual Reel work outranks watchlist work; stale/unavailable QuotaPulse telemetry defers speculative costly background tasks; retry/restart does not duplicate effects; a watched creator cannot be score-evicted before 20 resolved Reels and eviction happens only under resource pressure.
- Verified by: AC-9, AC-10, AC-11, AC-12, AC-16
- Constraints: INV-6, INV-7
- Depends on: none


## Final product


Dan submits a Reel URL to his Telegram bot. The service acquires and interprets its content without Instagram login, refreshes low-cost knowledge of the current setup, evaluates its actionable ideas with appropriately scoped evidence and experiments, and replies with a specific recommendation, a justified no-change decision, or a transparent retrieval/evaluation failure. Proposals needing privileges or persistent changes show the source and a scoped Telegram approval request. After approval, the appropriate project's or environment's agent performs only the agreed plan, then ITV verifies the result and reports it. The creator joins a watched list; the system revisits watched creators within available budgets and sends a digest of worthwhile findings with independently scoped approvals.


### S-1: Selected Reel yields a beneficial approved change
- Goals: G1, G2, G3, G4
- Kind: normal
- Given: an accessible selected Reel that suggests a genuinely useful improvement to the current setup
- When: Dan sends its URL, reviews the evaluated plan, and approves it
- Then: he receives a justified proposal, the scoped integration runs through the correct agent, and a verified outcome is reported
- Criteria: AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-14, AC-15, AC-17
- Operator checks: OP-2


### S-2: Selected Reel is not worth acting on
- Goals: G2, G3
- Kind: boundary
- Given: a selected Reel whose idea is already implemented, unsuitable, unsupported or inferior
- When: the system compares it with the current setup
- Then: Dan receives a concrete evidence-backed resolution explaining why not to integrate
- Criteria: AC-2, AC-3, AC-15
- Operator checks: OP-3


### S-3: Acquisition cannot retrieve a Reel or a candidate chain fails its gate
- Goals: G1, G2
- Kind: error
- Given: a public Reel is unavailable to the credentialless candidate or is missing required artifacts
- When: the acquisition check runs
- Then: the failure is reported with evidence, no authenticated fallback is attempted, and the chain is not accepted if any corpus case fails
- Criteria: AC-1
- Operator checks: OP-1


### S-4: Watching an existing creator finds an irrelevant and a valuable Reel
- Goals: G3, G5, G6
- Kind: normal
- Given: a creator on the watchlist with new eligible Reels
- When: the scheduled bounded discovery/evaluation runs
- Then: new Reels are deduplicated, irrelevant ones may produce no proposal, and worthwhile findings appear in a digest with separate approval scopes
- Criteria: AC-8, AC-9, AC-10, AC-11, AC-16, AC-17
- Operator checks: none


### S-5: Approvals are declined or a plan materially changes
- Goals: G3, G4
- Kind: error
- Given: a request to inspect protected resources, or a proposed persistent change
- When: Dan declines, requests notes, or the execution plan changes materially
- Then: protected access and live mutations remain blocked until the correct separate approval exists
- Criteria: AC-5, AC-6, AC-7, AC-13
- Operator checks: none


### S-6: Watchlist at capacity while creators are still on probation
- Goals: G5, G6
- Kind: boundary
- Given: all watched creators are below 20 resolved Reels and operational budgets are full
- When: another selected Reel introduces a creator
- Then: the creator is registered as pending, prohibited backfill is deferred, and no protected creator is evicted or budget exceeded
- Criteria: AC-10, AC-11, AC-16
- Operator checks: none


### S-7: A job or delegated integration is interrupted
- Goals: G4, G6
- Kind: error
- Given: a restart or failed agent execution midway through a previously authorized job
- When: the workflow resumes or retries
- Then: state and approvals are preserved, no duplicate persistent effect occurs, and failure or successful recovery is reported
- Criteria: AC-7, AC-9, AC-12
- Operator checks: none


## Acceptance criteria


### AC-1: Credentialless boundary and corpus-gate behavior
- Goals: G1
- Scenarios: S-1, S-3
- Given: recorded successful and failing public-Reel acquisition fixtures including required and missing artifacts
- When: the candidate is evaluated against the corpus rules
- Then: incomplete/failed acquisition fails the gate and no Instagram account, cookies, or paid fallback is invoked
- Oracle: a single unsuccessful corpus case rejects the chain; no authenticated or paid method is selected
- Threshold: 100% successful cases required for gate acceptance
- Layer: integration
- Evidence: test
- Fixtures: recorded eligible Reel metadata/media manifests and explicit failures
- Environment: offline test runner without Instagram credentials
- Data: fixed recorded public test cases; real-world validation is OP-1


### AC-2: Selected Reels have explicit resolved outcomes
- Goals: G2
- Scenarios: S-1, S-2
- Given: successful recorded acquisitions with beneficial, duplicate, unsuitable and low-evidence ideas
- When: each selected Reel reaches evaluation
- Then: each receives an evidence-backed resolved outcome, even when no integration is recommended
- Oracle: zero silently abandoned selected Reels and at least one specific resolved outcome per acquired selected Reel
- Layer: e2e
- Evidence: test
- Fixtures: anonymized completed Reel/evaluation cases
- Environment: isolated test runner
- Data: recorded Reel and setup snapshots


### AC-3: Setup-aware claims support resolutions
- Goals: G2, G3
- Scenarios: S-1, S-2
- Given: current-setup fixtures containing matching, conflicting and absent project tools/capabilities
- When: the idea is evaluated
- Then: the decision distinguishes current facts from uncertainties and cites relevant evidence rather than presenting a generic summary as a recommendation
- Oracle: every reported factual setup claim is supported by the fixture; missing facts are marked uncertain rather than fabricated
- Layer: integration
- Evidence: test
- Fixtures: synthetic project profiles, setup snapshots and evidence links
- Environment: no live credentials or network
- Data: deterministic test inventory


### AC-4: Measured advantages are demonstrated; qualitative reasoning is retained
- Goals: G3
- Scenarios: S-1
- Given: numeric positive, numeric negative, and non-numeric improvement cases
- When: integration eligibility is evaluated
- Then: numeric claims without a valid baseline or positive verified test cannot be accepted as improvements; qualitative cases retain reasons rather than fabricated metrics
- Oracle: zero unsupported measured improvements approved by automation and zero invented numeric benchmarks in qualitative cases
- Layer: integration
- Evidence: test
- Fixtures: recorded baseline/comparison results and qualitative decisions
- Environment: isolated deterministic test
- Data: fixed experiment records


### AC-5: Separate scoped approval gates
- Goals: G4
- Scenarios: S-1, S-5
- Given: evaluation requiring privileged resources and/or a plan for durable changes
- When: no approval is given, or only evaluation is approved
- Then: access or mutation beyond the granted scope is denied; each request gives source, exact scope, and three Telegram choices
- Oracle: no access or durable mutation without the correct approval, and no evaluation approval authorizes persistent integration
- Layer: integration
- Evidence: test
- Fixtures: role/permission and simulated Telegram decision cases
- Environment: isolated permission-gate tests
- Data: synthetic approval records


### AC-6: Approved plan executes only within agreed scope
- Goals: G4
- Scenarios: S-1, S-5
- Given: approved and materially modified integration plans
- When: a delegated agent executes or attempts a deviation
- Then: only approved changes can proceed and material deviations pause for renewed authorization
- Oracle: zero unapproved persistent changes, and a complete trace links the change to the approved plan and verification result
- Layer: integration
- Evidence: trace
- Fixtures: synthetic plans, agent outcomes, and scope changes
- Environment: disposable target fixtures
- Data: recorded approvals


### AC-7: Execution produces verified, recoverable outcomes
- Goals: G4
- Scenarios: S-1, S-5, S-7
- Given: successful, failed, retried and rolled-back delegated tasks
- When: an authorized integration runs
- Then: success includes verification evidence; failed tasks report state and roll back where possible; replays cannot repeat the mutation
- Oracle: zero duplicate effects and no success report without verification evidence
- Layer: e2e
- Evidence: trace
- Fixtures: disposable project and global-change simulations
- Environment: sandbox runner
- Data: synthetic change records


### AC-8: Creator discovery and normal ingestion
- Goals: G5
- Scenarios: S-4
- Given: recorded creator history and subsequent new Reel publication times
- When: a selected Reel adds the creator and watchlist checks run
- Then: each retrievable eligible prior Reel is processed once, later checks ingest only new ones, and scheduled normal discovery meets the agreed window
- Oracle: all retrievable fixture Reels are covered without duplicates, and eligible normal new Reels are enqueued within about 24 hours unless a recorded resource deferral applies
- Threshold: approximately 24 hours under normal capacity
- Layer: e2e
- Evidence: test
- Fixtures: deterministic creator feeds and simulated clock
- Environment: isolated test
- Data: recorded public metadata fixtures


### AC-9: Idempotent recovery
- Goals: G5, G6
- Scenarios: S-4, S-7
- Given: repeat URLs, interrupted jobs, queued creator backfill, and duplicate event delivery
- When: the processing or integration system restarts/retries
- Then: each logical item and approved mutation remains unique and recoverable
- Oracle: zero duplicated integrations, approvals or Reel-processing effects
- Layer: integration
- Evidence: test
- Fixtures: persisted job snapshots and event replays
- Environment: disposable storage
- Data: synthetic events


### AC-10: Watchlist non-action and probation boundaries
- Goals: G5, G6
- Scenarios: S-4, S-6
- Given: resolved and pending Reel outcomes, with creators below, at and above 20 resolved evaluations
- When: screening, ranking and capacity management run
- Then: watched Reels may produce zero proposals; uncertain outcomes do not count toward probation; protected creators are not score-evicted
- Oracle: zero score-based evictions below 20 resolved Reels and zero pending/uncertain items counted as resolved
- Threshold: 20 resolved Reels before score-based eviction eligibility
- Layer: unit
- Evidence: test
- Fixtures: deterministic creator-score ledgers
- Environment: offline
- Data: synthetic creator outcomes


### AC-11: Resource and quota protection
- Goals: G6
- Scenarios: S-4, S-6
- Given: varied resource budgets, QuotaPulse provider selections, protected reserves and stale/unavailable telemetry
- When: manual and background Reel work compete for processing capacity
- Then: manual jobs have priority; background jobs defer rather than overspend; canonical QuotaPulse selection is respected where valid
- Oracle: zero configured-limit breaches and zero speculative expensive background agent jobs on stale/unavailable quota data
- Layer: integration
- Evidence: test
- Fixtures: deterministic quota/CPU/RAM/time traces and QuotaPulse expected decisions
- Environment: local test double; interface validation awaits DATA-001 and DATA-002
- Data: recorded or synthetic telemetry


### AC-12: Failure and resumption never hide state
- Goals: G6
- Scenarios: S-7
- Given: acquisition errors, failed agents, expired approvals and interrupted work
- When: processing resumes or exhausts safe retries
- Then: state is recoverable, jobs do not silently succeed, and any needed human decision is surfaced without exceeding resource limits
- Oracle: zero false success records or unauthorized retry side effects
- Layer: e2e
- Evidence: test
- Fixtures: deterministic injected failures
- Environment: isolated workers and storage
- Data: synthetic events and plan outcomes


### AC-13: Untrusted evaluation is isolated from private and live resources
- Goals: G3, G4
- Scenarios: S-5
- Given: a third-party tool with test probes for fake secrets, private project mounts and live configuration
- When: it is evaluated without separate privileged-test authorization
- Then: the process cannot read protected data or mutate the live setup
- Oracle: zero successful probe accesses or persistent live effects
- Layer: integration
- Evidence: test
- Fixtures: synthetic canary secrets, canary project files and denied-scope probes
- Environment: disposable test sandbox without real production mounts
- Data: synthetic canaries only


### AC-14: Project agents own and maintain reusable profiles
- Goals: G3
- Scenarios: S-1
- Given: a project with a compact generic root-level profile and a simulated material project change, plus a minor unrelated change
- When: its own project agent performs the changes and ITV subsequently reads project context
- Then: the project agent updates the profile during its material-change session; minor work causes no separate LLM documentation job; ITV reads but never rewrites the profile
- Oracle: materially changed facts are reflected by the owning project's agent, generic profile sections remain present, and zero ITV-owned profile mutations or independent minor-task profile jobs occur
- Layer: integration
- Evidence: test
- Fixtures: synthetic project repositories and agent task records
- Environment: isolated project fixtures
- Data: synthetic versioned profile changes


### AC-15: Current setup information is refreshed and bounded
- Goals: G3
- Scenarios: S-1, S-2
- Given: configured discovery roots, newly added relevant tools and projects, and decoy secret files
- When: a new Reel-processing batch begins and an evaluation requests a targeted detail
- Then: the current bounded setup inventory is refreshed once for the batch, relevant new resources are discoverable, and secrets and irrelevant locations are excluded
- Oracle: relevant fixture changes appear in evaluation evidence without scanning beyond authorized roots or indexing decoy secrets
- Layer: integration
- Evidence: test
- Fixtures: synthetic tools, skills, project profiles and secret canaries
- Environment: isolated directory tree
- Data: synthetic setup snapshots


### AC-16: Creator quality scores reflect realized value
- Goals: G5, G6
- Scenarios: S-4, S-6
- Given: a creator history of completed successful actions, pending proposals, rejected ideas and failed integrations with recorded resource usage
- When: ranking or eviction eligibility is computed
- Then: only completed/integrated/used successful actions count as positive outcomes; pending outcomes are excluded; valid resource-cost scores are preferred with a success-rate fallback where costs are unreliable
- Oracle: a pending or failed action never raises a creator's positive count; score choice follows the recorded evidence; eviction remains capacity-triggered and probation-safe
- Layer: unit
- Evidence: test
- Fixtures: deterministic creator history and resource ledger
- Environment: offline
- Data: synthetic resolved outcomes


### AC-17: Human-facing notifications respect the source and approval scope
- Goals: G2, G5
- Scenarios: S-1, S-4
- Given: one selected Reel and multiple watchlist findings with distinct proposed plans
- When: evaluation produces resolutions and daily notification is due
- Then: the selected Reel receives its own Telegram response; watchlist findings are grouped in a digest with separate proposal-level decisions
- Oracle: no selected-Reel response is omitted or digested away; no digest-level approval implicitly authorizes multiple plans
- Layer: e2e
- Evidence: test
- Fixtures: recorded message and approval cases
- Environment: isolated Telegram adapter
- Data: synthetic Reel outcomes


## Operator checks


### OP-1: Real public-Reel acquisition validation
- Goals: G1
- Scenarios: S-3
- Instructions: examine the agent's DATA-003 representative public-Reel corpus and the real per-item credentialless retrieval results from the intended environment; reject the candidate if any item or required artifact fails.
- Expected: the selected chain acquired all corpus items without accounts/cookies or required payment; each result contains sufficient information for downstream analysis and creator discovery.
- Sign-off: Dan


### OP-2: First real value-producing vertical slice
- Goals: G2, G3, G4
- Scenarios: S-1
- Instructions: submit a genuinely useful Reel, review the evidence-backed proposal, explicitly approve a bounded integration plan in Telegram, and inspect the resulting real verified change.
- Expected: the Reel yields a useful, grounded decision and at least one actually beneficial live integration is verified; approval and execution traces are intact.
- Sign-off: Dan


### OP-3: Qualitative / no-change judgments
- Goals: G3
- Scenarios: S-2
- Instructions: during project acceptance, review a representative sample of real Telegram resolutions against the actual setup, including qualitative recommendations, already-implemented or irrelevant ideas, and evidence-backed decisions not to integrate. Judge whether the system identified pertinent setup facts, applied sensible reasoning, and chose a useful outcome. Sign off only when satisfied; otherwise return failing examples for correction and reassessment.
- Expected: Dan explicitly confirms the reviewed decisions are sufficiently grounded, sensible and useful; an unsatisfactory sample prevents acceptance until corrected. No fixed numerical sample size or accuracy threshold is required.
- Sign-off: Dan


## Non-goals


- No Instagram Saved-collection access, logged-in browser automation, private-content access, or mandatory paid acquisition.
- No blanket standing permission to mutate the real environment.
- No independent full-time LLM agent repeatedly rewriting each project's profile; each project owns its generic PROJECT-PROFILE.md.
- No preservation of the previous repository architecture merely because it is already implemented.
- No requirement for every watched-creator Reel to produce an action.
- No indefinite raw-video archive; retain only outcome-appropriate evidence.
- Known acquisition gaps outside a representative passing corpus are limitations, not permission to introduce authenticated fallback.


## Hard invariants


- INV-1: acquisition never requires Instagram accounts/cookies or paid use (checked by AC-1 and OP-1)
- INV-2: every successfully acquired manually selected Reel is explicitly resolved; watchlist Reels may yield zero action (checked by AC-2, AC-10)
- INV-3: untrusted third-party code cannot access private projects, credentials or the live environment during unsanctioned tests (checked by AC-13)
- INV-4: measured benefits are not claimed without a baseline and actual positive evidence (checked by AC-4)
- INV-5: no persistent live mutation without approved bounded plan; material deviation requires fresh approval (checked by AC-5, AC-6)
- INV-6: normal background processing respects resource and quota bounds; no probation-protected watchlist eviction (checked by AC-10, AC-11)
- INV-7: retries, restarts and duplicate deliveries never duplicate persistent effects (checked by AC-9, AC-12)
- INV-8: projects' own agents maintain generic root PROJECT-PROFILE.md files on material changes; ITV reads but does not centrally rewrite them or create standalone LLM maintenance runs (checked by AC-14)


## Trade-offs


None


## Priority


G3 > G2 > G4 > G1 > G6 > G5. G1 remains a mandatory prerequisite and INV-1/other invariants remain non-negotiable regardless of rank.


## Authority


- Autonomous: choice of implementation details, low-cost evidence gathering, isolated experiments within scope, deterministic inventory updates, tests and delegated work already within an approved plan.
- Ask Dan: new/changed product outcomes or test standards, authentication boundary changes, paid operations, privileged evaluation, persistent integration and material scope deviations.
- Retries: two independent safe attempts, then diagnose/escalate.
- Stop a failed approach when: the same acceptance failure persists after safe retries; always stop immediately on a failed acquisition-corpus gate or security-boundary violation.
- Blocker: a user-owned choice, missing critical runtime evidence, failed mandatory acquisition gate, lack of scoped privilege, or demonstrated inability to meet a hard invariant.
- Channel: Telegram (for runtime approvals and blockers); this ChatGPT grill (for product/design decisions).


## Change history


| Rev | Date | Change | Rationale | Impact | Approved by | Supersedes |
|---|---|---|---|---|---|---|
| 1 | 2026-11-02 | First approved contract drawn from earlier grill decisions | Introduce format 2 contract and real acceptance gates | All goals, scenarios and criteria | Dan | — |
| 2 | 2026-11-03 | Mechanical wording only: invariants end on their check reference; the trade-off sentence moved to Non-goals; AC-7 listed under S-1 | Maestro's validator could not read revision 1 | No target, criterion, threshold or scope changes | Dan | Revision 1 |


## Retired ids


None.
