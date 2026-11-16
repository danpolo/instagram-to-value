# Roadmap — `instagram-to-value`

This is the **machine-readable** task queue. `maestro.docs.roadmap` parses it by
regex-extracting every fenced ` ```yaml ` code block in this file — nothing else
here is parsed, so everything outside a ```yaml fence (like this paragraph) is free
for humans to write however they like.

A fresh `maestro init` scaffold starts with **zero tasks** on purpose (see the
"empty roadmap" no-op supervised loop check in `docs/plans/2026-08-16-m4-setup.md`).
The example below is commented out — every line starts with `#`, so it parses as a
YAML comment (`yaml.safe_load` returns `None` for it) and the parser skips it. Copy
it, strip the leading `# `, and fill in a real task to add your first one.

## Task block schema

Each task is one ```yaml fenced block with these keys (`maestro/docs/roadmap.py`
is the source of truth — this table mirrors what it actually reads):

| Key | Meaning |
|---|---|
| `id` | Required. Stable string/number id; everything else references it by this. |
| `status` | `complete` removes it from consideration and marks its id done for `deps` purposes elsewhere. Omit while a task is still open. |
| `mode` | `autonomous` (orchestrator launches it directly) or `needs-dan` (auto-normalised to `dispatch: manual` if `dispatch` isn't set explicitly — see below). |
| `dispatch` | `manual` marks a task Dan must perform himself; it is never auto-launched, but *is* auto-prepared (`parse_prep_tasks`) once its deps are satisfied. |
| `self_modifying` | `true` excludes it from auto-launch entirely (never run unattended against maestro's own code or this project's orchestration setup). |
| `hold` | `true` is a human hold — excluded from auto-launch until cleared, independent of deps. |
| `deps` | A list (or single string) of other task `id`s that must all have `status: complete` first. |
| `scope` | Every file, directory or glob the task will **write**, tests included. Tasks whose scopes overlap run one after another, never in parallel (parallel tasks must merge trivially). Omitting `scope` serialises the task against everything; `scope: []` declares it writes nothing. |
| `verifications` | What "done" means, as a list of checks (below). A task with none cannot be accepted. |

### Verifications

Each entry has an `id` and a `kind`:

- `kind: auto` — `cmd` is run in the task's tree; it passes on exit 0, or when its last stdout
  line equals `expect` if one is given.
- `kind: dan` — a check only Dan can confirm. `check` says what must hold (third person: it is
  the record of what was verified). When Dan must *do* something, give `steps:` — imperative
  lines addressed to him, each optionally with the command to `run:`; the request numbers them
  under "Dan action needed". Free-form `instructions` (one block) still work when there are no
  `steps`. `{worktree}` becomes the task tree's absolute path in both. Under
  `engineering.runner: graph` the task waits before merge until Dan approves on Telegram (or
  `/verify <id> approve`); a rejection (`/verify <id> reject <reason>`) sends it back to the
  implementer with his reason.
- `kind: manual` — a reviewer-judged check (legacy).

## Example (commented out — not a real task)

```yaml
# id: example-001
# status: open
# mode: autonomous
# deps: []
# scope: [src/example.py, tests/test_example.py]
# self_modifying: false
# hold: false
# title: "One-line description of the deliverable"
# notes: >
#   Whatever an implementer needs that doesn't fit the fields above.
# verifications:
#   - id: V1
#     kind: auto
#     cmd: ".venv/bin/python -m pytest -q tests/test_example.py"
#   - id: V2
#     kind: dan
#     check: "The settings page shows the new toggle and it persists after reload"
#     steps:
#       - do: Start the app
#         run: cd {worktree} && make serve
#       - Open http://localhost:8000/settings, flip the toggle and reload
#       - Check the toggle kept its new position
```

## Tasks — from `docs/PLAN.md` §3 (grill of 2026-10-08)

Ids are the plan's phase ids, so PLAN.md and this file trace both ways. "Done when" is the
plan's text, verbatim. `01` and `04` were released for the P12 second pilot (Dan,
2026-10-08). Dan released `02`, `03`, `05`, `06`, `07` and `08` for the P13 pilot on
2026-11-03. Every other phase is `hold: true` until Dan releases it, and gets its exact
`scope` and verifications at release. `09` and `12` are the plan's operator phases.

```yaml
id: 02-acquisition-gate
task_class: feature
risk: high
complexity: 3
mode: autonomous
deps: [01-runtime-evidence]
serves: [G1]
contribution: direct
verifications:
  - id: OP-1
    kind: dan
    check: "Every DATA-003 corpus item and required artifact was acquired with no account, cookie or payment"
    steps:
      - Read DATA-003 and the per-item results from this server
      - Reject the task if any item or required artifact failed (docs/GOALS.md OP-1)
