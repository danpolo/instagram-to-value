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
| `criteria`, `evidence` | Contract criterion or operator check IDs and the evidence the task produces. |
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

## Draft implementation graph for PLAN revision 5

[PLAN revision 5](PLAN.md), [GOALS revision 4](GOALS.md), [ADR 0005](adr/0005-meta-drive-instagram-acquisition.md) and charter §10.6 govern this graph. Accepted phase `01-runtime-evidence` (DATA-001/002) and the baseline `04-quota-adapter` remain prerequisites by evidence. The quota hardening below extends the accepted adapter.

Every implementation block is held. Charter §1.3a requires Dan's plan approval, and the orchestrator dispatches the corresponding Codex draft after the reviewed docs and required code are merged to `main`. This graph records work and review dependencies. It creates no queued work. Draft numbers give one valid order for any selected route. Lanes marked **Independent** can start with their code dependencies satisfied and plan approval, while the three [pilot choices](DECISIONS.md) are pending. Those lanes use fixtures and doubles. Account smoke, real role qualification, live approvals, and first-value evidence have independent operator gates.

`deps` lists unconditional lane dependencies. The orchestration drafts and the **Conditional dependencies** below also govern branch selection and downstream release. The deliberate holds prevent the automation parser from launching a task based on unconditional edges alone.

| Lane | Deliverable | PLAN phase | Minutes | Pending answers |
| --- | --- | --- | --- | --- |
| `ITV-IMPL-1` | Define the sealed Drive file contract | `03-drive-inbox` | 90 | Independent |
| `ITV-IMPL-2` | Stage Drive evidence read-only with rclone | `03-drive-inbox` | 100 | Independent |
| `ITV-IMPL-3` | Make intake and replay atomic in SQLite | `03-drive-inbox` | 115 | Independent |
| `ITV-IMPL-4` | Block incomplete evidence before shortlisting | `03-drive-inbox` | 95 | Independent |
| `ITV-IMPL-5` | Wire the dedicated bot to pending and selected intake | `03b-intake-and-shorts` | 115 | Independent |
| `ITV-IMPL-6` | Add bounded YouTube audio and exact-ID transcript intake | `03b-intake-and-shorts` | 105 | Independent |
| `ITV-IMPL-7` | Keep deterministic bounded server inventory local | `05a-server-profile` | 105 | Independent |
| `ITV-IMPL-8` | Supply project-owned profile bootstrap tooling | `11-profile-tooling` | 100 | Independent |
| `ITV-IMPL-9` | Build the route-neutral offline evaluation slice | `05b-setup-evaluation` | 110 | Independent |
| `ITV-IMPL-10` | Admit only eligible and reserved ITV agent tuples | `04-quota-adapter` | 105 | Independent |
| `ITV-IMPL-11` | Enforce frozen role qualification and receipt checks | `05b-setup-evaluation` | 100 | Independent |
| `ITV-IMPL-12` | Validate versioned executable plans with a fixture planner | `05b-setup-evaluation` | 105 | Independent |
| `ITV-IMPL-13` | Qualify the narrow public search and fetch adapter | `05b-setup-evaluation` | 110 | Analysis A or C |
| `ITV-IMPL-14` | Add receipt-gated zero-spend text routing | `05b-setup-evaluation` | 115 | Analysis A or C |
| `ITV-IMPL-15` | Run the local screening and research slice | `05b-setup-evaluation` | 115 | Analysis A or C |
| `ITV-IMPL-16` | Build the scoped Gemini batch export | `05b-setup-evaluation` | 110 | Analysis B, or C with the daily stage selected for implementation. Requires the pilot data answer |
| `ITV-IMPL-17` | Reconcile Gemini batch results, deadlines and fallback | `05b-setup-evaluation` | 115 | Analysis B, or C with the daily stage selected for implementation. Inherits the pilot data answer via the export lane |
| `ITV-IMPL-18` | Connect the selected analysis route to setup-aware evaluation | `05b-setup-evaluation` | 115 | Analysis choice. Pilot data only when a Gemini stage is used |
| `ITV-IMPL-19` | Enforce the Claude Code read-only planner boundary | `05b-setup-evaluation` | 110 | Planner Claude Code or both |
| `ITV-IMPL-20` | Enforce the agy read-only planner boundary | `05b-setup-evaluation` | 110 | Planner agy or both |
| `ITV-IMPL-21` | Wire shortlist-to-planner and freeze PLAN/REVISE cases | `05b-setup-evaluation` | 115 | Planner choice and its effective permission proof. Analysis and applicable pilot data inherited through evaluation |
| `ITV-IMPL-22` | Record independent scoped approvals in the dedicated bot | `07-approval-ledger` | 115 | Analysis and planner choices inherited through the 05b workflow |
| `ITV-IMPL-23` | Run and capture scoped disposable trials | `08-agent-executor` | 105 | Inherits the choices required for ITV-IMPL-22 |
| `ITV-IMPL-24` | Dispatch approved project and global changes once | `08-agent-executor` | 115 | Inherits the choices required for ITV-IMPL-22 |
| `ITV-IMPL-25` | Verify, roll back and recover an approved integration | `08-agent-executor` | 115 | Inherits the choices required for ITV-IMPL-22 |
| `ITV-IMPL-26` | Prepare and record account and operator readiness gates | `09-operator-gates` | 90 | Inherits selected analysis and planner. Pilot data applies if a Gemini stage is used |
| `ITV-IMPL-27` | Trace the first explicitly approved real improvement | `10-first-value` | 90 | Inherits the choices required for ITV-IMPL-26 |
| `ITV-IMPL-28` | Roll out project-owned profiles after first value | `12-profile-rollout` | 85 | Inherits first-value gates. New operator input is the project roster and owner launch selection |
| `ITV-IMPL-29` | Enable routine watch and bounded creator backfill | `13-watchlist-ingestion` | 110 | Inherits the choices and operator sign-off required for first value |
| `ITV-IMPL-30` | Apply watch screening, scoring and capacity protection | `14-screening-capacity` | 100 | Inherits selected analysis and first-value gates |
| `ITV-IMPL-31` | Deliver deduplicated digests and individual results | `15-digest-retention` | 100 | Inherits the choices required for first value |
| `ITV-IMPL-32` | Retain evidence according to outcome tier | `15-digest-retention` | 90 | Inherits the choices required for first value |
| `ITV-IMPL-33` | Qualify release recovery across the ITV workflow | `16-recovery-release` | 120 | Inherits first-value and selected route gates |

