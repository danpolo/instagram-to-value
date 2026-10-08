# Instagram to Value — Implementation Plan (agent-facing)

**Read first, in this order:** `CONTEXT.md`, then `docs/adr/`, then this plan. ADRs govern intent where they disagree with this plan. `PROJECT-BRIEF.md` records the product outcome and immutable constraints. Do not inherit the old GitHub implementation as architecture; inspect it only if the current agent has a concrete reason to reuse independently validated components.

**This repository already contains the prior attempt** (`scripts/`, 374 passing tests). §6 maps it onto the phases below — read it before writing a new module.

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
- **Screening and evaluation:** Use cheaper relevance screening for watched Reels, then test promising ideas against the actual setup. Never classify uncertain cases as confidently irrelevant.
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

## 6. Current repo state (aligned 2026-10-08)

The new build lives in this repository, alongside the prior attempt; nothing old is deleted up front. The prior attempt's plan is archived at `docs/archive/2026-08-25-PLAN-prior-attempt.md` (old docstrings that cite "PLAN.md sec N" mean that file). This section is an inventory, not architecture: the ADRs and §1–§5 govern, and an old module is reused only when a phase has a concrete reason and the module satisfies every invariant it touches.

**Live services:** do not start `itv-bot` / `itv-worker`; they run the cookie-based pipeline.

**Test gate:** `pytest -q` from the repo root collects the old suite under `scripts/test_*.py` (374 passed, 2.4 s, no network). New modules add their tests under `tests/`. The old suite stays green until a phase deliberately retires the module it covers, in the same change.

| Prior-attempt module | What it does today | Phase it bears on | Status under the new design |
|---|---|---|---|
| `scripts/fetch.py`, `scripts/discover_account.py`, `scripts/scan_carousel.py` | yt-dlp / gallery-dl fetch and account backfill **using `~/.config/instagram/cookies.txt`** | `02`, `13` | **Violates I1 / ADR 0003. Must not be reused or called.** Retire when `02` lands a credentialless chain. |
| `scripts/quota_router.py` | Reads the QuotaPulse bridge (`~/projects/QuotaPulse/bridge/bridge.py`, `GET /usage`) and picks the quota with the largest weekly `pace_delta` | `01` (DATA-001), `04` | Evidence for DATA-001, not proof: `04` must confirm the sign/semantics against QuotaPulse's own source (I8) |
| `scripts/agents_lib.py` | Headless claude / codex / agy invocation with JSON-shaped output | `01` (DATA-002), `05`, `08` | Reuse candidate for agent invocation; ADR 0004 still requires routing to the target project's own agent |
| `scripts/telegram_bot.py`, `scripts/telegram_notify.py` | Allowlisted Telegram intake, `/pending`, per-action Approve/Skip buttons | `03`, `07`, `15` | Reuse candidate. Approve/Skip lacks ADR 0001's Approve-with-notes and bounded-plan unit. Lesson in `tasks/lessons.md`: free-text replies must be keyed by `message_id` |
| `scripts/worker.py`, `scripts/jobs_lib.py` | File-queue job runner (`jobs/{queued,running,done,failed}`) | `03` (I9) | Reuse candidate for durable state; currently wired to the cookie fetch |
| `scripts/extract.py`, `asr_*.py`, `ocr_*.py`, `reconcile.py` | ASR / OCR extraction from downloaded media | `02` (artifact contract), `05` | Reuse candidate downstream of acquisition; CPU-only machine, no GPU |
| `scripts/interpret.py`, `resolve_tools.py`, `enrich.py`, `explain.py`, `staging_lib.py` | Turns extracted content into staged proposals | `05` | Not setup-aware (no project profiles or inventory); reference only |
| `scripts/benchmark.py`, `benchmarks_lib.py` | draft → run → judge benchmark gate in a throwaway dir, quota-routed | `05`, `06` (I12) | Partial I12 evidence. A throwaway dir is **not** I4 isolation |
| `scripts/install_artifact.py`, `scripts/actions/` | Applies approved actions with path-allowlist checks | `08` | Conflicts with ADR 0004 (ITV writes directly) — reference only |
| `scripts/scrape_lab_artifacts.py`, `artifacts/`, `pages/` | Unrelated lab-scraper catalog | — | Out of scope |

**Not yet present anywhere:** credentialless acquisition (`02`), a representative corpus, setup inventory and `PROJECT-PROFILE.md` reader (`05`, `11`), disposable isolation (`06`), the bounded integration-plan ledger (`07`), and the delegated executor (`08`).

**Live-data paths an implementer must never write:** `jobs/`, `staging/`, `media/`, `out/`, `logs/`, `config/`, `state/`, `extracted/`.