title: "Acquisition gate: compare credentialless tools and validate a varied public Reel corpus (DATA-003)"
notes: >
  docs/PLAN.md §3 phase 02. Done when: DATA-003 lists each test Reel, candidate chain,
  artifacts, errors and observed success; all corpus cases pass I1/I2 or the phase is
  blocked and reported back, without authenticated fallback. ADR 0003. Held: not part of
  the P12 pilot — it makes real requests to Instagram from the server's IP (Dan,
  2026-10-08).
decisions:
  - at: '2026-11-16T18:59:13Z'
    asked_by: implementer/implementer#1
    question: Who supplies the public Reel URLs for the DATA-003 corpus?
    answer: Dan supplies the URLs (You list 8-12 public Reel URLs you know are public, with a one-line note
      each (creator, rough age, spoken/captioned/music-text, language). I put them in a committed corpus
      file, add a loader that refuses an empty or duplicated corpus, and DATA-003 reports exactly that list.
      Nothing in the corpus is invented by me.)
  - at: '2026-11-16T19:07:08Z'
    asked_by: implementer/implementer#1
    question: 'Who runs the live requests to Instagram from this server''s IP: Dan, or the implementer under
      a permission grant?'
    answer: 'Dan runs the live gate (I build scripts/acquisition_gate.py: it runs the installed yt-dlp and
      gallery-dl anonymously (scrubbed environment, no cookie or login option, spaced-out requests), writes
      per-item results JSON and a markdown table, and exits non-zero unless the committed evaluator passes
      the whole corpus. DATA-003 gets the corpus, tool comparison, artifact contract and the exact one-line
      reproduction command, with live results explicitly marked ''pending Dan''s run''. I make no request
      to Instagram. I cannot run the tools here to check their flags, so the first real run may need a flag
      fix.)'