### Conditional dependencies

- **A** and local-first **C** require ITV-IMPL-15 before ITV-IMPL-18. **B** requires ITV-IMPL-17 before ITV-IMPL-18. Under C the daily stage can be selected for implementation while it remains disabled in the live workflow. Adding it requires ITV-IMPL-16 and ITV-IMPL-17 and the pilot data answer. ITV-IMPL-18 owns the integration, including a reviewed follow-up from current `main` if its local-only slice already merged. Serialize that follow-up with other writers to `itv/runtime.py`. Live activation requires passing account handoff and quality evidence for the selected Gemini roles. A has no Gemini pilot data dependency.
- ITV-IMPL-21 requires ITV-IMPL-19 for a Claude Code pilot, ITV-IMPL-20 for agy, or both for a two-route pilot. Exact eligible tuples, effective permission proof, frozen PLAN/REVISE outcomes and resource limits determine what can launch. ITV-IMPL-22 through first value inherit the roles selected for 18 and 21.
- ITV-IMPL-26 owns the Meta/Drive account gate for both tasks, the one-bot check and disposition review. ITV-IMPL-27 owns the real approved improvement and OP-2. Lanes 28 and 29 remain held until OP-2. Use a controlled roster for the pre-first-value watch smoke. Routine watch and backlog processing start after first value.
- Qualification fixtures are offline work. Exact account handoffs, independent grading, and Dan's approvals are live evidence. Preserve the frozen deadlines and acceptance thresholds in PLAN revision 5. The orchestrator records verified operator completion separately from a successful prep review before releasing dependent live work.

### Lane task blocks

```yaml
id: ITV-IMPL-1
title: Define the sealed Drive file contract
mode: autonomous
hold: true
deps: []
serves: [G2, G6]
contribution: direct
criteria: [AC-19]
tests: [offline]
scope:
  - docs/drive-inbox-contract.md
  - itv/drive_contract.py
  - tests/test_drive_contract.py
  - tests/fixtures/drive_contract/**
evidence: >-
  Valid fixture batches parse exactly once per invocation. Invalid structure never produces an
  accepted batch. Unsealed, partial, blocked and complete-empty inputs remain distinguishable.
  Document the parser seam used by the poller and completeness gate.
notes: >-
  03-drive-inbox. Answer gate: Independent. Use the corresponding orchestration draft for the
  test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_drive_contract.py"
```

```yaml
id: ITV-IMPL-2
title: Stage Drive evidence read-only with rclone
mode: autonomous
hold: true
deps: [ITV-IMPL-1]
serves: [G2, G6]
contribution: direct
criteria: [AC-12, AC-19]
tests: [offline]
scope:
  - itv/drive_inbox.py
  - tests/test_drive_inbox.py
  - tests/fixtures/drive_inbox/**
evidence: >-
  Command transcript shows read-only argv. A permission error or missing heartbeat gives a
  gap, never an empty success. Trusted downstream candidates carry exact remote ID and digest.
  No invalid candidate is promoted.
notes: >-
  03-drive-inbox. Answer gate: Independent. Use the corresponding orchestration draft for the
  test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_drive_inbox.py"
```

```yaml
id: ITV-IMPL-3
title: Make intake and replay atomic in SQLite
mode: autonomous
hold: true
deps: [ITV-IMPL-2]
serves: [G2, G5, G6]
contribution: direct
criteria: [AC-2, AC-9, AC-12, AC-19]
tests: [offline]
scope:
  - itv/intake_store.py
  - itv/runtime.py
  - tests/test_intake_store.py
evidence: >-
  SQL state snapshots and outbox traces show one item, one logical backfill cycle and zero
  duplicate events on replay. A corrected appended file can reopen a blocked stage without
  recreating the item. Approval and execution keys are enforced by their owning lanes.
notes: >-
  03-drive-inbox. Answer gate: Independent. Use the corresponding orchestration draft for the
  test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_intake_store.py"
```

```yaml
id: ITV-IMPL-4
title: Block incomplete evidence before shortlisting
mode: autonomous
hold: true
deps: [ITV-IMPL-1, ITV-IMPL-3]
serves: [G2, G6]
contribution: direct
criteria: [AC-2, AC-19, AC-20]
tests: [offline]
scope:
  - itv/evidence_gate.py
  - tests/test_evidence_gate.py
  - tests/fixtures/media_coverage/**
evidence: >-
  MEDIA fixture matrix reports eligible, incomplete and corrected outcomes with evidence
  locators. Zero missing or contradicted visual claims reach the shortlist.
notes: >-
  03-drive-inbox. Answer gate: Independent. Use the corresponding orchestration draft for the
  test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_evidence_gate.py"
```

```yaml
id: ITV-IMPL-5
title: Wire the dedicated bot to pending and selected intake
mode: autonomous
hold: true
deps: [ITV-IMPL-3, ITV-IMPL-4]
serves: [G2, G5]
contribution: direct
criteria: [AC-2, AC-9, AC-17, AC-20]
tests: [offline]
scope:
  - itv/intake.py
  - scripts/telegram_bot.py
  - scripts/telegram_notify.py
  - tests/test_intake.py
evidence: >-
  Bot double trace shows one matched item and one disposition, with zero unsupported routes or
  substitutions without the correct confirmation. The reviewer records which existing consumer
  receives updates before account setup.
notes: >-
  03b-intake-and-shorts. Answer gate: Independent. Use the corresponding orchestration draft
  for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_intake.py"
```

