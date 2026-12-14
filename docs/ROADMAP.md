# Roadmap — Instagram to Value

[PLAN revision 6](PLAN.md), [GOALS revision 5](GOALS.md) and [ADR 0006](adr/0006-pointer-first-workflow-registry.md) govern these work items. Maestro reads the fenced YAML task blocks. The orchestrator dispatches them in dependency order after Dan approves revision 6 under charter §1.3a and reviewed prerequisites are on main. All entries start held.

Reuse accepted DATA-001/002 and the existing QuotaPulse adapter. The optional read-only planner and daily Gemini handoff are deferred. A strong candidate should first use a bounded local diff or recipe. The account-backed first-value lane records operator evidence before routine watch/backfill starts. Active implementation budgets exclude approval and natural-work observation windows.

### ITV-IMPL-1 — Export Meta reports from Drive

```yaml
id: ITV-IMPL-1
title: Export Meta reports from Drive
mode: autonomous
hold: true
deps: []
scope:
- itv/drive_intake.py
- tests/test_drive_intake.py
- tests/fixtures/drive_intake/**
task_class: feature
risk: low
est_time: 110 min
short_desc: Read Meta's Google Doc reports through the private Drive inbox. Preserve named tools
  and visible gaps when visual descriptions are incomplete.
contribution: direct
serves:
- G2
- G6
criteria:
- AC-12
- AC-19
evidence: Export and parse fixtures pass, with zero Drive-write commands. A failed or changing export
  cannot advance its successful receipt. Merge readiness includes the export schema consumed by lane
  2.
notes: >-
  Freeze a small export shape from the local Saved audit. Add failing cases for tabs and numbered
  entries, multiline/blank fields, same shortcode URL variants, partial blocks, visible gaps
  and a same-ID corrected export. Cover explicit no-new-post heartbeats, ambiguous empty exports and
  read-only root/argument enforcement. Implement a pinned rclone adapter with a configured read-only
  folder, UTF-8 Doc-to-txt export, a local byte/time bound and temp-to-final staging. Keep stream,
  document ID, observed version/digest and export-local entry pointers. Join list/read identity and
  retry if the Doc changes in between. Return typed export and entry records with gap reasons.
  Preserve valid siblings after a bad block. Surface missing/permission/empty ambiguity without
  checkpointing a successful version. Use a fake rclone runner and local scratch only.
verifications:
- id: ITV-1-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_drive_intake.py
```

### ITV-IMPL-2 — Merge tool and idea evidence

```yaml
id: ITV-IMPL-2
title: Merge tool and idea evidence
mode: autonomous
hold: true
deps:
- ITV-IMPL-1
scope:
- itv/registry.py
- itv/pointers.py
- tests/test_registry.py
- tests/fixtures/itv_saved_audit/**
task_class: feature
risk: low
est_time: 120 min
short_desc: Split Saved lists into individual ideas, merge repeated sources and preserve rebuttals.
  Use 15 real posts to qualify extraction and replay.
contribution: direct
serves:
- G2
- G5
- G6
criteria:
- AC-2
- AC-9
- AC-19
- AC-20
evidence: '15/15 expected registry outcomes in both input orders, one six-post Graphify entity with
  the linked counter-claim, zero entities for #2 and zero duplicate work on replay.'
notes: >-
  Freeze the exact 15 audit rows and separate expected registry outcomes from PLAN. The raw export
  fixture keeps text available to the extractor; expected outcomes must stay private to test
  assertions. Add failing tests for #2, five-tool lists, repeated TokenEconomizer, all six Graphify
  links, #28's critique, owned aliases, blank #22, and reverse order. Implement the SQLite receipt,
  post/evidence, entity, alias, source-link, claim and event records. Use deterministic extraction
  for identifiable pointers and a structured unresolved handoff for uncertain identities. Exercise
  correction/replay, provisional identity promotion and attribution-preserving merge via
  transactions. Commit the receipt, valid evidence revisions and coalesced research or disposition
  intents in one transaction. A correction can reopen analysis for a material change while replay
  does not. Bind aliases with disambiguating evidence and leave conflicting candidates separate for
  review. Expose status seed/event and read methods for later lanes. Include replay/restart of
  uncommitted transactions with zero duplicate intents.
verifications:
- id: ITV-2-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_registry.py
```