```

```yaml
id: 03-selected-intake
task_class: feature
risk: low
complexity: 3
mode: autonomous
deps: [02-acquisition-gate]
serves: [G2, G5]
contribution: {G2: direct, G5: enabling}
scope:
  - scripts/**
  - tests/**
  - docs/**
  - itv/**
  - systemd/**
  - conftest.py
  - requirements.txt
  - .env.example
  - .gitignore
  - README.md
  - CONTEXT.md
verifications:
  - id: PILOT-PIN
    kind: dan
    check: "Pilot check, removed after the pilot: the temporary agy pin was switched off and its off amendment is in the pilot manifest, before 05 can launch"
    steps:
      - Read the pin's off amendment in .orchestrator/pilot-manifest.json
      - Confirm only after the pin is off (docs/P13_PILOT_PROTOCOL.md in Maestro)
title: "Telegram-selected URL intake, normalization, durable state and per-Reel response"
notes: >
  docs/PLAN.md §3 phase 03. Done when: A Reel URL enters acquisition exactly once;
  replay/restart does not duplicate processing; explicit failure is recoverable (I3/I9).
  Reuse candidates: scripts/telegram_bot.py, scripts/jobs_lib.py (PLAN §6; risky_set).
  Telegram (Dan, 2026-11-03: a separate Maestro bot): Maestro polls and sends only through
  the shared bot in Maestro's own configuration (name not published). This project's bot is
  TELEGRAM_BOT_TOKEN in this repo's .env (name not published), which no Maestro process polls,
  so this phase's intake owns that token's polling with no conflict.
  Scope (Dan, 2026-11-03): declared so tests/** honestly compiles a reviewer. The scope gate
  blocks changes outside it, so it spans the whole task and leaves out only the project's
  workflow config and unrelated directories.
```

```yaml
id: 05-setup-evaluation
task_class: feature
risk: low
complexity: 4
mode: autonomous
deps: [03-selected-intake, 04-quota-adapter]
serves: [G2, G3]
contribution: direct
title: "Profile reader, fresh setup inventory, claim extraction and evaluation outcomes"
notes: >
  docs/PLAN.md §3 phase 05. Done when: On a real Reel, produce traceable extracted
  claim(s), relevant live baseline or documented limitation, and a concrete
  decision/action without inventing benchmarks (I3/I7/I12). ADR 0002.
```

```yaml
id: 06-safe-experiments
task_class: feature
risk: low
complexity: 4
mode: autonomous
deps: [05-setup-evaluation]
serves: [G3, G4]
contribution: {G3: direct, G4: enabling}
title: "Disposable untrusted-code execution and the privilege-request gate"
notes: >
  docs/PLAN.md §3 phase 06. Done when: Tests demonstrate no access to live
  secrets/private project mounts; any privileged attempt pauses for scoped Telegram
  authorization with three required actions (I4). ADR 0001.
```

```yaml
id: 07-approval-ledger
task_class: feature
risk: low
complexity: 3
mode: autonomous
deps: [06-safe-experiments]
serves: [G4]
contribution: direct
title: "Approval ledger: privileged-test and bounded integration-plan approvals"
notes: >
  docs/PLAN.md §3 phase 07. Done when: Approve/Decline/Approve-with-notes,
  expiry/stale decision, plan-scope and material-deviation tests pass; no unauthorized
  mutation (I4/I5). ADR 0001.
```

```yaml
id: 08-agent-executor
task_class: feature
risk: low
complexity: 4
mode: autonomous
deps: [07-approval-ledger]
serves: [G4]
contribution: direct
title: "Route approved plans to project and global agents; verify and recover"
notes: >
  docs/PLAN.md §3 phase 08. Done when: A scoped plan is executed once with verification
  evidence; failed integration rolls back where feasible; material deviation halts for
  renewed approval (I5/I6/I9). ADR 0004.
```

```yaml
id: 09-operator-gates
task_class: manual_prep
risk: low
complexity: 1
mode: needs-dan
hold: true
deps: [08-agent-executor]
serves: [G1, G3, G4]
contribution: direct
title: "Operator gates: provision bot access, answer privileged-test requests, approve real plans"
notes: >
  docs/PLAN.md §3 phase 09 (operator). Done when: Bot works with operator-provisioned
  access; at least one relevant real approval is recorded in Telegram and can be audited,
  without exposing credentials in artifacts.
```

```yaml
id: 10-first-value
task_class: feature
risk: high
complexity: 4
mode: autonomous
hold: true
deps: [09-operator-gates]
title: "First value: one real selected Reel end to end, with an approved verified live change"
notes: >
  docs/PLAN.md §3 phase 10. Done when: One real selected Reel receives an evidence-backed
  outcome; at least one genuinely beneficial Reel-derived proposal receives explicit
  operator approval and produces a verified live change through its target agent;
  negative outcomes remain explainable. No simulated approval counts as live acceptance
  (I1–I9, I12).
```

```yaml
id: 11-profile-tooling
task_class: feature
risk: low
complexity: 2
mode: autonomous
hold: true
deps: [10-first-value]
title: "PROJECT-PROFILE.md contract, one-time setup skill, placement guidance, deterministic validation"
notes: >
  docs/PLAN.md §3 phase 11. Done when: Pilot project has a valid useful profile; another
  project's agent can bootstrap one from the same skill; material updates modify it
  in-session; minor tasks do not launch profile jobs (I7). ADR 0002.
```

```yaml
id: 12-profile-rollout
task_class: manual_prep
risk: low
complexity: 1
mode: needs-dan
hold: true
deps: [11-profile-tooling]
title: "Roll out the profile setup across Dan's projects"
notes: >
  docs/PLAN.md §3 phase 12 (operator). Done when: Operator confirms desired project set is
  onboarded, allowing agents to perform the actual edits; exceptions are recorded without
  requiring operator to hand-author profiles.
```

```yaml
id: 13-watchlist-ingestion
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [10-first-value]
title: "Watchlist: first-discovery backfill, ~daily new-Reel checks, retry/resume, dedup"
notes: >
  docs/PLAN.md §3 phase 13. Done when: Watched creator backfills retrievable Reels once;
  later runs process only newly found Reel IDs; repeat and restart tests add zero
  duplicates; normal discovery latency is within about 24 h when resources allow (I1/I9).
```

```yaml
id: 14-screening-capacity
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [13-watchlist-ingestion, 12-profile-rollout]
title: "Cheap screening, quota-aware budgeting, creator scoring, probation and conditional eviction"
notes: >
  docs/PLAN.md §3 phase 14. Done when: Cases for 20 resolved Reels, uncertain outcomes,
  resource-cost scoring with success-rate fallback, only-at-capacity eviction and
  queue-on-full are automated and pass (I3/I8/I10).
```

```yaml
id: 15-digest-retention
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [13-watchlist-ingestion]
title: "Daily watched-creator digest, per-proposal controls, outcome-tier retention"
notes: >
  docs/PLAN.md §3 phase 15. Done when: Manual results remain individual; watch findings
  appear in a digest, each action has an independent approval scope; retention/cleanup
  tests preserve required evidence (I5/I11).
```

```yaml
id: 16-recovery-release
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [14-screening-capacity, 15-digest-retention]
title: "Metrics, interrupted-run replay, security regression and operational checks"
notes: >
  docs/PLAN.md §3 phase 16. Done when: Forced restart, storage cleanup, failing
  acquisition, rejected approval, expired approval, quota depletion, and tool-install
  failure tests pass with no hidden mutation, duplicate actions, or quota overspend.
```