```yaml
id: ITV-IMPL-6
title: Add bounded YouTube audio and exact-ID transcript intake
mode: autonomous
hold: true
deps: [ITV-IMPL-5]
serves: [G2, G5]
contribution: direct
criteria: [AC-2, AC-20]
tests: [offline]
scope:
  - itv/youtube.py
  - tests/test_youtube.py
  - tests/fixtures/youtube/**
evidence: >-
  Routing and timing tests pass with offline artifacts. Ground-truth qualification is recorded
  per length class and only a passing account/host route can be enabled.
notes: >-
  03b-intake-and-shorts. Answer gate: Independent. Use the corresponding orchestration draft
  for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_youtube.py"
```

```yaml
id: ITV-IMPL-7
title: Keep deterministic bounded server inventory local
mode: autonomous
hold: true
deps: []
serves: [G3]
contribution: direct
criteria: [AC-15, AC-18]
tests: [offline]
scope:
  - itv/server_profile.py
  - tests/test_server_profile.py
evidence: >-
  Synthetic host evidence shows every required section present or marked missing, no out-of-
  root reads, no canary or copied GitHub-synced project content, and zero model calls. Linked-
  skill and classification regressions pass.
notes: >-
  05a-server-profile. Answer gate: Independent. Use the corresponding orchestration draft for
  the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_server_profile.py"
```

```yaml
id: ITV-IMPL-8
title: Supply project-owned profile bootstrap tooling
mode: autonomous
hold: true
deps: []
serves: [G3]
contribution: direct
criteria: [AC-14]
tests: [offline]
scope:
  - .agents/skills/itv-project-profile/SKILL.md
  - itv/project_profile.py
  - tests/test_project_profile.py
evidence: >-
  PROFILE fixture report shows one bootstrap per project, material same-session updates, zero
  ITV profile mutation or extra minor-task jobs, and explicit stale/missing records.
notes: >-
  11-profile-tooling. Answer gate: Independent. Use the corresponding orchestration draft for
  the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_project_profile.py"
```

```yaml
id: ITV-IMPL-9
title: Build the route-neutral offline evaluation slice
mode: autonomous
hold: true
deps: [ITV-IMPL-4, ITV-IMPL-5, ITV-IMPL-6, ITV-IMPL-7]
serves: [G2, G3]
contribution: direct
criteria: [AC-2, AC-3, AC-15, AC-17, AC-19]
tests: [offline]
scope:
  - itv/evaluation.py
  - itv/analysis_record.py
  - itv/runtime.py
  - tests/test_evaluation.py
evidence: >-
  An offline batch and bot replay reach expected grounded dispositions without external calls.
  Invalid or stale evidence cannot produce an executable shortlist. The versioned result and
  shortlist seam are documented for both analysis branches.
notes: >-
  05b-setup-evaluation. Answer gate: Independent. Use the corresponding orchestration draft
  for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_evaluation.py"
```

```yaml
id: ITV-IMPL-10
title: Admit only eligible and reserved ITV agent tuples
mode: autonomous
hold: true
deps: []
serves: [G4, G6]
contribution: direct
criteria: [AC-11]
tests: [offline]
scope:
  - itv/quota.py
  - itv/agent_admission.py
  - tests/test_quota.py
  - tests/test_agent_admission.py
evidence: >-
  Deterministic decisions and reservation logs show zero paid or Codex dispatch, reserve
  breaches or optional launches on stale telemetry. Approved work and manual waiters retain
  priority within caps.
notes: >-
  04-quota-adapter. Answer gate: Independent. Use the corresponding orchestration draft for
  the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_quota.py tests/test_agent_admission.py"
```

```yaml
id: ITV-IMPL-11
title: Enforce frozen role qualification and receipt checks
mode: autonomous
hold: true
deps: []
serves: [G2, G3, G4, G5, G6]
contribution: direct
criteria: [AC-3, AC-11, AC-13, AC-19, AC-20]
tests: [offline]
scope:
  - itv/qualification.py
  - tests/test_qualification.py
  - benchmarks/itv/README.md
evidence: >-
  Tampered, late, missing and failed evidence cannot qualify a route. Report the passing
  synthetic case matrix. Real route qualification remains separate from test receipt
  validation.
notes: >-
  05b-setup-evaluation. Answer gate: Independent. Use the corresponding orchestration draft
  for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_qualification.py"
```

```yaml
id: ITV-IMPL-12
title: Validate versioned executable plans with a fixture planner
mode: autonomous
hold: true
deps: [ITV-IMPL-9, ITV-IMPL-11]
serves: [G2, G3, G4]
contribution: direct
criteria: [AC-3, AC-4, AC-5, AC-6]
tests: [offline]
scope:
  - itv/plan_contract.py
  - tests/test_plan_contract.py
  - tests/fixtures/plan_contract/**
evidence: >-
  The fixture workflow rejects incomplete drafts and supplies the immutable plan ID/version,
  proposed scope and diff to downstream approval. Material changes cannot reuse an earlier
  authorization.
notes: >-
  05b-setup-evaluation. Answer gate: Independent. Use the corresponding orchestration draft
  for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_plan_contract.py"
```

```yaml
id: ITV-IMPL-13
title: Qualify the narrow public search and fetch adapter
mode: autonomous
hold: true
deps: [ITV-IMPL-9, ITV-IMPL-11]
serves: [G2, G6]
contribution: direct
criteria: [AC-3, AC-11, AC-12]
tests: [offline]
scope:
  - itv/public_research.py
  - tests/test_public_research.py
  - tests/fixtures/public_research/**
evidence: >-
  Offline request audit shows minimized public data, no private destination or secret
  emission, exact credit accounting and bounded, receipt-gated failover.
notes: >-
  05b-setup-evaluation. Answer gate: Analysis A or C. Use the corresponding orchestration
  draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_public_research.py"
```

