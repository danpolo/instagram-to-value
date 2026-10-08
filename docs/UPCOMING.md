# Upcoming Work — Plain-English Guide

**Auto-generated from `docs/ROADMAP.md` + `.orchestrator/state.json` by `scripts/gen_upcoming.py` — do not hand-edit.** This is the human-facing companion to the machine `docs/ROADMAP.md` and the `docs/dependency_map.md` graph: it explains *what* each pending task does, *why* it should help, and *what (if anything) you need to do*. Jargon is explained inline and in the [Glossary](#glossary) at the bottom.

_16 pending task(s). Completed work lives in `docs/PROJECT.md`, not here._

## At a glance

| Task | What | Status | Effort | Your move |
|---|---|---|---|---|
| **01-runtime-evidence-followups** | Review follow-ups of 01-runtime-evidence | 🔵 Ready to run | ? | — |
| **02-acquisition-gate** | Acquisition gate: compare credentialless tools and validate a varied public Reel corpus (DATA-003) | ⏸️ Held | ? | — |
| **03-selected-intake** | Telegram-selected URL intake, normalization, durable state and per-Reel response | ⏸️ Held | ? | — |
| **04-quota-adapter** | QuotaPulse adapter with protected-reserve scheduling; manual Reels outrank watches | 🔵 Ready to run | ? | — |
| **05-setup-evaluation** | Profile reader, fresh setup inventory, claim extraction and evaluation outcomes | ⏸️ Held | ? | — |
| **06-safe-experiments** | Disposable untrusted-code execution and the privilege-request gate | ⏸️ Held | ? | — |
| **07-approval-ledger** | Approval ledger: privileged-test and bounded integration-plan approvals | ⏸️ Held | ? | — |
| **08-agent-executor** | Route approved plans to project and global agents; verify and recover | ⏸️ Held | ? | — |
| **09-operator-gates** | Operator gates: provision bot access, answer privileged-test requests, approve real plans | ⏸️ Held | ? | — |
| **10-first-value** | First value: one real selected Reel end to end, with an approved verified live change | ⏸️ Held | ? | — |
| **11-profile-tooling** | PROJECT-PROFILE.md contract, one-time setup skill, placement guidance, deterministic validation | ⏸️ Held | ? | — |
| **12-profile-rollout** | Roll out the profile setup across Dan's projects | ⏸️ Held | ? | — |
| **13-watchlist-ingestion** | Watchlist: first-discovery backfill, ~daily new-Reel checks, retry/resume, dedup | ⏸️ Held | ? | — |
| **14-screening-capacity** | Cheap screening, quota-aware budgeting, creator scoring, probation and conditional eviction | ⏸️ Held | ? | — |
| **15-digest-retention** | Daily watched-creator digest, per-proposal controls, outcome-tier retention | ⏸️ Held | ? | — |
| **16-recovery-release** | Metrics, interrupted-run replay, security regression and operational checks | ⏸️ Held | ? | — |

## 01-runtime-evidence-followups — Review follow-ups of 01-runtime-evidence

**Status:** 🔵 Ready to run — Deps are met; Maestro can run this autonomously.

**Effort:** ?  
**Depends on:** 01-runtime-evidence ✅ (done)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Follow-up fixes to the server report (not published).

**Where it fits.** Later phases build on those facts.

<details><summary>📖 Terms in this task</summary>

- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 02-acquisition-gate — Acquisition gate: compare credentialless tools and validate a varied public Reel corpus (DATA-003)

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 01-runtime-evidence ✅ (done)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Before ITV relies on any tool to download Reels, this task tries several existing free tools that need no Instagram account or cookies. It runs each one against a real, varied set of public Reels (different creators, lengths, and formats). For every Reel it records which tool chain was tried, which files came back (video, audio, caption), what errors appeared, and whether the download actually worked. All of this goes into DATA-003. A chain is accepted only if it gets every Reel in the set. If none does, the phase stops and the result comes back to Dan. It never quietly falls back to logging in, because the old cookie-based approach is exactly what ADR 0003 ruled out.

**Where it fits.** This is the acquisition validation gate at the very front of the pipeline. Every later step depends on the chain it picks: intake of a selected reel (phase 03), setup-aware evaluation, the first-value slice (phase 10), and later watched-creator ingestion. Once it passes, the cookie-based scripts/fetch.py path can be retired. It's on hold for now because it sends real requests to Instagram from the server's IP address, and it isn't part of the current pilot.

<details><summary>📖 Terms in this task</summary>

- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Acquisition validation gate** — the chosen credentialless chain must acquire every reel of the representative corpus before it is accepted.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 03-selected-intake — Telegram-selected URL intake, normalization, durable state and per-Reel response

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 02-acquisition-gate ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This task builds the front door for Reels Dan picks himself. When Dan sends a Reel link to the Telegram bot, ITV cleans the link up into one standard form, so the same Reel shared with different tracking bits or formats counts as one Reel. It saves that Reel's status to disk and replies to Dan about that specific Reel. Saving state means a crash, restart or repeated Telegram message never processes the same Reel twice, and a failure is recorded so it can be retried instead of being silently lost. It is on hold for now: ITV's bot login is currently shared with the maestro controller, and two programs reading the same bot's messages interfere with each other. Before this intake starts reading Telegram, Dan needs to choose between one reader that hands each message to the right program and a separate bot for maestro.

**Where it fits.** This is the first step of the ITV pipeline. It turns a message from Dan into a Selected reel, then passes each one exactly once to the Credentialless acquisition chain that phase 02's Acquisition validation gate has approved. Every later stage depends on it: identifying the Watched creator, evaluating the Reel against Dan's setup, and proposing an Actionable outcome. Where possible it reuses the existing scripts/telegram_bot.py and scripts/jobs_lib.py. Those are risky files, so any change to them goes to Dan first.

<details><summary>📖 Terms in this task</summary>

- **Credentialless acquisition** — retrieving Instagram content with no Instagram account, login, credentials, cookies or session.
- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Acquisition validation gate** — the chosen credentialless chain must acquire every reel of the representative corpus before it is accepted.
- **Actionable outcome** — a concrete next step derived from a reel; every selected reel needs at least one.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 04-quota-adapter — QuotaPulse adapter with protected-reserve scheduling; manual Reels outrank watches

**Status:** 🔵 Ready to run — Deps are met; Maestro can run this autonomously.

**Effort:** ?  
**Depends on:** 01-runtime-evidence ✅ (done)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This task builds the first piece of the new `itv/` package: a small scheduler that reads QuotaPulse, the tool that tracks how much of Dan's AI subscription quota is left, and decides whether an agent job runs now or waits. It keeps a protected reserve of quota. When quota is low, or the QuotaPulse reading is stale or missing, optional background work such as screening a watched creator's new Reels is put off. A Reel Dan sends himself (a selected reel) always goes ahead of watch jobs and never waits behind one. Without this, background screening could quietly use up the quota Dan needs for the Reels he actually cares about, and that is exactly what invariant I8 forbids.

**Where it fits.** It sits in front of every agent call ITV makes, in setup-aware evaluation and later in watched-creator screening, and decides which job gets quota and when. It takes QuotaPulse's own choice of what to run as given, as phase 01's DATA-001 evidence requires, and it uses `scripts/quota_router.py` without changing it. Later phases that call agents, especially the daily watched-creator ingest after phase 10, depend on this gate to keep background work from crowding out Dan's manual Reels.

<details><summary>📖 Terms in this task</summary>

- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 05-setup-evaluation — Profile reader, fresh setup inventory, claim extraction and evaluation outcomes

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 03-selected-intake ⏳ (still pending), 04-quota-adapter ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This task makes ITV actually think about a Reel instead of just collecting it. It pulls the specific claims out of the Reel's transcript and on-screen text (for example 'tool X makes your agent 3× faster'), keeping a link to where each one came from. It then looks at what Dan really has right now, by reading a pilot project's Project profile and taking a fresh read-only snapshot of his tools and configs. It finishes with a concrete decision, which can be a reasoned 'don't integrate'. Today's prior attempt turns Reels into proposals without knowing Dan's setup. This task replaces that guesswork with Setup-aware evaluation. Where a claim can be measured, it records Dan's current baseline. Where it can't, it says so plainly instead of making up numbers.

**Where it fits.** It sits right after intake (03), which gives it a Selected reel's acquired media exactly once. It also depends on the quota adapter (04), so its agent calls spend subscription quota in line with QuotaPulse. The claims, baselines and decision it produces are the Actionable outcome every Selected reel must reach (I3). That outcome is what the sandboxed experiments (06) and the approval ledger (07) work from next. It only reads Project profiles and never rewrites them (ADR 0002 / I7). It is the first step toward the phase-10 'first value' milestone.

<details><summary>📖 Terms in this task</summary>

- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Actionable outcome** — a concrete next step derived from a reel; every selected reel needs at least one.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **Project profile** — a project's own root `PROJECT-PROFILE.md`, maintained by its agents and read by ITV.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 06-safe-experiments — Disposable untrusted-code execution and the privilege-request gate

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 05-setup-evaluation ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Reels often point at outside tools (GitHub repos, install scripts, CLI utilities), and ITV needs to actually run them to judge whether they help. This task builds a throwaway sandbox where that untrusted code runs with no access to your real API keys, tokens, private project folders or sensitive server files. When the sandbox isn't enough to test something properly (say a tool needs real credentials or system-level access), ITV stops and sends you a Telegram request. The request shows the source link and exactly what access is being asked for, with three buttons: Approve, Decline, or Approve with notes. It's done when tests prove the sandbox can't reach secrets or private mounts, and that every privileged attempt pauses for your decision instead of going ahead on its own.

**Where it fits.** This is the 'try it for real' stage that comes after 05-setup-evaluation decides an idea from a Selected reel is worth testing against your actual setup. Hands-on experiments in the Measured evaluation run inside this sandbox, so ITV can reach an evidence-backed Actionable outcome without putting your machine at risk. It also feeds 07-approval-ledger, which records these privileged-test approvals and keeps them separate from the later approval needed to make permanent changes to a project (ADR 0001).

<details><summary>📖 Terms in this task</summary>

- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Actionable outcome** — a concrete next step derived from a reel; every selected reel needs at least one.
- **Measured evaluation** — a comparison against Dan's current baseline for an objectively measurable claim.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 07-approval-ledger — Approval ledger: privileged-test and bounded integration-plan approvals

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 06-safe-experiments ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This builds ITV's record of everything Dan has said yes or no to, and the rules that stop anything happening without the right yes. It keeps two kinds of approval separate. One is permission for a single risky test that needs more access than the sandbox gives. The other is permission for one bounded integration plan that would change a live project. Each Telegram request offers Approve, Decline or Approve-with-notes. Approvals expire or go stale, so an old or out-of-date yes can't be reused. If the actual work drifts materially from the approved plan, a fresh approval is needed. This matters because ITV will be running untrusted ideas from Reels against Dan's real setup. Without this, a yes to 'try this tool' could quietly turn into 'install it into my project'. The phase is only done when tests show no change can happen without matching approval.

**Where it fits.** It sits between evaluation and action. Phase 06's sandbox raises privilege requests and phase 05's Measured evaluation proposes changes, and this ledger is what turns them into scoped, recorded approvals. Phase 08's agent executor will only run plans the ledger marks as currently approved and in scope, and it halts for renewed approval if the work deviates. Later, phase 15's daily watched-creator digest reuses the ledger so each proposed action gets its own approval.

<details><summary>📖 Terms in this task</summary>

- **Measured evaluation** — a comparison against Dan's current baseline for an objectively measurable claim.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 08-agent-executor — Route approved plans to project and global agents; verify and recover

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 07-approval-ledger ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Once Dan approves an integration plan in Telegram, this task carries out the work. ITV doesn't edit files itself: it hands the change to the agent that works inside the affected project, or to a separately scoped agent for global installs and shared configuration (ADR 0004). It then checks that the change actually worked and keeps the evidence. If the change fails, ITV undoes it where it can. If the agent's work drifts noticeably from what Dan approved, ITV stops and asks Dan to approve again. Each approved plan runs exactly once, even after retries or restarts. Together these rules let a Reel's idea change Dan's real setup without ITV making unapproved changes or editing projects it doesn't own.

**Where it fits.** It comes right after the approval ledger (07) and uses the plans that ledger records as approved, so nothing runs without that approval. Today's prior code in scripts/install_artifact.py writes changes directly, which ADR 0004 rules out; this task replaces that with handoff to agents, and it may reuse scripts/agents_lib.py to launch them. The step it adds (dispatch, verification and rollback) is what phase 09's real approvals and phase 10's first end-to-end value from a selected reel depend on, and watching creators only starts after phase 10.

<details><summary>📖 Terms in this task</summary>

- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 09-operator-gates — Operator gates: provision bot access, answer privileged-test requests, approve real plans

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 08-agent-executor ⏳ (still pending)  
**How it runs:** Maestro runs the prep, pauses for your manual step, then finishes

**What & why.** This is a task for Dan, not for an agent. Once the agent executor (phase 08) can hand approved plans to a project's own agents, Dan does the few things only a human may do. He gives the Telegram bot and those agents any access they cannot get by themselves, such as a token or a console permission. He also answers when an agent says it needs a privileged test run, and he reads real integration plans from Reels in Telegram and approves or declines them. It counts as done when the bot runs on access Dan provided and at least one real approval is recorded in Telegram where it can be audited later, with no credentials leaking into logs or reports. The point is to replace simulated approvals with a real human decision, because ITV may not change anything live without one (ADR 0001).

**Where it fits.** It comes after the agent executor (08) and builds on the approval record from phase 07. In the loop of Reel to evaluation to bounded plan to Telegram approval to delegated change, this task supplies the human access and the approval step. Its output is a prerequisite for phase 10 (first value), which needs a real approved proposal that produces a verified live change. Watched-creator ingestion only starts after phase 10.

<details><summary>📖 Terms in this task</summary>

- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 10-first-value — First value: one real selected Reel end to end, with an approved verified live change

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 09-operator-gates ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This is the first real proof that ITV works. Dan sends one real Reel to the Telegram bot, and it goes through every stage built so far: credentialless acquisition, transcription and OCR, setup-aware evaluation, and an evidence-backed actionable outcome. At least one useful proposal from that Reel must then get Dan's actual approval in Telegram, be carried out by the agents of the project it affects, and be checked to confirm the change really happened and works. Test runs, simulated approvals and dry runs don't count. Until this succeeds there is no evidence that ITV turns Reels into real improvements, so the later automation is held back until it does.

**Where it fits.** It sits at the end of the chain built in phases 01–09: acquisition, evaluation, proposal, then the operator approval gates from 09, and finally delegated execution in the target project. It is also the gate for everything after it. Turning a Reel's creator into a watched creator and ingesting their Reels daily stays switched off until this phase shows one selected Reel producing value end to end. If a Reel yields nothing worth doing, the reasons still have to be recorded so Dan can see why.

<details><summary>📖 Terms in this task</summary>

- **Credentialless acquisition** — retrieving Instagram content with no Instagram account, login, credentials, cookies or session.
- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Actionable outcome** — a concrete next step derived from a reel; every selected reel needs at least one.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 11-profile-tooling — PROJECT-PROFILE.md contract, one-time setup skill, placement guidance, deterministic validation

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 10-first-value ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This task sets the standard for a project profile: a short PROJECT-PROFILE.md at the root of each of your projects. It lists required sections (purpose, architecture, stack, tools, agent workflows, goals, constraints, pointers to key docs) and optional ones such as benchmarks. It also provides a reusable one-time setup skill that lets any project's own coding agent write its profile, plus guidance on where to put the agent instructions so the profile gets updated in the same session whenever an agent makes a significant change (stack, tools, goals and so on). A cheap automatic checker flags a profile that is missing, incomplete or possibly out of date. The checker never starts an AI session and never blocks work. Together these let ITV understand your projects by reading one small, current file per project, instead of spending your agent quota re-summarising whole repositories.

**Where it fits.** It extends the pilot-only profile reader that setup-aware evaluation uses in phase 05, turning it into a contract every project can follow. ITV reads the profiles and may check live state read-only, but it never writes them; each project's agents keep their own up to date (I7). It is the direct input to phase 12, where you roll the setup out across your projects. Phase 14's cheap screening of watched creators' reels depends on 12, because it needs your projects' profiles in place to judge relevance without expensive agent runs.

<details><summary>📖 Terms in this task</summary>

- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **Project profile** — a project's own root `PROJECT-PROFILE.md`, maintained by its agents and read by ITV.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 12-profile-rollout — Roll out the profile setup across Dan's projects

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 11-profile-tooling ⏳ (still pending)  
**How it runs:** Maestro runs the prep, pauses for your manual step, then finishes

**What & why.** This is the step where your other projects actually get a PROJECT-PROFILE.md: the one-page description of each project that its own agents write and keep current. Task 11 builds the reusable setup skill. Here you decide which projects should take part, and each project's agents then run that skill to write their own profile. You don't write any profiles yourself. A project that can't or shouldn't be onboarded gets a short note saying why. This matters because ITV can only judge whether a reel's tool or technique fits a project if that project has a profile to check against. Without profiles, a reel can only be matched to the pilot project.

**Where it fits.** It sits between profile tooling (11) and automated screening (14). Screening is explicitly blocked until this rollout is done. Once it is, ITV's setup inventory reads every onboarded project's profile at each processing batch. That widens setup-aware evaluation from the single pilot project to all of your chosen projects, so one selected reel or watched creator's post can produce actionable outcomes for any of them.

<details><summary>📖 Terms in this task</summary>

- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Actionable outcome** — a concrete next step derived from a reel; every selected reel needs at least one.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 13-watchlist-ingestion — Watchlist: first-discovery backfill, ~daily new-Reel checks, retry/resume, dedup

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 10-first-value ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Once a creator becomes a Watched creator, this task makes ITV go back once and fetch every Reel of theirs it can still get (the backfill). After that it checks about once a day for new Reels and handles only the IDs it hasn't seen before. If a run crashes or the machine reboots, it picks up where it stopped. Running it twice never adds a Reel twice. This turns one good Reel into a steady flow of new ideas from the same creator, so Dan doesn't have to spot and send each one himself.

**Where it fits.** This step comes after phase 10, once a Selected reel has produced value end to end. Until then the watchlist stays off on purpose (the task is on hold). It reuses Credentialless acquisition to fetch the Reels and passes each one it finds to the cheap screening step, then on to Setup-aware evaluation. That means it controls how much work goes into the rest of the pipeline each day. Its tests are meant to prove invariants I1 and I9: no Instagram account or cookie is used, there are no duplicates even across restarts, and a new Reel is picked up within about 24 hours.

<details><summary>📖 Terms in this task</summary>

- **Credentialless acquisition** — retrieving Instagram content with no Instagram account, login, credentials, cookies or session.
- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 14-screening-capacity — Cheap screening, quota-aware budgeting, creator scoring, probation and conditional eviction

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 13-watchlist-ingestion ⏳ (still pending), 12-profile-rollout ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Once ITV watches creators automatically, every new Reel from a Watched creator would otherwise get the full, expensive treatment. This task adds a cheap first look that only keeps a Reel when the evidence clearly says it's relevant or clearly says it isn't. Anything uncertain is marked 'pending' instead of being thrown out quietly. It also scores each creator by how often their Reels lead to something useful compared with the CPU, time and agent quota they cost (falling back to plain success rate when cost data is missing). Before spending anything, it checks QuotaPulse so background watching never eats subscription quota your other projects or your manual Reels need. The result is that watching many creators stays affordable without dropping good ideas just to save effort.

**Where it fits.** It sits between the watchlist worker (task 13), which finds new Reels each day, and the expensive Setup-aware evaluation, which tests ideas against your real Project profiles (rolled out in task 12). It decides which Reels go on to evaluation now, which wait in a queue when the budget is full, and which creators stay watched. A creator can only be dropped when capacity is actually tight, and never before they have 20 resolved Reels; uncertain screenings don't count toward that 20. Its scores and queue states then feed the recovery and operational checks in task 16.

<details><summary>📖 Terms in this task</summary>

- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **Project profile** — a project's own root `PROJECT-PROFILE.md`, maintained by its agents and read by ITV.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 15-digest-retention — Daily watched-creator digest, per-proposal controls, outcome-tier retention

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 13-watchlist-ingestion ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This task changes how ITV reports results and what it keeps on disk. Reels Dan sends himself (selected reels) still get their own individual reply. Findings from watched creators, which arrive in bulk every day, are grouped into one daily digest so they don't flood Telegram. Each proposed action in that digest gets its own Approve/Decline control, so approving one idea never approves its neighbours (invariant I5). It also adds outcome-tier retention. Raw videos expire by default, while the decision, test evidence, approvals and applied changes for each reel are kept (I11). That keeps storage from turning into an endless video archive without losing the record of why something was done.

**Where it fits.** It sits at the far end of the pipeline, after watchlist ingestion (phase 13) and the approval ledger (phase 07). It takes the screened and evaluated output of watched-creator reels and turns it into the Telegram digest. Each action Dan approves from the digest becomes its own scoped entry that the agent executor (phase 08) can act on. Its cleanup rules govern the Reel state / artifact store, and phase 16 (recovery-release) depends on it to test storage cleanup and make sure no action runs twice.

<details><summary>📖 Terms in this task</summary>

- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## 16-recovery-release — Metrics, interrupted-run replay, security regression and operational checks

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** ?  
**Depends on:** 14-screening-capacity ⏳ (still pending), 15-digest-retention ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** This is ITV's final check before it is treated as finished. It deliberately breaks the system in the ways real life will: the host restarts mid-job, storage cleanup runs, credentialless acquisition fails, Dan rejects an approval or lets it expire, the agent subscription quota runs out, and a tool install fails. After each one it checks that ITV recovers cleanly. Every run must avoid three things: changing Dan's live setup without approval, repeating an action (such as running an approved integration twice after a restart), and spending more quota than allowed. It also adds basic metrics and re-runs the security checks, so the guarantees from earlier phases are re-tested together under failure, not just shown to work on the happy path.

**Where it fits.** It comes last, after watched-creator screening (phase 14) and the daily digest and retention (phase 15), and it adds no new feature. It runs the whole chain under failure: a selected reel goes through acquisition, setup-aware evaluation, Telegram approval and delegated integration, then the watched creator's daily ingest. It acts as the release gate that turns the rules in docs/PLAN.md about approval-before-mutation, no repeated actions and quota limits into tests that fail if those rules break. It is on hold, so it won't start on its own even once its dependencies finish.

<details><summary>📖 Terms in this task</summary>

- **Credentialless acquisition** — retrieving Instagram content with no Instagram account, login, credentials, cookies or session.
- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **ITV (Instagram to Value)** — this project.

</details>

_explained by claude-opus-5-5._

## Glossary

_Every jargon term used above, defined once._

- **Credentialless acquisition** — retrieving Instagram content with no Instagram account, login, credentials, cookies or session.
- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Acquisition validation gate** — the chosen credentialless chain must acquire every reel of the representative corpus before it is accepted.
- **Actionable outcome** — a concrete next step derived from a reel; every selected reel needs at least one.
- **Measured evaluation** — a comparison against Dan's current baseline for an objectively measurable claim.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **Discovery roots** — configured locations where projects, tools, skills and configuration are discovered automatically.
- **Project profile** — a project's own root `PROJECT-PROFILE.md`, maintained by its agents and read by ITV.
- **ITV (Instagram to Value)** — this project.
