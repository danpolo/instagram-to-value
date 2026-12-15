# Roadmap — Instagram to Value

[PLAN revision 7](PLAN.md), [GOALS revision 6](GOALS.md) and [ADR 0006](adr/0006-pointer-first-workflow-registry.md) govern these work items. Dan approved revision 7 for implementation (2026-12-15).

The lanes run as orchestrator lanes (Claude Code Sonnet implements, agy reviews), one brief per task. Every task stays `hold: true` so that Maestro does not also dispatch it. Lanes 1-10 do not need Gate 0 and can start now in dependency order. Lanes 11-14 wait for Gate 0. Active work budgets exclude approval and natural-work observation.

Release gates: (1) ITV-GATE0 / OP-4a; (2) ITV-IMPL-13 offline slice, reviewed and merged to a pinned `main`; (3) OP-4b and OP-3; (4) OP-2 first value; (5) watch smoke, then ITV-IMPL-14's routine entry point.

### ITV-GATE0 — Smoke-test Meta.ai scheduled output (OP-4a)

```yaml
id: ITV-GATE0
title: Smoke-test Meta.ai scheduled output
mode: needs-dan
dispatch: manual
hold: true
deps: []
task_class: research
risk: low
est_time: 30 min of Dan's time over about 5 hours
short_desc: >-
  Run the real Meta.ai scheduled tasks and see what lands in Drive before any code assumes its shape.
contribution: direct
serves:
- G2
- G6
criteria:
- OP-4
evidence: >-
  Exported text of at least two scheduled Saved runs (with overlap, an empty run, a visible gap and a
  separate creator backfill request), the control-file read result, and a written folder, Doc and
  parser contract.
notes: >-
  Release gate 1. Blocks only the Drive poller (ITV-IMPL-11) and parser (ITV-IMPL-12) and what follows
  them. Dan's steps are in the orchestration inbox file ITV-GATE0-steps.md.
verifications:
- id: ITV-gate0
  kind: dan
  check: Dan has run the Gate 0 steps and the exports are saved as evidence.
```

### ITV-IMPL-1 — Build the registry and shared record types

```yaml
id: ITV-IMPL-1
title: Build the registry and shared record types
mode: autonomous
hold: true
deps: []
scope:
- itv/records.py
- itv/registry.py
- tests/test_registry.py
task_class: feature
risk: low
est_time: 120 min
short_desc: >-
  Store posts, tools, sources, claims and delivery work in one local database. Replays add nothing twice.
contribution: direct
serves:
- G2
- G6
criteria:
- AC-9
- AC-19
evidence: >-
  All registry tests pass. A second run over the same inputs changes no row counts. The public method list and schema are written into the status file for lanes 3, 4, 6, 11 and 12.
notes: >-
  Starts now. Full brief: orchestration draft ITV-IMPL-1.md. PLAN § Tool/Idea Registry (table, pragmatic v1 dedupe, I9).
verifications:
- id: ITV-1-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_registry.py
```

### ITV-IMPL-2 — Add capped zero-spend search and text routes

```yaml
id: ITV-IMPL-2
title: Add capped zero-spend search and text routes
mode: autonomous
hold: true
deps: []
scope:
- itv/routes.py
- tests/test_routes.py
- tests/fixtures/itv_routes/**
task_class: feature
risk: low
est_time: 110 min
short_desc: >-
  Fetch public evidence and ask a free text model, with hard limits and no paid fallback.
contribution: direct
serves:
- G6
criteria:
- AC-11
evidence: >-
  All route tests pass offline with zero network access.
notes: >-
  Starts now. Full brief: orchestration draft ITV-IMPL-2.md. PLAN § Skeptical audit, listicle cap, and routing (local-first $0 stack).
verifications:
- id: ITV-2-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_routes.py
```

### ITV-IMPL-3 — Check the single global workflow profile