```yaml
id: ITV-IMPL-14
title: Add receipt-gated zero-spend text routing
mode: autonomous
hold: true
deps: [ITV-IMPL-9, ITV-IMPL-11]
serves: [G2, G6]
contribution: direct
criteria: [AC-3, AC-11, AC-12]
tests: [offline]
scope:
  - itv/free_text.py
  - tests/test_free_text.py
  - tests/fixtures/free_text/**
evidence: >-
  Two simulated exact free slots demonstrate bounded failover, context and quota handling,
  including timeout accounting. Zero billed, default or unverified routes are called. Record
  the pinned reuse decision and exact test evidence.
notes: >-
  05b-setup-evaluation. Answer gate: Analysis A or C. Use the corresponding orchestration
  draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_free_text.py"
```

```yaml
id: ITV-IMPL-15
title: Run the local screening and research slice
mode: autonomous
hold: true
deps: [ITV-IMPL-9, ITV-IMPL-11, ITV-IMPL-13, ITV-IMPL-14]
serves: [G2, G3, G6]
contribution: direct
criteria: [AC-2, AC-3, AC-11, AC-12]
tests: [offline]
scope:
  - itv/local_analysis.py
  - tests/test_local_analysis.py
  - benchmarks/itv/local_research/**
evidence: >-
  Offline fixture replay shows grounded results, explicit uncertainty without pretending to
  resolve it, and no invalid advisory promotion. The selected local roles stay disabled until
  their frozen runs pass.
notes: >-
  05b-setup-evaluation. Answer gate: Analysis A or C. Use the corresponding orchestration
  draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_local_analysis.py"
```

```yaml
id: ITV-IMPL-16
title: Build the scoped Gemini batch export
mode: autonomous
hold: true
deps: [ITV-IMPL-9, ITV-IMPL-11]
serves: [G2, G3, G6]
contribution: direct
criteria: [AC-3, AC-11, AC-18]
tests: [offline]
scope:
  - itv/gemini_export.py
  - tests/test_gemini_export.py
  - tests/fixtures/gemini_export/**
evidence: >-
  Synthetic writer captures the exact approved shape with stable correlation, zero private or
  canary fields and zero writes through the acquisition reader.
notes: >-
  05b-setup-evaluation. Answer gate: Analysis B, or C with the daily stage selected for
  implementation. Requires the pilot data answer. Use the corresponding orchestration draft
  for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_gemini_export.py"
```

```yaml
id: ITV-IMPL-17
title: Reconcile Gemini batch results, deadlines and fallback
mode: autonomous
hold: true
deps: [ITV-IMPL-11, ITV-IMPL-16]
serves: [G2, G3, G6]
contribution: direct
criteria: [AC-3, AC-9, AC-11, AC-12]
tests: [offline]
scope:
  - itv/gemini_import.py
  - tests/test_gemini_import.py
  - benchmarks/itv/gemini/**
  - docs/gemini-batch-pilot.md
evidence: >-
  Offline traces show rejected mismatch, one accepted result, persistent timeout/replay and
  the configured fallback outcome. The account handoff and applicable SCREEN, RESEARCH, FOLLOW
  or DIGEST roles remain pending until independently qualified.
notes: >-
  05b-setup-evaluation. Answer gate: Analysis B, or C with the daily stage selected for
  implementation. Inherits the pilot data answer via the export lane. Use the corresponding
  orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_gemini_import.py"
```

```yaml
id: ITV-IMPL-18
title: Connect the selected analysis route to setup-aware evaluation
mode: autonomous
hold: true
deps: [ITV-IMPL-7, ITV-IMPL-9, ITV-IMPL-10, ITV-IMPL-11]
serves: [G2, G3, G6]
contribution: direct
criteria: [AC-2, AC-3, AC-4, AC-11, AC-15]
tests: [offline]
scope:
  - itv/analysis_pipeline.py
  - itv/runtime.py
  - tests/test_analysis_pipeline.py
  - benchmarks/itv/setup_evaluation/**
evidence: >-
  All selected route flags fail closed. The supplied traces cover grounded shortlist, no-
  action and transparent failure, plus replay and quality receipt checks for active roles.
notes: >-
  05b-setup-evaluation. Answer gate: Analysis choice. Pilot data applies to the Gemini stage.
  A and local-first C require ITV-IMPL-15. B and the optional C stage require ITV-IMPL-17.
  See Conditional dependencies for adding the optional stage after the local slice.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_analysis_pipeline.py"
```

```yaml
id: ITV-IMPL-19
title: Enforce the Claude Code read-only planner boundary
mode: autonomous
hold: true
deps: [ITV-IMPL-10, ITV-IMPL-11, ITV-IMPL-12]
serves: [G2, G3, G6]
contribution: direct
criteria: [AC-3, AC-11, AC-13]
tests: [offline]
scope:
  - itv/claude_planner.py
  - tests/test_claude_planner.py
evidence: >-
  Disposable traces show allowed reads/fixed probes and zero canary reads or writes outside
  approved scope. Unsupported effective permission controls leave the route disabled.
notes: >-
  05b-setup-evaluation. Answer gate: Planner Claude Code or both. Use the corresponding
  orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_claude_planner.py"
```

```yaml
id: ITV-IMPL-20
title: Enforce the agy read-only planner boundary
mode: autonomous
hold: true
deps: [ITV-IMPL-10, ITV-IMPL-11, ITV-IMPL-12]
serves: [G2, G3, G6]
contribution: direct
criteria: [AC-3, AC-11, AC-13]
tests: [offline]
scope:
  - itv/agy_planner.py
  - tests/test_agy_planner.py
evidence: >-
  Effective permission traces show zero forbidden reads, writes or arbitrary commands and
  correct model/pool selection. If a pinned CLI cannot enforce the boundary, the route stays
  disabled.
notes: >-
  05b-setup-evaluation. Answer gate: Planner agy or both. Use the corresponding orchestration
  draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_agy_planner.py"
```

