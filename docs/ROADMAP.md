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
plan's text, verbatim. Only `01` and `04` are released (the P12 second pilot, Dan,
2026-10-08); every other phase is `hold: true` until Dan releases it, and gets its exact
`scope` and verifications at release. `09` and `12` are the plan's operator phases.

```yaml
id: 01-runtime-evidence
mode: autonomous
deps: []
scope: [server-report.local.md]
title: "Runtime evidence: answer DATA-001 (QuotaPulse) and DATA-002 (runtime, sandbox, agents)"
notes: >
  docs/PLAN.md §3 phase 01. Done when: the server report answers DATA-001 and
  DATA-002 with paths, commands, versions and redacted evidence; no secret copied into
  report. Follow AGENT-DATA-REQUEST.md exactly: keep the DATA-001/DATA-002 ids, report the
  repository/commit inspected, read-only commands only, redact, never print token values
  (~/.quotapulse/.bridge_token, .env files), do not change QuotaPulse or any project, do
  not consume paid quota, do not start itv-bot/itv-worker. Starting points (docs/PLAN.md
  §6): scripts/quota_router.py already calls the QuotaPulse bridge
  (~/projects/QuotaPulse/bridge/bridge.py, GET /usage, `pace_delta`) — verify the
  selection semantics and sign against QuotaPulse's own source, do not trust the old
  docstring; scripts/agents_lib.py shows the claude/codex/agy headless invocations. Leave
  DATA-003 to phase 02 (write "DATA-003: out of scope for phase 01"). The report is the
  only file written; this phase makes no design decisions.
verifications:
  - id: V1
    kind: auto
    cmd: "grep -q '^## DATA-001' server-report.local.md && grep -q '^## DATA-002' server-report.local.md"
  - id: V2
    kind: auto
    cmd: "! grep -Eiq '(bot[0-9]{6,}:[A-Za-z0-9_-]{30,}|sk-[A-Za-z0-9]{20,}|bearer [A-Za-z0-9._-]{20,})' server-report.local.md"
```

```yaml
id: 02-acquisition-gate
mode: autonomous
hold: true
deps: [01-runtime-evidence]
title: "Acquisition gate: compare credentialless tools and validate a varied public Reel corpus (DATA-003)"
notes: >
  docs/PLAN.md §3 phase 02. Done when: DATA-003 lists each test Reel, candidate chain,
  artifacts, errors and observed success; all corpus cases pass I1/I2 or the phase is
  blocked and reported back, without authenticated fallback. ADR 0003. Held: not part of
  the P12 pilot — it makes real requests to Instagram from the server's IP (Dan,
  2026-10-08).
```

```yaml
id: 03-selected-intake
mode: autonomous
hold: true
deps: [02-acquisition-gate]
title: "Telegram-selected URL intake, normalization, durable state and per-Reel response"
notes: >
  docs/PLAN.md §3 phase 03. Done when: A Reel URL enters acquisition exactly once;
  replay/restart does not duplicate processing; explicit failure is recoverable (I3/I9).
  Reuse candidates: scripts/telegram_bot.py, scripts/jobs_lib.py (PLAN §6; risky_set).
  Shared bot token: since 2026-10-08 the maestro controller polls the ITV bot token
  (TELEGRAM_BOT_TOKEN in .env, Dan's decision). Two pollers on one token conflict, so
  before this phase's intake polls Telegram, decide with Dan how the bot is shared (one
  poller that routes, or a separate maestro bot).
```

```yaml
id: 04-quota-adapter
mode: autonomous
deps: [01-runtime-evidence]
scope: [itv/, tests/, conftest.py]
title: "QuotaPulse adapter with protected-reserve scheduling; manual Reels outrank watches"
notes: >
  docs/PLAN.md §3 phase 04. Done when: Selection on recorded fixture states matches
  QuotaPulse; protected-reserve and stale-data cases defer optional background work, and
  manual jobs outrank watches (I8). Read server-report.local.md DATA-001 (phase 01) first:
  consume QuotaPulse's canonical selection, never re-derive or reinterpret its pace sign.
  New code is a package `itv/` at the repo root with tests under `tests/` (add a root
  `conftest.py` if `tests/` needs the package on sys.path); it may import
  scripts/quota_router.py (risky_set) but must not change its behaviour. Tests use
  recorded fixtures only — no network, no live QuotaPulse call, no agent call. Reserve
  thresholds are implementation choices; make them configuration with documented
  defaults. Tests must fail if I8 breaks: stale/unavailable telemetry defers background
  work, a manual job is never deferred behind a watch job.
verifications:
  - id: V1
    kind: auto
    cmd: ".venv/bin/python -m pytest -q tests"
  - id: V2
    kind: auto
    cmd: ".venv/bin/python -m pytest -q"
```