```yaml
id: ITV-IMPL-3
title: Check the single global workflow profile
mode: autonomous
hold: true
deps:
- ITV-IMPL-1
scope:
- itv/workflow_profile.py
- docs/workflow-profile-template.md
- tests/test_workflow_profile.py
task_class: feature
risk: low
est_time: 100 min
short_desc: >-
  Keep one dated description of Dan's harnesses, tools and skills, and share only its curated fields.
contribution: direct
serves:
- G3
criteria:
- AC-14
- AC-15
- AC-18
evidence: >-
  Schema, stale/unknown and owned-tool fixtures pass; bundle bytes contain no canary, hostname, home path, account or share ID, or raw log.
notes: >-
  Starts now (once lane 1 is merged). Full brief: orchestration draft ITV-IMPL-3.md. PLAN § One global workflow profile.
verifications:
- id: ITV-3-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_workflow_profile.py
```

### ITV-IMPL-4 — Extract pointers from saved entries

```yaml
id: ITV-IMPL-4
title: Extract pointers from saved entries
mode: autonomous
hold: true
deps:
- ITV-IMPL-1
scope:
- itv/pointers.py
- tests/test_pointers.py
- tests/fixtures/itv_saved_audit/**
task_class: feature
risk: low
est_time: 120 min
short_desc: >-
  Turn each saved entry into named tools and claims, drop empty comment-bait, and keep rebuttals.
contribution: direct
serves:
- G2
- G5
criteria:
- AC-20
evidence: >-
  15/15 expected registry outcomes in both orders, with zero invented entities.
notes: >-
  Starts now (once lane 1 is merged). Full brief: orchestration draft ITV-IMPL-4.md. PLAN § Drive intake step 5 and § Offline qualification fixture. Input is the `itv/records.py` parsed entry, so this does not depend on the Drive text format.
verifications:
- id: ITV-4-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_pointers.py
```

### ITV-IMPL-5 — Audit candidates and cap listicle research

```yaml
id: ITV-IMPL-5
title: Audit candidates and cap listicle research
mode: autonomous
hold: true
deps:
- ITV-IMPL-2
- ITV-IMPL-3
- ITV-IMPL-4
scope:
- itv/audit.py
- tests/test_audit.py
- tests/fixtures/itv_audit/**
task_class: feature
risk: low
est_time: 120 min
short_desc: >-
  Check promising tools against primary sources and Dan's setup, at most five new ones per post.
contribution: direct
serves:
- G2
- G3
- G6
criteria:
- AC-3
- AC-21
evidence: >-
  Cited dispositions for the strong fixture candidates; the >5 case researches exactly 5 and offers the rest; unchanged replay starts zero research.
notes: >-
  Starts now (once lanes 2, 3 and 4 are merged). Full brief: orchestration draft ITV-IMPL-5.md. PLAN § Skeptical audit, listicle cap, and routing; § Pragmatic v1 deduplication (re-audit triggers).
verifications:
- id: ITV-5-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_audit.py
```

### ITV-IMPL-6 — Run the one Telegram consumer for selections and replies

```yaml
id: ITV-IMPL-6
title: Run the one Telegram consumer for selections and replies
mode: autonomous
hold: true
deps:
- ITV-IMPL-1
scope:
- itv/telegram_workflow.py
- scripts/itv_bot.py
- tests/test_itv_telegram_workflow.py
task_class: feature
risk: high
est_time: 120 min
short_desc: >-
  Match links Dan sends to saved posts, reply once, and handle pick-list and merge questions.
contribution: direct
serves:
- G2
- G5
criteria:
- AC-2
- AC-17
evidence: >-
  Offline adapter shows one disposition per selected post, an explicit gap, zero duplicate sends and zero network calls.
notes: >-
  Starts now (once lane 1 is merged). Full brief: orchestration draft ITV-IMPL-6.md. PLAN § Drive intake step 6, § Pragmatic v1 deduplication (merge prompt), I9.
verifications:
- id: ITV-6-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_itv_telegram_workflow.py
```

### ITV-IMPL-7 — Prepare reviewable changes and collect exact approvals