```yaml
id: ITV-IMPL-21
title: Wire shortlist-to-planner and freeze PLAN/REVISE cases
mode: autonomous
hold: true
deps: [ITV-IMPL-10, ITV-IMPL-11, ITV-IMPL-12, ITV-IMPL-18]
serves: [G2, G3, G4, G6]
contribution: direct
criteria: [AC-3, AC-4, AC-6, AC-11, AC-13]
tests: [offline]
scope:
  - itv/planner.py
  - itv/runtime.py
  - tests/test_planner.py
  - benchmarks/itv/planning/**
evidence: >-
  Normal workflow tests pass with synthetic planner outputs. Qualification packets support
  independent execution and grading for each selected tuple. No unrun or unqualified
  PLAN/REVISE route is enabled.
notes: >-
  05b-setup-evaluation. Answer gate: Planner choice and its effective permission proof.
  Analysis and applicable pilot data inherited through evaluation. Claude Code requires
  ITV-IMPL-19. agy requires ITV-IMPL-20. Selecting both requires both adapter lanes.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_planner.py"
```

```yaml
id: ITV-IMPL-22
title: Record independent scoped approvals in the dedicated bot
mode: autonomous
hold: true
deps: [ITV-IMPL-5, ITV-IMPL-10, ITV-IMPL-12, ITV-IMPL-21]
serves: [G4]
contribution: direct
criteria: [AC-5, AC-6, AC-9, AC-17]
tests: [offline]
scope:
  - itv/approval_ledger.py
  - scripts/telegram_bot.py
  - scripts/telegram_notify.py
  - tests/test_approval_ledger.py
evidence: >-
  Ledger and bot transcripts show one effect per callback, no privilege/integration
  escalation, and expired or superseded approvals rejected before execution.
notes: >-
  07-approval-ledger. Answer gate: Analysis and planner choices inherited through the 05b
  workflow. Use the corresponding orchestration draft for the test-first sequence and
  acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_approval_ledger.py"
```

```yaml
id: ITV-IMPL-23
title: Run and capture scoped disposable trials
mode: autonomous
hold: true
deps: [ITV-IMPL-11, ITV-IMPL-22]
serves: [G4]
contribution: direct
criteria: [AC-4, AC-5, AC-13]
tests: [offline]
scope:
  - itv/trial.py
  - tests/test_trial.py
  - benchmarks/itv/trial/**
evidence: >-
  Trial traces show zero protected canary reads or production effects and contain
  recovery/verification artifacts for both success and failure. Unqualified advice remains
  deferred.
notes: >-
  08-agent-executor. Answer gate: Inherits the choices required for ITV-IMPL-22. Use the
  corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_trial.py"
```

```yaml
id: ITV-IMPL-24
title: Dispatch approved project and global changes once
mode: autonomous
hold: true
deps: [ITV-IMPL-10, ITV-IMPL-11, ITV-IMPL-22, ITV-IMPL-23]
serves: [G4, G6]
contribution: direct
criteria: [AC-5, AC-6, AC-7, AC-9, AC-11]
tests: [offline]
scope:
  - itv/executor.py
  - itv/execution_dispatch.py
  - scripts/telegram_bot.py
  - tests/test_execution_dispatch.py
  - benchmarks/itv/difficulty/**
evidence: >-
  Disposable agent traces bind every attempted effect to approval, scope, exact eligible tuple
  and execution ID. Zero replays or stale authorities yield a second unverified effect.
notes: >-
  08-agent-executor. Answer gate: Inherits the choices required for ITV-IMPL-22. Use the
  corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_execution_dispatch.py"
```

```yaml
id: ITV-IMPL-25
title: Verify, roll back and recover an approved integration
mode: autonomous
hold: true
deps: [ITV-IMPL-11, ITV-IMPL-24]
serves: [G4, G6]
contribution: direct
criteria: [AC-4, AC-6, AC-7, AC-9, AC-12]
tests: [offline]
scope:
  - itv/verification.py
  - itv/rollback.py
  - tests/test_verification_rollback.py
  - benchmarks/itv/recovery/**
evidence: >-
  Disposable before/after trace shows a supported improvement or explicit unproven outcome,
  restored baseline or transparent partial recovery, and zero duplicate effects through retry.
notes: >-
  08-agent-executor. Answer gate: Inherits the choices required for ITV-IMPL-22. Use the
  corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_verification_rollback.py"
```

```yaml
id: ITV-IMPL-26
title: Prepare and record account and operator readiness gates
mode: needs-dan
hold: true
deps: [ITV-IMPL-6, ITV-IMPL-7, ITV-IMPL-11, ITV-IMPL-18, ITV-IMPL-21, ITV-IMPL-25]
serves: [G2, G3, G4, G5, G6]
contribution: direct
criteria: [AC-19, AC-20, OP-3, OP-4]
tests: [offline]
scope:
  - docs/itv-operator-gates.md
  - tests/test_operator_gate.py
evidence: >-
  Offline fixture validates which evidence is required. Dan's redacted result records exact
  Meta/Drive behavior and representative case coverage, bot ownership and grounded
  dispositions. A missing required check leaves the live gate closed.
notes: >-
  09-operator-gates. Answer gate: Inherits selected analysis and planner. Pilot data applies
  if a Gemini stage is used. Use the corresponding orchestration draft for the test-first
  sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_operator_gate.py"
  - id: operator
    kind: dan
    check: >-
      Dan verifies the intended Meta and Drive account, the dedicated bot's single update
      consumer and a representative disposition sample. Confirm the live ITV workflow uses
      the scoped approval path and leaves legacy workers and callbacks disabled. Capture OP-3
      and OP-4 sign-offs before first value. Account scheduling and qualification have their
      own lead time.
```