### ITV-IMPL-3 — Check a single global workflow profile

```yaml
id: ITV-IMPL-3
title: Check a single global workflow profile
mode: autonomous
hold: true
deps:
- ITV-IMPL-2
scope:
- itv/workflow_profile.py
- docs/workflow-profile-template.md
- tests/test_workflow_profile.py
task_class: feature
risk: low
est_time: 100 min
short_desc: Give recommendations a current view of the tools, skills and harnesses Dan uses. Check
  this profile locally and share only its curated fields.
contribution: direct
serves:
- G3
criteria:
- AC-3
- AC-14
- AC-15
- AC-18
evidence: Schema, stale/unknown and owned-tool fixtures pass. Export bytes contain no canaries, paths,
  account IDs or raw logs. Registry-driven lifecycle changes appear on a deterministic refresh.
notes: Add failing fixtures for missing headings or review date, duplicate keys, invalid statuses,
  stale and drifted facts, missing/timeout commands and secret/private-data canaries. Implement the
  small Markdown template and validator, fixed allowlisted probes and 30-day/drift staleness handling.
  Confirm/adopt only explicitly seeded owned tools such as OmniRoute and Herdr with attribution.
  Render the lifecycle section from the registry rather than keeping two independent statuses. Build
  the curated outbound summary from fixed approved fields. Supply a mock snapshot to research while
  keeping the actual local profile under a configured runtime data directory. Do not run broad inventory
  or credential-bearing commands.
verifications:
- id: ITV-3-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_workflow_profile.py
```

### ITV-IMPL-4 — Audit candidates against public evidence

```yaml
id: ITV-IMPL-4
title: Audit candidates against public evidence
mode: autonomous
hold: true
deps:
- ITV-IMPL-3
scope:
- itv/research.py
- tests/test_research.py
- tests/fixtures/itv_research/**
task_class: feature
risk: low
est_time: 120 min
short_desc: Check promising saves against primary sources, maintenance, workflow fit and actual overhead.
  Start with the small local free-search and text route.
contribution: direct
serves:
- G2
- G3
- G6
criteria:
- AC-3
- AC-4
- AC-11
- AC-20
evidence: The real-post fixtures produce cited dispositions and explain unsupported savings. Route
  exhaustion defers without metered fallback. Keep fixture logs and a proposed no-spend smoke for
  lane 8.
notes: 'Add failing cases for ambiguous identity, unverified numbers, an attached counter-claim,
  a stale setup fact, incompatible or owned tools, mismatched citations, malicious retrieved text
  and exhausted search/text budgets. Implement one bounded local SearXNG route, Tavily fallback and
  one zero-spend text adapter with allowlisted public/curated inputs and local caps. Use current
  provider receipts at live admission. Account for ambiguous calls, use fetch time/size bounds, allow
  public HTTP(S) and recheck hosts and addresses on redirects. Treat extraction/advisory output as
  typed data. Record dated maintenance/issues, material claims and counter-claims, actual overhead,
  compatibility/overlap, alternatives and one grounded disposition per entity. Use the same audit
  on #1/#5/#6/#14 and Graphify. Keep Gemini batch and optional agent planner disabled.'
verifications:
- id: ITV-4-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_research.py
```

### ITV-IMPL-5 — Connect selected links and approvals in Telegram