```yaml
id: ITV-IMPL-7
title: Prepare reviewable changes and collect exact approvals
mode: autonomous
hold: true
deps:
- ITV-IMPL-6
scope:
- itv/approval.py
- itv/change_plan.py
- tests/test_approval.py
task_class: feature
risk: high
est_time: 110 min
short_desc: >-
  Show Dan the exact change, its risks and undo path, and accept only an approval for that version.
contribution: direct
serves:
- G4
criteria:
- AC-5
evidence: >-
  Zero grants without the matching recorded Telegram approval.
notes: >-
  Starts now (once lane 6 is merged). Full brief: orchestration draft ITV-IMPL-7.md. PLAN § Approval, passive trial, and check-in (prepare and gate). ADR 0001.
verifications:
- id: ITV-7-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_approval.py
```

### ITV-IMPL-8 — Apply an approved change once and restore it

```yaml
id: ITV-IMPL-8
title: Apply an approved change once and restore it
mode: autonomous
hold: true
deps:
- ITV-IMPL-7
scope:
- itv/workflow_change.py
- tests/test_workflow_change.py
task_class: feature
risk: high
est_time: 120 min
short_desc: >-
  Back up, apply the exact approved change once, and prove it can be undone.
contribution: direct
serves:
- G4
- G6
criteria:
- AC-6
- AC-13
evidence: >-
  Scope denial, interrupted apply, verified restore and conflict surfacing pass on temporary trees.
notes: >-
  Starts now (once lane 7 is merged). Full brief: orchestration draft ITV-IMPL-8.md. PLAN § Approval, passive trial, and check-in (apply once, stop and rollback). ADRs 0001, 0004.
verifications:
- id: ITV-8-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_workflow_change.py
```

### ITV-IMPL-9 — Run session-counted trials and ask Keep or Revert

```yaml
id: ITV-IMPL-9
title: Run session-counted trials and ask Keep or Revert
mode: autonomous
hold: true
deps:
- ITV-IMPL-8
scope:
- itv/passive_trial.py
- tests/test_passive_trial.py
task_class: feature
risk: low
est_time: 100 min
short_desc: >-
  Watch the change across N real sessions, then ask Dan once whether to keep it.
contribution: direct
serves:
- G4
- G6
criteria:
- AC-4
- AC-7
evidence: >-
  Fake telemetry and Telegram show the full trial and stop/restore branches with zero duplicate check-ins.
notes: >-
  Starts now (once lane 8 is merged). Full brief: orchestration draft ITV-IMPL-9.md. PLAN § Trial window (strictly session-based) and check-in.
verifications:
- id: ITV-9-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_passive_trial.py
```

### ITV-IMPL-10 — Prove the read-only planner boundary for agy and Claude Code

```yaml
id: ITV-IMPL-10
title: Prove the read-only planner boundary for agy and Claude Code
mode: autonomous
hold: true
deps:
- ITV-IMPL-7
scope:
- itv/planner.py
- itv/quota.py
- tests/test_planner.py
- tests/test_quota.py
task_class: feature
risk: high
est_time: 110 min
short_desc: >-
  Use an agent only to plan, with writes and commands verifiably blocked, on whichever quota has room.
contribution: direct
serves:
- G4
- G6
criteria:
- AC-11
- AC-22
evidence: >-
  Offline boundary tests pass for both harnesses; the live canary result for each is reported separately, never assumed.
notes: >-
  Starts now (once lane 7 is merged). Full brief: orchestration draft ITV-IMPL-10.md. PLAN § Prepare a reviewable change and release gate 2.
verifications:
- id: ITV-10-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_planner.py tests/test_quota.py
```

### ITV-IMPL-11 — Poll Meta.ai reports from Drive, read-only

