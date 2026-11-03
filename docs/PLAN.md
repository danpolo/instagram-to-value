# Instagram to Value — Current implementation handoff

**Status:** Product contract `docs/GOALS.md` Format 2, revision 1 approved by Dan on 2026-11-02. Design decisions closed on 2026-11-03. Implementation and server-side evidence collection have **not** been performed by this grilling session.

**Read first:** `docs/GOALS.md` (immutable approved product contract), `CONTEXT.md`, the four ADRs in `docs/adr/`, `PROJECT-BRIEF.md`, then this plan, and `AGENT-DATA-REQUEST.md` when collecting evidence.

## Current execution order and hard gates

1. **Evidence before guesswork:** Complete `01-runtime-evidence`, returning `server-report.local.md` for DATA-001/002. Inspect the actual QuotaPulse selection interface, agent runners, project roots, server isolation, Telegram adapter and privileges without copying secrets.
2. **Acquisition is a hard stop:** Run DATA-003 / `02-acquisition-gate` on a reproducible varied corpus. The selected free credentialless chain must retrieve **100% of the representative corpus** with sufficient Reel/creator information. A failing case blocks adoption of that chain. No Instagram account, session, cookies, paid fallback, or lowered gate.
3. **Prove selected-Reel value before expanding:** Build phases `03`–`10` in their dependency order and demonstrate one real manually submitted Reel progressing from acquisition through grounded evaluation and bounded Telegram approval to a verified beneficial integration. The existing GitHub `main` implementation is a prior attempt, not a mandatory architectural foundation.
4. **Only then extend creator coverage:** Phases `11`–`16` complete project-owned profiles, user-confirmed rollout, watchlist ingestion, screening, digest, and recovery. All watches remain budgeted behind manually submitted Reels.
5. **Scope and evidence rules:** Manual Reels always research credible alternatives; watched-creator Reels search alternatives selectively. Multimodal understanding is adaptive. Partial automation qualifies when substantial value is automated despite remaining manual steps. Manual-only advice and currently infeasible ideas are closed, not turned into user actions or future-monitoring backlogs. A new service/repository can be proposed if justified; creation still requires a scoped plan and explicit approval.

## Contract-to-phase traceability

The phase IDs in this table **reference the original 01–16 phase definitions preserved below**; this is a traceability index, not a second set of phase definitions. Each phase's original `Depends on` and `Done when` fields remain authoritative. Turn its named AC/OP criteria into runnable evidence; don't claim completeness just because implementation code exists.

| Existing phase | Serves | Criteria / checks to advance | Contribution |
|---|---|---|---|
| `01-runtime-evidence` | G1, G3, G4, G6 | AC-1, AC-11, AC-13, AC-15 | enabling |
| `02-acquisition-gate` | G1 | AC-1, OP-1 | direct |
| `03-selected-intake` | G2; G5 | AC-2, AC-9, AC-17 | G2: direct; G5: enabling |
| `04-quota-adapter` | G6 | AC-11 | direct |
| `05-setup-evaluation` | G2, G3 | AC-2, AC-3, AC-4, AC-15, OP-3 | direct |
| `06-safe-experiments` | G3, G4 | AC-13, AC-5 | G3: direct; G4: enabling |
| `07-approval-ledger` | G4 | AC-5, AC-6 | direct |
| `08-agent-executor` | G4 | AC-6, AC-7, AC-9 | direct |
| `09-operator-gates` | G1, G3, G4 | OP-1, OP-2, OP-3, AC-5 | operator sign-off and authorization |
| `10-first-value` | G2, G3, G4 | AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, OP-2, OP-3 | direct |
| `11-profile-tooling` | G3 | AC-14, AC-15 | direct |
| `12-profile-rollout` | G3 | AC-14, AC-15 | operator selection; agent execution |
| `13-watchlist-ingestion` | G5 | AC-8, AC-9 | direct |
| `14-screening-capacity` | G5, G6 | AC-10, AC-11, AC-16 | direct |
| `15-digest-retention` | G2, G5 | AC-17, AC-12 | direct |
| `16-recovery-release` | G2, G4, G5, G6 | AC-9, AC-11, AC-12, AC-13 | direct |

## Ownership and acceptance checkpoints