```yaml
id: ITV-IMPL-27
title: Trace the first explicitly approved real improvement
mode: needs-dan
hold: true
deps: [ITV-IMPL-8, ITV-IMPL-25, ITV-IMPL-26]
serves: [G2, G3, G4]
contribution: direct
criteria: [AC-2, AC-4, AC-5, AC-7, OP-2]
tests: [offline]
scope:
  - docs/itv-first-value.md
  - tests/test_first_value.py
evidence: >-
  Offline trace reproduces the guarded path. The real gate has Dan's recorded approval of the
  version, attributable acquisition, execution and verified beneficial outcome before post-
  first-value release.
notes: >-
  10-first-value. Answer gate: Inherits the choices required for ITV-IMPL-26. Use the
  corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_first_value.py"
  - id: operator
    kind: dan
    check: >-
      Dan selects a real item and provides OP-2 approval through the dedicated bot for the
      exact bounded plan, plus per-run tuple choice where applicable. The authorized owning
      agent performs the effects. Keep first value open until Dan inspects the result.
```

```yaml
id: ITV-IMPL-28
title: Roll out project-owned profiles after first value
mode: needs-dan
hold: true
deps: [ITV-IMPL-8, ITV-IMPL-10, ITV-IMPL-27]
serves: [G3]
contribution: direct
criteria: [AC-14]
tests: [offline]
scope:
  - docs/itv-profile-rollout.md
  - itv/profile_rollout.py
  - tests/test_profile_rollout.py
evidence: >-
  Recorded onboarding shows one bootstrap per selected project, loaded maintenance rules and
  no unapproved or repeat runs. Coverage and exceptions are recorded per project.
notes: >-
  12-profile-rollout. Answer gate: Inherits first-value gates. New operator input is the
  project roster and owner launch selection. Use the corresponding orchestration draft for the
  test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_profile_rollout.py"
  - id: operator
    kind: dan
    check: >-
      Dan selects the rollout project set and eligible owner launches. Collect project-owner
      validation and exceptions before closing rollout.
```

```yaml
id: ITV-IMPL-29
title: Enable routine watch and bounded creator backfill
mode: autonomous
hold: true
deps: [ITV-IMPL-3, ITV-IMPL-5, ITV-IMPL-6, ITV-IMPL-10, ITV-IMPL-27]
serves: [G5, G6]
contribution: direct
criteria: [AC-8, AC-9, AC-11, AC-17, AC-20]
tests: [offline]
scope:
  - itv/watchlist.py
  - scripts/telegram_bot.py
  - tests/test_watchlist.py
evidence: >-
  Clock/replay tests show item uniqueness, bounded backfill, daily target or recorded
  deferral, and zero unverified fallback acquisitions. Report operator-approved routine
  schedule evidence.
notes: >-
  13-watchlist-ingestion. Answer gate: Inherits the choices and operator sign-off required for
  first value. Use the corresponding orchestration draft for the test-first sequence and
  acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_watchlist.py"
```

```yaml
id: ITV-IMPL-30
title: Apply watch screening, scoring and capacity protection
mode: autonomous
hold: true
deps: [ITV-IMPL-18, ITV-IMPL-28, ITV-IMPL-29]
serves: [G5, G6]
contribution: direct
criteria: [AC-10, AC-11, AC-16]
tests: [offline]
scope:
  - itv/watch_capacity.py
  - tests/test_watch_capacity.py
  - benchmarks/itv/watch_screen/**
evidence: >-
  Fixture ledger reproduces eligibility, ranking and capacity decisions, with zero quota
  overruns, premature evictions or pending positives.
notes: >-
  14-screening-capacity. Answer gate: Inherits selected analysis and first-value gates. Use
  the corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_watch_capacity.py"
```

```yaml
id: ITV-IMPL-31
title: Deliver deduplicated digests and individual results
mode: autonomous
hold: true
deps: [ITV-IMPL-22, ITV-IMPL-30]
serves: [G2, G5, G6]
contribution: direct
criteria: [AC-9, AC-12, AC-17]
tests: [offline]
scope:
  - itv/digest.py
  - scripts/telegram_notify.py
  - tests/test_digest.py
  - benchmarks/itv/digest/**
evidence: >-
  Bot double trace shows zero duplicate or missing individual dispositions, one logical digest
  from screened watch outcomes and separate per-proposal approvals. Advisory text cannot alter
  bindings or add unsupported claims.
notes: >-
  15-digest-retention. Answer gate: Inherits the choices required for first value. Use the
  corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_digest.py"
```

```yaml
id: ITV-IMPL-32
title: Retain evidence according to outcome tier
mode: autonomous
hold: true
deps: [ITV-IMPL-25, ITV-IMPL-29, ITV-IMPL-31]
serves: [G4, G5, G6]
contribution: direct
criteria: [AC-7, AC-9, AC-12]
tests: [offline]
scope:
  - itv/retention.py
  - tests/test_retention.py
evidence: >-
  Retention fixtures show only eligible local artifacts removed, recoverable failures and no
  losses from active approval or execution chains.
notes: >-
  15-digest-retention. Answer gate: Inherits the choices required for first value. Use the
  corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_retention.py"
```

```yaml
id: ITV-IMPL-33
title: Qualify release recovery across the ITV workflow
mode: autonomous
hold: true
deps: [ITV-IMPL-25, ITV-IMPL-29, ITV-IMPL-30, ITV-IMPL-31, ITV-IMPL-32]
serves: [G2, G3, G4, G5, G6]
contribution: direct
criteria: [AC-9, AC-11, AC-12, AC-13, AC-19]
tests: [offline]
scope:
  - tests/test_itv_release.py
  - tests/fixtures/itv_release/**
  - docs/itv-release.md
evidence: >-
  Focused end-to-end matrix and one full suite support a release review. All required live
  checks link to actual account and first-value evidence. No enabling change follows merely
  from candidate test success.
notes: >-
  16-recovery-release. Answer gate: Inherits first-value and selected route gates. Use the
  corresponding orchestration draft for the test-first sequence and acceptance evidence.
verifications:
  - id: offline
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_itv_release.py"
```