```yaml
id: ITV-IMPL-5
title: Connect selected links and approvals in Telegram
mode: autonomous
hold: true
deps:
- ITV-IMPL-4
scope:
- itv/telegram_workflow.py
- itv/approval.py
- scripts/telegram_bot.py
- tests/test_itv_telegram_workflow.py
task_class: feature
risk: high
est_time: 120 min
short_desc: Use the dedicated bot to match selected links and collect exact approvals. Show the source
  and change so Dan can decide safely in Telegram.
contribution: direct
serves:
- G2
- G4
- G5
criteria:
- AC-2
- AC-5
- AC-17
- AC-20
evidence: Offline one-consumer adapter demonstrates one disposition, an explicit evidence gap, zero
  stale/duplicate/privileged-only applies and no network calls. Live bot routing is verified in lane
  8.
notes: >-
  Add failing simulated-update cases for one logical Save/bot selection, 24-hour missing-match gap
  followed by late evidence, unrelated/duplicate/expired callbacks, privileged approval without apply
  permission, and notes that alter scope. Route through the dedicated consumer, authenticate Dan's
  chat/user, and bind selection and reply intents to SQLite keys. Explicit YouTube submits use the
  exact ID through a qualified existing transport when available and surface an evidence gap
  otherwise. Keep unrelated legacy entry points stable while routing rev 6 Instagram away from legacy
  acquisition. Implement immutable plan versions and separate scoped approval records. Show source,
  bounded diff/steps, privileges, checks and restore. Accept Approve, Decline or Approve with notes
  and reject stale or unauthorized versions. Add durable outbound intents and a callback registration
  interface for lane 7 with the same authorization checks. Reconcile uncertain sends before retrying.
  Late evidence after a gap produces a keyed follow-up.
verifications:
- id: ITV-5-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_itv_telegram_workflow.py
```

### ITV-IMPL-6 — Apply and restore an authorized change once

```yaml
id: ITV-IMPL-6
title: Apply and restore an authorized change once
mode: autonomous
hold: true
deps:
- ITV-IMPL-5
scope:
- itv/workflow_change.py
- itv/quota.py
- tests/test_workflow_change.py
- tests/test_quota.py
task_class: feature
risk: high
est_time: 120 min
short_desc: Apply an approved reversible rule or skill change with a recovery record. Verify scope,
  quota and rollback before live use.
contribution: direct
serves:
- G4
- G6
criteria:
- AC-5
- AC-6
- AC-7
- AC-11
- AC-12
- AC-13
evidence: Scope denial, recovered interruption, smoke/restore and quota regressions pass. An unqualified
  risky or untrusted route defers. The simple vetted rule/skill path supports the live pilot.
notes: Start with failing tests for preconditions, mismatched or expired plan versions, out-of-scope
  writes, interruption after effect, stale quota and conflicting edits during rollback. Implement
  the smallest local fixed diff/recipe path for a vetted global rule or skill, using the target owner's
  canonical sources and sync. Capture before-state and pre-authorized restore, claim one effect and
  reconcile ambiguous receipts before any retry. Route eligible exceptional owner-agent work only
  through explicit agy/Claude tuples and QuotaPulse. Leave the optional read-only planner unlaunched.
  Verify expected scope and startup behavior. Require strict isolation for untrusted or risky work.
  Use canaries to verify any existing approved isolation route before using it. Defer when no qualified
  route exists. Restore on approved failure
  conditions and surface a conflict instead of overwriting intervening edits.
verifications:
- id: ITV-6-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_workflow_change.py
    tests/test_quota.py
```

### ITV-IMPL-7 — Observe trials and ask Keep or Revert

```yaml
id: ITV-IMPL-7
title: Observe trials and ask Keep or Revert
mode: autonomous
hold: true
deps:
- ITV-IMPL-6
scope:
- itv/passive_trial.py
- tests/test_passive_trial.py
task_class: feature
risk: low
est_time: 110 min
short_desc: Measure a reversible workflow change during normal use. Send one Telegram check-in with
  the evidence and record the Keep or Revert decision.
contribution: direct
serves:
- G2
- G4
- G6
criteria:
- AC-4
- AC-7
- AC-12
- AC-17
evidence: Fake clock, telemetry and Telegram demonstrate the full passive trial and stop/restore
  branches. Report sparse samples as inconclusive and show zero duplicate check-ins.
notes: >-
  Add failing clock, sample, replay and lifecycle cases for a 14-day window, an explicit N-session
  window, stop threshold, missing baseline, confounders, ignored/duplicate callbacks, Keep and
  verified Revert. Record predeclared comparator, metrics, coverage and stop conditions. Read
  QuotaPulse/session metadata on the bounded local path. Keep raw content local and record unknown
  when data is unavailable. Use existing bot intents and guarded restore functions. Export the
  authenticated trial callback handler through lane 5's registration interface for lane 8. Send one
  check-in at the endpoint. Bind Keep/Revert to the current trial and authenticated response,
  recording Tried with actual observations and Adopted or Rejected only on supported decisions and
  verified outcomes.
verifications:
- id: ITV-7-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_passive_trial.py
```