- **Agent-owned:** `01`–`08`, `10`–`11`, `13`–`16`. The agent gathers evidence, authors code/tests, performs isolated experiments, runs delegated changes within approved scope, verifies results, prepares risk/rollback proposals and resumes failures safely.
- **Operator-owned:** `09-operator-gates` and `12-profile-rollout` **only**. Phase 09 is an umbrella for user-held credentials/permissions, Telegram evaluation/integration approvals and Dan's GOALS OP-1/OP-2/OP-3 sign-offs. The OP-1 acquisition-corpus sign-off occurs when phase 02 produces evidence (not after all phase 09's later approval work); OP-2 and OP-3 occur at the relevant first-value/acceptance gates. Phase 12 is Dan's decision about which projects to onboard; actual profile edits remain agent work.
- **Never infer operator approval:** No persistent live change, new repository/service, shared CLI/skill install, or live configuration change without Telegram approval of the bounded integration plan. Privileged experiments require their own separate approval. A material plan deviation requires renewed approval. No paid operations without explicit authorization.
- **Blocked evidence remains blocked:** DATA-001/002/003 have no validated runtime reports in this handoff. The approved GOALS contract's actual QuotaPulse/runtime baseline is therefore still open; do not invent it. A failed acquisition test returns evidence and a blocked branch to the grill, not a workaround.

---

## Preserved implementation plan (earlier phase definitions)

# Instagram to Value — Implementation Plan (agent-facing)


**Read first, in this order:** `CONTEXT.md`, then `docs/adr/`, then this plan. ADRs govern intent where they disagree with this plan. `PROJECT-BRIEF.md` records the product outcome and immutable constraints. Do not inherit the old GitHub implementation as architecture; inspect it only if the current agent has a concrete reason to reuse independently validated components.


**Delivery strategy:** Prove one real Telegram-selected Reel end to end before building automated creator discovery. Tool selections, storage design, exact profile headings, retention TTLs, and validation mechanics are agent decisions unless they violate an invariant or reveal a consequential unresolved trade-off.


## 1. Invariants — do not break these


| # | Invariant | Enforced where |
|---|---|---|
| I1 | Instagram acquisition requires no Instagram login, accounts, credentials, browser cookies, or saved collection access. Only free, currently usable credentialless options qualify. | Acquisition adapters and tests |
| I2 | The representative acquisition corpus must pass 100%. Any failure blocks approval of the selected acquisition chain; report evidence and return that choice to the grill. Never add authenticated access silently. | Acquisition validation gate |
| I3 | Every Telegram-selected Reel must reach at least one resolved, evidence-backed actionable outcome, including an explicit reasoned decision not to integrate. Watchlist Reels may legitimately generate zero actions. | Evaluation state machine and tests |
| I4 | Untrusted external code runs only in disposable isolation without live secrets, private project mounts, or sensitive server files. Privileged evaluation needs a separate scoped Telegram request (Approve / Decline / Approve with notes) showing the source link and requested access. | Sandbox and permission service |
| I5 | No persistent live mutation from a Reel without approval of one bounded integration plan. Material plan changes need renewed approval; approval for evaluation does not authorize integration. | Approval ledger and execution gate |
| I6 | Project-specific work goes to agents operating in the relevant project; global installations and shared configurations go to appropriately scoped agents. ITV coordinates, verifies, and recovers. | Agent dispatcher |
| I7 | A project's agents own root `PROJECT-PROFILE.md`. ITV reads it, may inspect current state read-only, and does not centrally rewrite the profile. | Setup inventory and onboarding |
| I8 | Minimize agent subscription usage: reuse QuotaPulse's canonical AGY/Codex/Claude weekly-pace selection and preserve quota for other projects. Manual Reels outrank background watches; stale telemetry must not trigger speculative expensive background work. | Quota scheduler |
| I9 | Deterministic idempotency applies to URL normalization, retries, creator backfills, daily checks, approvals, integration tasks, and resumed jobs. Retries must not cause duplicate actions. | State store and workers |
| I10 | Watchlist eviction occurs only when operational budgets are constrained; a creator with fewer than 20 *resolved* Reels is protected. Confident evidence-backed cheap rejections count; ambiguous pending screenings do not. | Creator scoring and admission |
| I11 | Keep only the retention tier justified by outcome. Raw videos expire by default, while decisions, test evidence, approvals, and applied changes stay recoverable as appropriate. Do not retain secrets. | Artifact lifecycle |
| I12 | For measurable improvements, record the baseline, test procedure, and result before proposing integration; for non-measurable benefits, preserve explicit qualitative justification. | Evaluation evidence |


## 2. Module map