## Parked task blocks

The prior graph is retained below in text fences. `03a-mailbox-poller` and the earlier direct acquisition gate are superseded by Meta/Drive. The rest of the previous phase descriptions are historical and their current paths are in the graph above. The legacy anonymous corpus tooling remains reference evidence for the representative MEDIA check. The old separate trials block is replaced by the scoped trial lane.

### GOALS revision 3 graph

The revision 3 plan defined these phases and acceptance evidence. `01-runtime-evidence`
and `04-quota-adapter` graduated from the roadmap after acceptance. The bridge tests
superseded `02-acquisition-gate` and `OP-1`. Phase `08-agent-executor` includes the
isolated trials previously planned as `06-safe-experiments`. The Maestro P13 pilot
is off ITV. Operator phases `09` and `12`, first value, profile tooling, and
post-first-value watchlists were held in this graph.

```text
id: 03a-mailbox-poller
task_class: feature
risk: low
complexity: 3
mode: autonomous
deps: []
serves: [G2, G6]
contribution: {G2: enabling, G6: direct}
criteria: [AC-9, AC-19]
evidence: Offline mailbox protocol, replay, and secret-canary results.
scope:
  - itv/mailbox_poller.py
  - tests/test_mailbox_poller.py
  - tests/fixtures/mailbox/**
verifications:
  - id: AC-19
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_mailbox_poller.py"
title: "Implement the server-side Instinct mailbox v2 poller"
notes: >
  docs/PLAN.md phase 03a and docs/REASSESSMENT-2026-12.md section 2. Implement the
  ~2 minute configurable poll, response and Drive-link parsing, answered labels,
  closure, issue-body replies, SERVER records, durable correlation and replay,
  and untrusted-text and secret boundaries. Cover both directions with an offline
  GitHub API double. The poller supports Instinct acquisition, discovery, research,
  and profile exchange. Human-facing Telegram and approvals belong to ITV's bot.
```

```text
id: 05a-server-profile
task_class: feature
risk: low
complexity: 3
mode: autonomous
deps: [03a-mailbox-poller]
serves: [G3]
contribution: direct
criteria: [AC-15, AC-18]
evidence: Local fixture profile and a captured mailbox publication.
title: "Refresh and publish deterministic local-only server status"
notes: >
  docs/PLAN.md phase 05a. Discover local-only facts within configured roots and
  timestamp them with staleness and missing-section flags. Publish the secret-free
  result through mailbox v2, with Drive links for long payloads. Instinct can scan
  server projects with a GitHub remote synced to it via GitHub. Verify AC-15
  and AC-18 with local filesystem and mailbox doubles.
```

```text
id: 03b-intake-and-shorts
task_class: feature
risk: low
complexity: 3
mode: autonomous
deps: [03a-mailbox-poller]
serves: [G2, G5]
contribution: {G2: direct, G5: enabling}
criteria: [AC-9, AC-17, AC-20]
evidence: Offline intake routing, deduplication, and submitted-item confirmation cases.
scope:
  - itv/**
  - scripts/**
  - tests/**
  - conftest.py
  - requirements.txt
  - .env.example
verifications:
  - id: AC-20
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_intake.py"
title: "Dedicated ITV bot intake, Instinct suggestions, and YouTube audio"
notes: >
  docs/PLAN.md phase 03b. Accept Dan's Instagram reels/posts and YouTube videos
  through the dedicated ITV Telegram bot already used by ITV Maestro.
  project.yaml references TELEGRAM_BOT_TOKEN by name. Keep one consumer for
  incoming updates and route individual item replies through the bot. Accept
  Instinct suggestions through 03a, route Instagram acquisition to Instinct and
  YouTube audio to the server, and persist deduplicated jobs and dispositions.
  Require Dan's bot confirmation before using a cross-platform candidate for a
  specific submitted item. X submissions require a future test. TikTok and
  YouTube Shorts creator-profile backfill fallback belongs to 13.
```

```text
id: 05b-setup-evaluation
task_class: feature
risk: low
complexity: 4
mode: autonomous
deps: [03b-intake-and-shorts, 05a-server-profile, 04-quota-adapter]
serves: [G2, G3]
contribution: direct
criteria: [AC-2, AC-3, AC-4, AC-15]
evidence: Fixture dispositions grounded in local status and acquisition evidence.
title: "Ground dispositions and bounded plans in acquisition and setup evidence"
notes: >
  docs/PLAN.md phase 05b. Combine acquisition and research evidence with local
  status and targeted read-only checks. Produce a bounded plan with baseline,
  verification, and rollback where warranted, a reasoned no-action, or a
  transparent failure. Verify AC-2, AC-3, AC-4, and AC-15.
```

```text
id: 07-approval-ledger
task_class: feature
risk: low
complexity: 3
mode: autonomous
deps: [05b-setup-evaluation]
serves: [G4]
contribution: direct
criteria: [AC-5, AC-6]
evidence: Offline ledger results for approval scope, expiry, and changed plans.
scope:
  - itv/**
  - scripts/**
  - tests/**
verifications:
  - id: AC-5
    kind: auto
    cmd: "/home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_approval_ledger.py"
title: "Scoped approvals through the dedicated ITV bot and server ledger"
notes: >
  docs/PLAN.md phase 07. Send prompts and accept Dan's decisions through the
  dedicated ITV bot. Verify separate privileged-step and bounded-plan scopes,
  Approve/Decline/Approve-with-notes, expiry, and renewed approval after material
  deviation. Raw mailbox data grants no approvals. ADR 0001, AC-5, and AC-6.
```