### ITV-IMPL-8 — Verify account handoff and first value

```yaml
id: ITV-IMPL-8
title: Verify account handoff and first value
mode: autonomous
hold: true
deps:
- ITV-IMPL-7
scope:
- scripts/itv_pilot.py
- docs/itv-pilot.md
- tests/test_itv_pilot.py
task_class: feature
risk: high
est_time: 120 min
short_desc: Run the audit posts through the complete workflow and verify the real account handoff.
  Then trace one approved change and its trial to a measured or observable result.
contribution: direct
serves:
- G2
- G3
- G4
- G6
criteria:
- AC-12
- AC-19
- AC-20
- OP-2
- OP-3
- OP-4
evidence: Offline e2e and the signed operator record. The 120-minute cap covers integration and evidence
  preparation. Scheduled observations, approval and trial calendar time are separate from active
  implementation.
notes: >-
  Add a failing offline end-to-end trace test with the frozen real-post fixture, search and text
  doubles, one selected proposal, recovery replay and a missing/rejected live gate. Wire bounded
  Saved polling through the registry, profile-backed research and durable delivery. Connect approved
  apply and the trial callback and check-in through one dedicated Telegram consumer. Document the
  operator-run command and how to schedule repeat Saved polls and due trial checks. Verify 15/15
  outcomes and provide evidence for account-scoped read-only Saved output, a gap, overlap, separate
  creator output, zero-spend routing and one dedicated Telegram consumer. Smoke a controlled Meta
  watch roster against the shared read-only parser without a routine watch worker. Avoid live
  provider or service actions outside existing authority. Supply an operator evidence form for the
  real selection, source, exact Telegram approval, applied scope, comparable baseline or observable
  benefit, passive-trial endpoint, Keep response and verified state. Merge the reviewed offline
  implementation so the authorized live pilot can use a pinned main revision. Record operator
  acceptance separately. Hold lane 9 until OP-2/3/4 evidence and Dan's sign-off exist.
verifications:
- id: ITV-8-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_itv_pilot.py
- id: ITV-first-value
  kind: dan
  check: Dan signs off on the real Meta/Drive handoff, grounded sample and one approved verified
    improvement after passive trial (OP-2, OP-3, OP-4).
```

### ITV-IMPL-9 — Enable bounded creator watch and digests

```yaml
id: ITV-IMPL-9
title: Enable bounded creator watch and digests
mode: autonomous
hold: true
deps:
- ITV-IMPL-8
scope:
- itv/watch.py
- docs/itv-watch.md
- tests/test_itv_watch.py
task_class: feature
risk: low
est_time: 115 min
short_desc: After a first verified improvement, process watched creators and outstanding backfill.
  Reuse the same registry and send a concise digest.
contribution: direct
serves:
- G5
- G6
criteria:
- AC-8
- AC-9
- AC-10
- AC-11
- AC-16
- AC-17
evidence: Overlap, capacity, quota, retention and publication checks pass, with no duplicate research/digests.
  Report the first real watch cycle and its deferrals when routine operation is enabled.
notes: >-
  Add failing fixtures for overlapping watch/backfill reports, unapproved or probationary creators,
  failure visibility, capacity-triggered eviction, priority deferral and digest replay. Reuse the
  read-only parser, shared registry and approved Meta roster. Process stable creator/request keys and
  show gaps/deferrals. Enforce 20 resolved items before score-based eviction, count realized value
  and stop at configured resource limits. Report roster changes for the roster owner's approval and
  update. Use outcome-tier local retention for raw exports while preserving registry provenance and
  approvals. Render a deterministic digest with independent plan links/approval scopes and stable
  dedupe keys. Provide a bounded python -m itv.watch command reusing the pilot's runtime entry
  points, with an opt-in scheduling procedure in the operator docs. Activate routine watch/backfill
  only after first value and the account's controlled roster smoke.
verifications:
- id: ITV-9-focused
  kind: auto
  cmd: /home/dan/projects/instagram-to-value/.venv/bin/python -m pytest -q tests/test_itv_watch.py
```
