# 2026-09-08 — Phase 4b item #1: `skill_install` (worker c-itv-1, overnight)

Branch `overnight/c-itv-1`, commit `bfd579e`. Not pushed.

## What I found first
The assigned work (§9 open items #7/#8/#9, "Fix in Phase 5") was **already done** —
`safe_notify()` and `requeue_orphans()` landed in `a730ec6` and are tested at
`scripts/test_ingest.py:96-128`. PLAN.md §9's table had been stale for 9 days.
Corrected, along with the section header's "this directory is not a git repo".

The backfill queue is fully drained: **0 queued, 0 running, 39 done, 14 failed.**

## What I built
`scripts/actions/skill_install.py` — the pilot's largest registry gap (~12 actions
across 9 posts), the only one found logged, force-fitted *and* silently mis-installing
at the same time.

Two decisions worth reviewing:
- **`source` is schema-pinned to a bare `owner/repo`** (regex, rejects URLs and bare
  names). That's the form `npx skills add` resolves without a URL — exactly what the
  four `unsupported: skill_install` rationales said was missing — and it gives dedup one
  canonical key. The force-fit stored the CLI name (`"skills"`) in one post and the skill
  name (`"pbakaus/impeccable"`) in another.
- **`install()` pins `cwd=INSTALL_ROOT` (`~`).** `package_install.install()` runs
  `shell=True` with no `cwd=`, so the force-fit installed relative to wherever the worker
  was started and still returned `ok: true` — that is how `scripts/.claude/skills/` got
  created inside this repo. A test asserts the `cwd=` passed to `subprocess.run`.
- RISK is `exec`, not `config`: it downloads and runs a third-party CLI.

## Evidence
- `python3 -m pytest scripts/ -q` → **214 passed** (baseline before my change: 205).
  9 new tests, written before the handler existed and confirmed failing first.
- `registry.generate_prompt_catalogue()` on the real registry now emits
  ``- `skill_install` (risk: exec, payload: {name, source}) — …`` so the classifier learns
  the type with no hand-edited prompt.
- Live pipeline verified back up after a restart: worker PID 1899708, `itv-worker` session
  present, bot PID 1559083 never interrupted, job counts unchanged.

## Next session should pick up
1. **Backlog #4 `update_existing`** — the one with a real design question (how a new post
   updates an artifact an earlier post already created). Do this before #2/#3.
2. **Backlog #2 `binary_release`** (4 actions) and **#3 `claude_plugin_install`** (1 action,
   but building it removes a wrong `git_repo` action rather than only adding a missing one).
3. **The 14 failed jobs** — all transient IG rate-limit/login-wall. Re-export cookies, then
   `mv jobs/failed/*.json jobs/queued/`. I deliberately did not retry unattended; see the inbox.
4. **`skill_install` has never been run against the real `npx skills` CLI** — every test
   fakes `subprocess.run`. Do one real install behind the approval gate before trusting it.
5. Blocked on Dan: anything needing his Telegram button responses (Session 3 approvals).

## Follow-up, same day — name-only installs (Dan: "some unsupported bullets say
## the system can't install skills just by name, add that capability")

`source` is now **optional**. A bare `name` resolves against the skills.sh
directory (`https://skills.sh/api/search`) via `scripts/actions/_skill_directory.py`.

The non-obvious part is that uniqueness is worthless as a signal — the directory
is thick with forks. An exact-name search for `impeccable` matches **73 distinct
owners**, `last30days` matches 74. What separates the original from the copies is
install count, by three orders of magnitude. So a name resolves only when one
`owner/repo` clears **1,000 installs** *and* beats the runner-up **10×**:

| name (from a real post) | top match | installs | ratio | verdict |
|---|---|---|---|---|
| Impeccable | pbakaus/impeccable | 266,695 | 263× | resolved |
| Taste skill 2.0 | leonxlnx/taste-skill | 455,836 | 151× | resolved |
| last30days-skill | mvanhorn/last30days-skill | 38,758 | 1,337× | resolved |
| CLI-Anything | hkuds/cli-anything | 3,853 | 36× | resolved |
| Claude Video | agricidaniel/claude-video | 13 | 2.2× | refused |
| Crucible | geekkingcloud/skills | 9 | 1.0× | refused |

Both refusals are correct: those two posts withheld their source, and neither
skill is in the directory at all. The thresholds are not finely tuned — there is
a 3-order-of-magnitude gap between the cheapest accept (3,853) and the dearest
refuse (13).

Also: the query is normalised before searching. Searching the raw caption name
"Taste skill 2.0" makes skills.sh fall back to `searchType: semantic` and return
unrelated hits; "taste" fuzzy-matches the real skill. Trailing version and
"skill" tokens are dropped.

Two smaller changes ride along:
- `registry.generate_prompt_catalogue()` now lists optional fields with a `?`
  (`payload: {name, source?}`), so the classifier still learns it may pass an
  explicit `source` when the post links one. skill_install is the only handler
  with an optional field today.
- `telegram_bot._report_install_results` appends a handler's `note`, so an
  exec-risk install reports *which* repo ran: `✅ installed — Impeccable →
  pbakaus/impeccable@impeccable (266695 installs, skills.sh)`.

### Evidence
- `python3 -m pytest scripts/ -q` → **235 passed** (was 214). 14 new tests, red
  first; fixtures are trimmed real API responses.
- Live resolution run against skills.sh reproduces the table above.
- Partly discharges "next session" item #4: `npx skills add pbakaus/impeccable -l`
  was run for real — it cloned the repo and found the skill, so a resolved
  identifier is genuinely installable. A full install still waits behind Dan's
  approval tap.

### Backfill of already-staged proposals
Dan chose to re-interpret **DbJvV3BpnO6 only**. One agent call, and the
classifier picked the capability up with no hand-edited prompt:

| before | after |
|---|---|
| `unsupported` (proposed skill_install "Impeccable") | `skill_install {name: "impeccable"}` → pbakaus/impeccable, 266,695 installs |
| `unsupported` (proposed skill_install "Taste skill 2.0") | `skill_install {name: "taste"}` → leonxlnx/taste-skill, 455,836 installs |
| `package_install` force-fit running `npx skills add taylorbanks/page-foundry` | `skill_install {name: "page-foundry", source: "taylorbanks/page-foundry"}` |

The force-fit corrected itself as a side effect — it is the same
`package_install`-shaped bug the handler was built to remove. Backup of the old
proposal: scratchpad `DbJvV3BpnO6-proposal.backup.json` (staging/ is untracked).

**Db_vaVNJSAI deliberately left alone**: its two skill bullets are "Claude
Video" and "Crucible", neither of which is in the directory at all, so
re-interpreting would only reproduce the same refusal at the cost of an agent
call.

### Still open
- Db_vaVNJSAI's two skill bullets stay unactionable — correctly. Both posts
  withheld their source (one behind a comment-to-receive CTA).
- Backlog #3 `claude_plugin_install` (DchXj5DnNQd) is a *different* capability —
  `/plugin marketplace add` + `/plugin install`, not `npx skills add`.
- No name-resolved install has been run to completion yet; a1/a2 on DbJvV3BpnO6
  are the first real test, waiting on Dan's approval tap.