- **Acquisition adapter:** Discover and retrieve eligible Reel/profile media and metadata. Never handle Instagram credentials.
- **Telegram intake / notification:** Accept selected URLs; deliver replies, digests and scoped approvals. Never bypass approval gates.
- **Reel state / artifact store:** Preserve identifiers, outcomes, evidence, retries and outcome-tier retention. Never turn storage into an indefinite raw-video archive.
- **Setup inventory:** Refresh low-cost inventory at each processing batch, read project-owned profiles and inspect relevant live state read-only. Never duplicate project-owned maintenance.
- **Quota planner:** Consume, not reproduce, QuotaPulse selection logic; account for CPU/RAM/time and protected agent quota.
- **Screening and evaluation:** Use cheaper relevance screening for watched Reels, then test promising ideas against the actual setup. Relevance requires a concrete agent-executable idea (including a one-time prompt) or feasible conversion of a manual procedure to a script, skill, or automated workflow. Manual-only self-improvement advice with no useful automation path is irrelevant and must not generate user-action tasks or positive creator-score credit; manually selected Reels still receive an evidence-backed no-change response. Preserve the separate privileged-evaluation and persistent-integration approval gates. Never classify uncertain cases as confidently irrelevant.
- **Experiment sandbox:** Execute untrusted tools in disposable isolation with an explicit privilege request when isolation is insufficient.
- **Approval ledger / executor:** Scope plan permissions, dispatch approved changes to target agents, verify outcomes and roll back failures.
- **Watchlist worker:** Backfill once, check daily, deduplicate, score, retain, queue or evict as capacity requires.


## 3. Build phases


| id | Phase | Depends on | Done when | Who |
|---|---|---|---|---|
| `01-runtime-evidence` | Collect environment, QuotaPulse and agent-runner facts from `AGENT-DATA-REQUEST.md` | — | the server report answers DATA-001 and DATA-002 with paths, commands, versions and redacted evidence; no secret copied into report | agent |
| `02-acquisition-gate` | Compare existing credentialless tools and validate a real varied Reel corpus | `01-runtime-evidence` | DATA-003 lists each test Reel, candidate chain, artifacts, errors and observed success; all corpus cases pass I1/I2 or the phase is blocked and reported back, without authenticated fallback | agent |
| `03-selected-intake` | Telegram-selected URL intake, normalization, durable state and per-Reel response | `02-acquisition-gate` | A Reel URL enters acquisition exactly once; replay/restart does not duplicate processing; explicit failure is recoverable (I3/I9) | agent |
| `04-quota-adapter` | Integrate QuotaPulse and basic protected-reserve scheduling | `01-runtime-evidence` | Selection on recorded fixture states matches QuotaPulse; protected-reserve and stale-data cases defer optional background work, and manual jobs outrank watches (I8) | agent |
| `05-setup-evaluation` | Pilot project profile reader, fresh setup inventory, extraction, relevance/evaluation outcomes | `03-selected-intake`, `04-quota-adapter` | On a real Reel, produce traceable extracted claim(s), relevant live baseline or documented limitation, and a concrete decision/action without inventing benchmarks (I3/I7/I12) | agent |
| `06-safe-experiments` | Disposable untrusted-code execution and privilege-request gate | `05-setup-evaluation` | Tests demonstrate no access to live secrets/private project mounts; any privileged attempt pauses for scoped Telegram authorization with three required actions (I4) | agent |
| `07-approval-ledger` | Distinct privileged-test and bounded integration-plan approvals | `03-selected-intake`, `06-safe-experiments` | Approve/Decline/Approve-with-notes, expiry/stale decision, plan-scope and material-deviation tests pass; no unauthorized mutation (I4/I5) | agent |
| `08-agent-executor` | Route approved work to project/global agents; verify and recover | `07-approval-ledger` | A scoped plan is executed once with verification evidence; failed integration rolls back where feasible; material deviation halts for renewed approval (I5/I6/I9) | agent |
| `09-operator-gates` | Provide only credentials/console permissions that cannot be delegated, respond to privileged-test requests, and approve or decline real bounded integration plans | `07-approval-ledger`, `08-agent-executor` | Bot works with operator-provisioned access; at least one relevant real approval is recorded in Telegram and can be audited, without exposing credentials in artifacts | operator |
| `10-first-value` | End-to-end vertical slice acceptance | `02-acquisition-gate`, `03-selected-intake`, `04-quota-adapter`, `05-setup-evaluation`, `06-safe-experiments`, `08-agent-executor`, `09-operator-gates` | One real selected Reel receives an evidence-backed outcome; at least one genuinely beneficial Reel-derived proposal receives explicit operator approval and produces a verified live change through its target agent; negative outcomes remain explainable. No simulated approval counts as live acceptance (I1–I9, I12) | agent |
| `11-profile-tooling` | Deliver root `PROJECT-PROFILE.md` contract, reusable one-time setup skill, agent-instruction placement guidance, and deterministic validation | `10-first-value` | Pilot project has a valid useful profile; another project's agent can bootstrap one from the same skill; material updates modify it in-session; minor tasks do not launch profile jobs (I7) | agent |
| `12-profile-rollout` | Coordinate adoption of the reusable setup mechanism across the user's projects | `11-profile-tooling` | Operator confirms desired project set is onboarded, allowing agents to perform the actual edits; exceptions are recorded without requiring operator to hand-author profiles | operator |
| `13-watchlist-ingestion` | First-discovery backfill, ~daily new-Reel checks, retry/resume and deduplication | `10-first-value` | Watched creator backfills retrievable Reels once; later runs process only newly found Reel IDs; repeat and restart tests add zero duplicates; normal discovery latency is within about 24 h when resources allow (I1/I9) | agent |
| `14-screening-capacity` | Cheap evidence-backed screening, QuotaPulse-aware budgeting, creator scoring, probation, queueing and conditional eviction | `04-quota-adapter`, `13-watchlist-ingestion`, `12-profile-rollout` | Cases for 20 resolved Reels, uncertain outcomes, resource-cost scoring with success-rate fallback, only-at-capacity eviction and queue-on-full are automated and pass (I3/I8/I10) | agent |
| `15-digest-retention` | Daily watched-creator digest, per-proposal action controls, and outcome-tier media retention | `07-approval-ledger`, `13-watchlist-ingestion` | Manual results remain individual; watch findings appear in a digest, each action has an independent approval scope; retention/cleanup tests preserve required evidence (I5/I11) | agent |
| `16-recovery-release` | Metrics, interrupted-run replay, security regression and operational checks | `11-profile-tooling`, `14-screening-capacity`, `15-digest-retention` | Forced restart, storage cleanup, failing acquisition, rejected approval, expired approval, quota depletion, and tool-install failure tests pass with no hidden mutation, duplicate actions, or quota overspend | agent |