```yaml
id: ITV-IMPL-11
title: Poll Meta.ai reports from Drive, read-only
mode: autonomous
hold: true
deps:
- ITV-GATE0
- ITV-IMPL-1
scope:
- itv/drive_intake.py
- tests/test_drive_intake.py
- tests/fixtures/drive_intake/**
task_class: feature
risk: low
est_time: 100 min
short_desc: >-
  Export new and changed reports without ever writing to Drive, and keep failures visible.
contribution: direct
serves:
- G2
- G6
criteria:
- AC-12
- AC-19
evidence: >-
  All intake tests pass with zero Drive-write commands.
notes: >-
  After Gate 0. Full brief: orchestration draft ITV-IMPL-11.md. PLAN § Drive intake steps 1-3, with the folder layout and mutable-vs-new-Doc rule frozen by Gate 0.
verifications:
- id: ITV-11-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_drive_intake.py
```

### ITV-IMPL-12 — Parse real Meta.ai report text

```yaml
id: ITV-IMPL-12
title: Parse real Meta.ai report text
mode: autonomous
hold: true
deps:
- ITV-GATE0
- ITV-IMPL-1
scope:
- itv/drive_parser.py
- tests/test_drive_parser.py
- tests/fixtures/drive_parser/**
task_class: feature
risk: low
est_time: 100 min
short_desc: >-
  Split the real exported text into posts, keeping incomplete entries and naming what could not be read.
contribution: direct
serves:
- G2
- G5
criteria:
- AC-19
- AC-20
evidence: >-
  Every Gate 0 export parses to the expected entries; only unparseable blocks are quarantined, each with a visible gap.
notes: >-
  After Gate 0. Full brief: orchestration draft ITV-IMPL-12.md. PLAN § Drive intake steps 4-5 and the Gate 0 parser contract.
verifications:
- id: ITV-12-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_drive_parser.py
```

### ITV-IMPL-13 — Wire the pilot and pass the offline release gate

```yaml
id: ITV-IMPL-13
title: Wire the pilot and pass the offline release gate
mode: autonomous
hold: true
deps:
- ITV-IMPL-5
- ITV-IMPL-9
- ITV-IMPL-10
- ITV-IMPL-11
- ITV-IMPL-12
scope:
- scripts/itv_pilot.py
- docs/itv-pilot.md
- tests/test_itv_pilot.py
task_class: feature
risk: high
est_time: 120 min
short_desc: >-
  One command runs saved posts through the whole workflow; the 15 real posts must all come out right.
contribution: direct
serves:
- G2
- G3
- G4
- G6
criteria:
- AC-12
- AC-20
- OP-2
- OP-3
- OP-4
evidence: >-
  Full offline gate green (15/15, zero duplicate jobs or effects), both planner boundary results linked, and an operator evidence form. Live sign-off is Dan's and separate.
notes: >-
  After Gate 0. Full brief: orchestration draft ITV-IMPL-13.md. PLAN § Runtime entry points, lean qualification, and release (gates 2-4).
verifications:
- id: ITV-13-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_itv_pilot.py
- id: ITV-first-value
  kind: dan
  check: Dan signs off on live Drive polling, a sample of live dispositions and one approved improvement kept after its session-counted trial (OP-4, OP-3, OP-2).
```

### ITV-IMPL-14 — Watch creators and send digests

```yaml
id: ITV-IMPL-14
title: Watch creators and send digests
mode: autonomous
hold: true
deps:
- ITV-IMPL-13
scope:
- itv/watch.py
- scripts/itv_watch.py
- docs/itv-watch.md
- tests/test_itv_watch.py
task_class: feature
risk: low
est_time: 115 min
short_desc: >-
  After the first kept improvement, process watched creators and backfill without duplicates.
contribution: direct
serves:
- G5
- G6
criteria:
- AC-8
- AC-10
- AC-16
evidence: >-
  Overlap, capacity, quota, retention and digest tests pass with the routine entry point still disabled.
notes: >-
  After Gate 0 (also held until OP-2 to enable). Full brief: orchestration draft ITV-IMPL-14.md. PLAN § Drive intake step 2 and release gate 5.
verifications:
- id: ITV-14-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_itv_watch.py
```