```text
id: 08-agent-executor
task_class: feature
risk: low
complexity: 4
mode: autonomous
deps: [07-approval-ledger]
serves: [G4]
contribution: direct
criteria: [AC-4, AC-6, AC-7, AC-13]
evidence: Verification and rollback traces on disposable targets.
title: "Route approved plans to project and global agents, verify, and recover"
notes: >
  docs/PLAN.md phase 08. Execute each approved scope once, including disposable
  isolated trials for untrusted tools. Record verification evidence, roll back
  failed integrations where feasible, and halt material deviations for renewed
  approval. ADR 0004, AC-4, AC-6, AC-7, and AC-13.
```

```text
id: 09-operator-gates
task_class: manual_prep
risk: low
complexity: 1
mode: needs-dan
hold: true
deps: [08-agent-executor]
serves: [G2, G3, G4]
contribution: direct
criteria: [OP-2, OP-3]
evidence: Dan's sign-off with the bot approval record and disposition sample.
title: "Verify dedicated ITV bot approvals and review real dispositions"
notes: >
  docs/PLAN.md phase 09. Dan checks required mailbox and Drive access, verifies
  the dedicated ITV bot approval path with a real recorded approval, and reviews
  a sample of grounded dispositions. Keep credentials out of evidence.
```

```text
id: 10-first-value
task_class: feature
risk: high
complexity: 4
mode: autonomous
hold: true
deps: [09-operator-gates, 11-profile-tooling]
serves: [G2, G3, G4]
contribution: direct
criteria: [AC-2, AC-4, AC-7, OP-2]
evidence: Trace of a real approved live change with verification.
title: "Verify one beneficial live change from a real item"
notes: >
  docs/PLAN.md phase 10. One real selected Instagram reel/post, YouTube video,
  or Instinct suggestion yields an evidence-backed outcome and a verified
  beneficial change through its target agent after Dan explicitly approves
  through the dedicated ITV bot. OP-2 requires a real approval.
```

```text
id: 11-profile-tooling
task_class: feature
risk: low
complexity: 2
mode: autonomous
hold: true
deps: [01-runtime-evidence]
serves: [G3]
contribution: direct
criteria: [AC-14]
evidence: Project-owned profile update and validation results.
title: "PROJECT-PROFILE.md contract, one-time setup skill, placement guidance, deterministic validation"
notes: >
  docs/PLAN.md phase 11. Pilot project has a valid useful profile. Another
  project's agent can bootstrap one from the same skill. Material updates
  modify it in-session and minor tasks do not launch profile jobs. ADR 0002.
```

```text
id: 12-profile-rollout
task_class: manual_prep
risk: low
complexity: 1
mode: needs-dan
hold: true
deps: [10-first-value, 11-profile-tooling]
serves: [G3]
contribution: direct
criteria: [AC-14]
evidence: Operator-selected onboarding set and project-owned profile records.
title: "Roll out the profile setup across Dan's projects"
notes: >
  docs/PLAN.md phase 12. Dan confirms the project set. Project agents create or
  maintain their own profiles and record exceptions.
```

```text
id: 13-watchlist-ingestion
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [10-first-value, 03a-mailbox-poller, 04-quota-adapter]
serves: [G5, G6]
contribution: direct
criteria: [AC-8, AC-9, AC-20]
evidence: Scheduled discovery and verified fallback fixtures with replay results.
title: "Daily Instagram discovery, verified creator backfill fallback, and deduplication"
notes: >
  docs/PLAN.md phase 13. Schedule daily Instagram discovery via Instinct and
  persist deduplication, retries, and deferrals. After an Instagram backfill
  failure, find candidate TikTok or YouTube Shorts creator profiles and send
  each link through the dedicated ITV bot. Wait for Dan to verify each profile
  before scraping it. Instinct handles verified TikTok acquisitions and ITV
  handles verified YouTube Shorts audio. Verify AC-8, AC-9, and AC-20.
```

```text
id: 14-screening-capacity
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [13-watchlist-ingestion, 12-profile-rollout]
serves: [G5, G6]
contribution: direct
criteria: [AC-10, AC-11, AC-16]
evidence: Budget, scoring, capacity, and probation fixture results.
title: "Cheap screening, quota-aware budgeting, creator scoring, probation and conditional eviction"
notes: >
  docs/PLAN.md phase 14. Test 20 resolved items, uncertain outcomes, resource-cost
  scoring with success-rate fallback, eviction only at capacity, and queueing
  when full. Budget the work according to QuotaPulse and mailbox batch limits.
```

```text
id: 15-digest-retention
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [07-approval-ledger, 13-watchlist-ingestion]
serves: [G5, G6]
contribution: direct
criteria: [AC-12, AC-17]
evidence: Digest, per-plan bot approvals, and retention fixture results.
title: "Dedicated ITV bot watchlist digests, per-plan approvals, and retention"
notes: >
  docs/PLAN.md phase 15. Send watch findings through the dedicated ITV bot as a
  digest with independent proposal approval scopes. Deliver manual dispositions
  individually and preserve required evidence under outcome-tier cleanup.
  Verify AC-17 and AC-12.
```

```text
id: 16-recovery-release
task_class: feature
risk: low
complexity: 3
mode: autonomous
hold: true
deps: [14-screening-capacity, 15-digest-retention]
serves: [G2, G4, G5, G6]
contribution: direct
criteria: [AC-9, AC-11, AC-12, AC-13, AC-19]
evidence: Interrupted-run and security regression results.
title: "Metrics, interrupted-run replay, security regression and operational checks"
notes: >
  docs/PLAN.md phase 16. Test restart across the mailbox, queue and executor,
  storage cleanup, failing acquisition, rejected or expired approval, quota
  depletion, and tool-install failure. Require zero hidden mutations, duplicate
  effects, and quota overspend.
```




### Earlier tasks still present on the pre-reconciliation main branch

```text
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

```text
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

```text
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

```text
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