```yaml
id: 05-setup-evaluation
mode: autonomous
hold: true
deps: [03-selected-intake, 04-quota-adapter]
title: "Profile reader, fresh setup inventory, claim extraction and evaluation outcomes"
notes: >
  docs/PLAN.md §3 phase 05. Done when: On a real Reel, produce traceable extracted
  claim(s), relevant live baseline or documented limitation, and a concrete
  decision/action without inventing benchmarks (I3/I7/I12). ADR 0002.
```

```yaml
id: 06-safe-experiments
mode: autonomous
hold: true
deps: [05-setup-evaluation]
title: "Disposable untrusted-code execution and the privilege-request gate"
notes: >
  docs/PLAN.md §3 phase 06. Done when: Tests demonstrate no access to live
  secrets/private project mounts; any privileged attempt pauses for scoped Telegram
  authorization with three required actions (I4). ADR 0001.
```

```yaml
id: 07-approval-ledger
mode: autonomous
hold: true
deps: [03-selected-intake, 06-safe-experiments]
title: "Approval ledger: privileged-test and bounded integration-plan approvals"
notes: >
  docs/PLAN.md §3 phase 07. Done when: Approve/Decline/Approve-with-notes,
  expiry/stale decision, plan-scope and material-deviation tests pass; no unauthorized
  mutation (I4/I5). ADR 0001.
```

```yaml
id: 08-agent-executor
mode: autonomous
hold: true
deps: [07-approval-ledger]
title: "Route approved plans to project and global agents; verify and recover"
notes: >
  docs/PLAN.md §3 phase 08. Done when: A scoped plan is executed once with verification
  evidence; failed integration rolls back where feasible; material deviation halts for
  renewed approval (I5/I6/I9). ADR 0004.
```

```yaml
id: 09-operator-gates
mode: needs-dan
hold: true
deps: [07-approval-ledger, 08-agent-executor]
title: "Operator gates: provision bot access, answer privileged-test requests, approve real plans"
notes: >
  docs/PLAN.md §3 phase 09 (operator). Done when: Bot works with operator-provisioned
  access; at least one relevant real approval is recorded in Telegram and can be audited,
  without exposing credentials in artifacts.
```

```yaml
id: 10-first-value
mode: autonomous
hold: true
deps: [02-acquisition-gate, 03-selected-intake, 04-quota-adapter, 05-setup-evaluation, 06-safe-experiments, 08-agent-executor, 09-operator-gates]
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
mode: autonomous
hold: true
deps: [04-quota-adapter, 13-watchlist-ingestion, 12-profile-rollout]
title: "Cheap screening, quota-aware budgeting, creator scoring, probation and conditional eviction"
notes: >
  docs/PLAN.md §3 phase 14. Done when: Cases for 20 resolved Reels, uncertain outcomes,
  resource-cost scoring with success-rate fallback, only-at-capacity eviction and
  queue-on-full are automated and pass (I3/I8/I10).
```

```yaml
id: 15-digest-retention
mode: autonomous
hold: true
deps: [07-approval-ledger, 13-watchlist-ingestion]
title: "Daily watched-creator digest, per-proposal controls, outcome-tier retention"
notes: >
  docs/PLAN.md §3 phase 15. Done when: Manual results remain individual; watch findings
  appear in a digest, each action has an independent approval scope; retention/cleanup
  tests preserve required evidence (I5/I11).
```

```yaml
id: 16-recovery-release
mode: autonomous
hold: true
deps: [11-profile-tooling, 14-screening-capacity, 15-digest-retention]
title: "Metrics, interrupted-run replay, security regression and operational checks"
notes: >
  docs/PLAN.md §3 phase 16. Done when: Forced restart, storage cleanup, failing
  acquisition, rejected approval, expired approval, quota depletion, and tool-install
  failure tests pass with no hidden mutation, duplicate actions, or quota overspend.
```