**Order and gates:** Work on `03`–`08` may proceed in parallel where dependencies permit. `02` is a hard stop for acquisition design; do not silently weaken its acceptance criterion. Phase `10` is the initial value milestone; automatic watching begins only afterward. The two operator phases are *only* the previously agreed human-only actions, not additional manual coding.


## 4. Out of scope


- Reusing the old GitHub implementation by default or preserving its architecture.
- Any Instagram account, cookie, logged-in browser workflow, Saved-folder automation, or paid required scraping service.
- Buying infrastructure or subscriptions to make acquisition succeed.
- Silent persistent changes; standing blanket authorization for classes of changes.
- Unrestricted server scans, storing credentials in summaries, or long-lived untrusted code execution.
- Independent LLM agents repeatedly rewriting every project profile.
- Full watchlist automation before a proven manual-Reel value-producing flow.


## 5. Evidence blockers and acceptance boundaries


Read `AGENT-DATA-REQUEST.md` before implementing adapters that need private local evidence. DATA-001 and DATA-002 constrain the QuotaPulse/agent/runtime integrations. DATA-003 is a **non-negotiable credentialless acquisition gate**. When a request cannot be satisfied, report exact request ID, attempts and failure; continue only independent phases. The only reason to reopen the grill is a consequential trade-off or a failure of a previously agreed hard gate, not ordinary engineering choices.


## Agreed scope clarification (2026-11-02)
During relevance evaluation, consider one-time executable agent prompts and feasible adaptations of manual techniques into scripts, skills, or automated workflows. Purely manual advice without useful automation is not an implementation action; it receives an explicit no-change reply when selected manually, and no action when sourced from a watchlist. Such cases do not add positive creator-score evidence. All existing privilege and persistent-change approval boundaries remain in force.


Design clarification: Partial automation is eligible when its benefit is meaningful, even if recurring manual work remains.


Reel interpretation decision (2026-11-02): Use adaptive multimodal interpretation. Extract economical speech/caption evidence first, but inspect visual demonstrations or frames whenever text may omit actionable code, configuration, screens or diagrams, or when completeness cannot be established. Record relevant evidence and gaps. Avoid automatically running costly full video analysis for every watched Reel; manually selected Reels still require a grounded resolution. Implementation agent chooses signal extraction mechanics subject to credentialless acquisition and resource limits.


Alternative-comparison decision (2026-11-02): For every manually submitted Reel with a concrete technical idea, evaluate relevant competing approaches rather than only the named solution. Present grounded comparison and recommend the best fit for the user's actual setup, including an alternative if superior. Record when no viable alternatives are found. For watched-creator Reels, search alternatives selectively when the featured option is unsuitable or there is evidence of materially better options; preserve cheap screening and quota budgets. Searching alone neither authorizes paid services nor persistent integration.


Design: Close ideas that cannot be implemented now. No periodic follow-up or dependency monitoring. A user-selected Reel gets a reasoned disposition; creator-watchlist findings may be discarded with no action.


New-project integration scope (2026-11-03): When a Reel-derived improvement warrants an independent utility, service, script or repository rather than modification of an existing project, the proposal may specify creation of a new project. The bounded plan must justify the independent boundary, identify resources, risks, verification and rollback, and receive the same explicit Telegram approval as every other persistent integration. Dispatch setup and execution to an appropriately scoped agent. Have the new project's own agent establish and maintain the generic PROJECT-PROFILE.md contract. Do not create unrelated stand-alone products or bypass approvals.
