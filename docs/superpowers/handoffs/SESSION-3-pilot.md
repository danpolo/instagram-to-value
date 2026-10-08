# SESSION 3 — Pilot: run real posts, produce the ranked backlog

**Prerequisite:** `SESSION-2-phase4a-interpret-stage.md` complete, the 49-job
drain finished, and Dan has sent the pilot posts Session 2 asked for.
**Next:** `SESSION-4-phase4b-handlers.md`
**Written:** 2026-08-30. **Session 2 must update this file** with the real state
of what it built before this session runs.

## Your mandate

This session **runs and measures**; it does not build. Resist the urge to fix
handlers as you find gaps — record them. Fixing is Session 4's job, and the
value of a pilot is a complete, honest picture of where the registry falls
short, not a partially-patched one.

The one exception: a crash that stops the pilot from proceeding. Fix that
minimally, note it, and carry on.

## Why this session exists

`PLAN.md` §5's original six-type taxonomy captured 1 of the 7 posts on disk.
The registry that replaced it was designed against those same 7 posts — a
sample far too small to be confident in. This session is where a real feed gets
to disagree with the design.

The mechanism is already built: the agent emits
`{"type": "unsupported", "proposed_type": ..., "rationale": ...}` whenever the
right action is not in the registry, and those land in
`logs/unsupported_actions.jsonl`. This session turns that log into a ranked
backlog.

## Read first

1. **This file's "State from Session 2"** section below — Session 2 fills it in.
2. `docs/superpowers/specs/2026-08-30-phase4-interpret-staging-design.md` —
   the registry, the risk tiers, and the pilot-loop section.
3. `PLAN.md` §8 risk #4 (classifier drift — the discard log is what makes
   quality decay visible).
4. The plan Session 2 wrote, for what actually got built versus deferred.

## In scope

1. **Sweep the drained corpus.** Run the backfill sweep over everything in
   `extracted/` without a `staging/` directory — the 49 drained posts plus the
   original 7. Backfill origin, so this stages silently and produces a digest
   rather than 56 messages.
2. **Run Dan's hand-fed pilot posts.** These arrive through the bot as normal
   telegram-origin jobs, so they produce immediate proposals with buttons. They
   are the variety the drained 49 lack — the 49 are all one creator.
3. **Exercise the approval loop for real.** Install at least one action of each
   risk tier (`inert`, `config`, `exec`), reject at least one with a reason, and
   trigger at least one collision. A staging gate nobody has tapped is not a
   verified staging gate.
4. **Measure and rank.** Produce the numbers in "Report back" below.
5. **Write the findings into `SESSION-4-phase4b-handlers.md`** — the ranked
   backlog, in priority order, with the count and an example rationale for each
   proposed type. That file is Session 4's scope definition.

## Out of scope

- Writing new handlers — Session 4.
- Changing the registry framework, resolver, or installer beyond a
  pilot-stopping crash fix.
- The systemd timer, watchlist walk, weekly digest — Session 5.

## What to watch for beyond the unsupported log

The `unsupported` log catches what the agent *knew* it could not express. These
failure modes are quieter and matter as much:

- **Force-fitting.** An action that classified as `reference` or `note` because
  nothing better existed. Read a sample of the notes — if several describe a
  tool, the registry is missing a type and the agent did not say so.
- **Duplicate artifacts.** The 49 are one creator on one topic. If they produced
  many near-identical skills instead of `update_existing` patches, that handler
  is not firing when it should.
- **Resolver honesty.** Sample the `uncertain` and `unresolved` results. §4's
  whole point is that a confidently-wrong tool link is worse than none — check
  that `resolved` verdicts are actually right, not just confident.
- **Auto-discard correctness.** Read the discarded log. Anything valuable in
  there is a worse bug than a missing handler, because it is silent.
- **Exec-tier previews.** Confirm every exec action's preview showed the literal
  command. This is the guard Dan's approval flow rests on.

## State from Session 2

**Built, all committed, 200 unit tests passing (75 → 200, zero regressions):**
`agents_lib.py` (pluggable claude/codex backend), the action registry
framework (`scripts/actions/registry.py`), all 10 corpus handlers
(`package_install`, `shell_snippet`, `git_repo`, `calendar_event`, `rule`,
`skill`, `reference`, `note`, `discard`, `unsupported`), `resolve_tools.py`
(resolver tiers 1-4), `staging_lib.py`, `install_artifact.py` (path allowlist
+ collision handling), `interpret.py` (orchestrator + `--backfill-sweep`),
the `~/.claude/skills/captured-knowledge/` skill, and the `worker.py`/
`telegram_bot.py` wiring (4th stage, inline-button approval flow, `/agent`,
`/pending`, reject-reason capture).

**Live verification, all 7 corpus posts pass the design spec's bar** — but
getting there required finding and fixing three real bugs, none of them
hypothetical:
1. The triage prompt's "prefer the weakest artifact" instruction was being
   over-applied — the agent defaulted to `reference` even for posts clearly
   demoing an installable tool (zoxide, termshark, Mem Palace all initially
   came back as bare references). Fixed by narrowing that instruction to
   apply only among the knowledge/agent-config types, with an explicit
   "you MUST propose the concrete install action" rule.
2. A schema-invalid action list (e.g. `package_install` with
   `manager: "brew"`, which isn't installed on this machine) failed the whole
   post with no retry — only unparseable JSON got the design spec's
   "one retry, then fail" treatment. Added `call_agent_for_actions()`, which
   retries on either failure with a targeted nudge.
3. **Backend parity initially failed**: codex's `--output-schema` enforces
   OpenAI's strict-schema rule (every object needs
   `"additionalProperties": false`), which the action list's per-type
   `payload` field can't satisfy (it's a genuinely different shape per
   action type). Dropped the forced schema for that call on both backends —
   `registry.validate_actions()` was always the real gate; codex just
   doesn't get the extra belt on this one call.

**Real backfill sweep run against all 42 posts** (the 7 original + everything
the drain produced by session end — not just 49, see below): every post now
has a real `staging/<shortcode>/proposal.json`. This surfaced two more real
bugs, both fixed and tested:
4. `staging_lib.has_staging()` checked directory existence, not
   `proposal.json` — a dir holding only a failed `agent-error.txt` (e.g. from
   hitting Claude's own monthly spend limit mid-sweep, which happened live —
   see below) was wrongly treated as "already done," permanently blocking a
   retry. Now checks for `proposal.json` specifically.
5. `git_repo` actions sometimes carried a garbage `url` (empty string, a
   GitHub *search*-query link, or literal text like "UNVERIFIED — no repo
   link found") when the tool was named directly but no linked evidence
   existed — a resolver-escalation gap: tier 4 (web search) only fires when
   `unnamed_tool.present` is true, which covers "creator hides the name," not
   "name given, no URL anywhere." Added a `patterns`-based schema check
   (reusing the same retry loop from fix #2) that rejects the clearest
   breakage; verified live by deleting and re-running one previously-broken
   real post (`Db9fLwkpvFC`, which had `git_repo` with `url: ""` before the
   fix) — the retry correctly returned a clean `package_install` instead.
   Three other posts in the current `staging/` still carry the pre-fix
   garbage URLs (`Da3XotHJHnw`, `DbJvSDzpf47` ×2) since they were staged
   before this fix landed and `has_staging()` now correctly leaves a
   *successful* proposal alone — re-running those specific shortcodes would
   pick up the fix.
   **Not fully closed** — a URL that merely *looks* real but is wrong (a
   plausible-but-unverified guess) still passes. The deeper fix — escalate to
   tier 4 whenever a `git_repo`/`package_install` action has no resolver
   evidence, not only when `unnamed_tool.present` — is a real gap for Session
   4/5 to consider.

**Real, unplanned incident mid-session: Dan's Claude account hit its monthly
spend limit** partway through the 38-post sweep (visible in the raw agent
response: `"api_error_status":429, "result":"You've hit your monthly spend
limit..."`). 29 of 38 posts failed as a direct result — not a code defect.
Re-ran the remainder under `--backend codex` (separate billing, unaffected)
and it worked cleanly. **This is exactly what multi-backend switching was
built for**, and it earned its place in the design on the first real sweep.

**Real measurements (interpret.py, single post, no escalation):**
wall-clock 6–35s (median ~14s), always exactly 1 agent call. **Tier-4
escalation cost, measured against a synthetic post with a genuinely
fictional/unrecognizable tool** (redacting real posts didn't work — see
below): 2 agent calls, ~76s wall-clock. One real corpus post
(`DbsDXkgJ_FB`) also escalated once (a comment named an unlinked "RTK" repo)
at 64–102s across different runs — LLM escalation decisions are not
perfectly deterministic run-to-run on borderline content, which is worth
knowing going in. **A synthetic-redaction attempt to force tier-4 on a
*real*, well-known post failed**: scrubbing "Mem Palace"/"Milla Jovovich"
from the transcript and caption didn't stop the model from naming both
anyway — it already knows this content from training data, and the comments
(which I forgot to scrub too) still named it. A forced-escalation test needs
either a wholly fictional post (what actually worked) or a much older/more
obscure real one.

**Final backfill sweep numbers, 42 posts, 43 total agent calls:**
`26 tools` (`package_install` ×8, `git_repo` ×17, `shell_snippet` ×1),
`16 rules` (`rule` ×5, `skill` ×11), `15 references`, `1 time_people`
(`calendar_event`), `4 auto-discarded`, `8 unsupported` across 6 posts.
Resolver: 41/42 `not_found` (tiers 1-2 essentially never fire for this
corpus — confirmed both in the original 7-post design sample and now at
42-post scale: none of this creator's posts put a tool URL in the caption or
comments), 1 `resolved`. **The ranked `unsupported` backlog Session 4 needs**:
`skill_install` ×4 ("install a named Claude Code skill with no package
manager and no repo link — search github, or npx-style `skills add`"),
`binary_release` ×3 (GUI app downloads, e.g. the ChatGPT desktop app),
`claude_plugin_install` ×1. Note `skill_install` is arguably the single
highest-value gap: 4 of the corpus's posts are literally about Claude Code
skills a developer would want installed, and the registry currently has no
handler for "install a skill via its own ecosystem's convention" distinct
from `git_repo`/`package_install`.

**One quiet, non-crashing failure found by manual review, not by any log**:
`DbJvV3BpnO6` (a post clearly naming two Claude Code UI skills, nearly
identical in content to sibling post `DbJvSDzpf47` which correctly captured
both) came back from `claude` with a schema-*valid* but completely empty
`{"summary": "", "actions": []}` — almost certainly a spend-limit-adjacent
degraded response that still technically validated. Found only by noticing
the empty result was implausible given the transcript and diffing it against
its near-duplicate sibling. Re-ran under `codex` and got the correct result
(2 `unsupported: skill_install` + 1 real `package_install`). **This is
exactly the "quiet failure" class SESSION-3's own "what to watch for" section
warns about — a schema-valid empty response can hide a real miss, and
`validate_actions()` has no way to catch "technically valid but obviously
wrong."** Not fixed (no code change would generically catch this); flagged
for Session 4/5 to consider — a heuristic like "empty actions list + non-trivial
transcript length → treat as suspect, log a warning" might be worth adding.

**Duplicate-artifact risk, not yet realized**: `DbJvSDzpf47` and (after retry)
`DbJvV3BpnO6` both propose capturing the same two skills ("Impeccable"/
"Imperfectible" — ASR disagrees on the name — and "Taste"). Neither has been
approved/installed yet (both `status: pending`), so no actual duplicate
exists on disk, but if Dan approved both as-is he would get two separate
`skill`/`reference`/`git_repo` entries for the same tools. `update_existing`
(the handler meant to prevent exactly this, per the design spec's "Meta"
section) is not built — Phase 4b.

**Drain status at session end**: 39 done, 14 failed, 0 queued/running (the
worker process has exited). **Not a Phase 4a concern, but needs your action**:
12 of the 14 failures are `"redirect to login page"` — the Instagram cookie
session went dead/rate-limited again mid-session (PLAN.md §8 risk #2,
recurring). You'll need to re-export cookies to
`~/.config/instagram/cookies.txt` before any further fetches will succeed.
The other 2 failures are a yt-dlp JSON-parse error (looks like one dead/
private post, `Dblx-7rJUPG`) and one unclassified.

**How many posts to send for the pilot, and what mix**: the corpus this
session actually worked with is bigger than expected (42, not 7) but is
still **entirely one creator (`@chase.h.ai`) on one topic (Claude Code /
AI-coding-tool content)**, plus the original 7-post design sample
(`@networkchuck` ×3, `@pnaiplus`, `@ynetgram`, one Apple-official image post,
`@chase.h.ai` ×1). Zero posts in the full 42-post corpus have: a creator-
authored comment link (tiers 1-2 never fired), a carousel from a non-Hebrew
creator, or a post that genuinely hides its tool name behind "comment X and
I'll DM you" (every post that names a tool names it directly in the
transcript/caption — the "comment X" pattern only ever showed up as a
non-tool CTA, e.g. "comment 'sync'" for MemPalace-alikes). **Recommend Dan
send, deliberately**: 1-2 posts with a real link in the caption or a
creator-authored comment reply (to exercise tiers 1-2 for the first time
ever), 1 post that truly hides a tool's name (to exercise tier 4 on real
content, not a synthetic redaction), 1 non-Hebrew carousel (all carousel
testing so far is the single Hebrew example from Phase 2), and 2-3 posts
from creators outside Claude Code / AI content entirely (fitness, cooking,
whatever Dan actually follows) to see whether the registry's assumptions hold
outside its own echo chamber.

**How long the pilot will take**: at ~14s median per single-call post and
~76s for an escalating one, even 10 hand-fed posts is under 15 minutes of
interpret time — the bottleneck is Dan tapping through the approval buttons
for real, not compute.

**Not yet exercised, genuinely open for this session**: the live Telegram
approval loop (buttons, `/pending`, `/agent`, reject-reason capture) has unit
tests and was read-through, but no real message has been sent/tapped through
a running `telegram_bot.py` process this session — no real install of any
risk tier, no real collision, no real rejection. This is squarely Session
3's own "In scope" item #3 and should be the first thing it does.

## Report back to Dan

- Posts processed: swept from the drain, and hand-fed
- Proposals produced, and the distribution across action types
- **The ranked `unsupported` backlog** — proposed type, count, example rationale
- Auto-discard rate, plus your read on whether anything valuable was discarded
- Resolver breakdown: resolved / uncertain / unresolved / not_applicable, and
  whether the `resolved` ones were actually correct
- Approval loop: what you installed per risk tier, the rejection, the collision
- Force-fitting and duplicate-artifact findings
- Median wall-clock and agent calls per post, and the total cost of the sweep
- One sentence on whether the registry design held up or needs rethinking before
  Session 4 builds on it

---

## Results from Session 3 (run 2026-09-02)

**Corpus swept:** 42/42 posts have a real `staging/<shortcode>/proposal.json`.
No new posts were fetched — see "Still open" below.

**Two pre-fix posts re-run** to verify Session 2's fix #5 on real content
(`Da3XotHJHnw`, `DbJvSDzpf47`). Both now clean: the
`UNVERIFIED — no repo link…` and two `github.com/search?q=…` URLs are gone.
`Da3XotHJHnw` correctly downgraded to `unsupported: binary_release`;
`DbJvSDzpf47` produced two concrete repo URLs. **Fix #5 confirmed working.**
Wall-clock 57s and 32s, 1 agent call each. Corpus total: 45 agent calls
for 42 posts (1.07 calls/post); 41 posts single-call, 1 escalated.

**Final distribution, 69 actions:** `git_repo` 15 · `reference` 14 ·
`skill` 11 · `package_install` 9 · `unsupported` 9 · `rule` 5 · `discard` 4 ·
`shell_snippet` 1 · `calendar_event` 1 · `note` **0**.
Risk tiers: `config` 32, `inert` 28, `exec` 9. Backends: codex 37, claude 5.

**Every proposed URL was checked for existence — 11/11 unique repo URLs return
HTTP 200**, including uncorroborated model guesses. Two spot-checked for
*semantic* correctness (`Leonxlnx/taste-skill`, 83.6k stars, and
`firecrawl/anydoc`) — both exactly the tool the post described. Session 2's
"plausible-but-unverified guess" gap is structurally real but produced **zero**
bad URLs in this corpus.

**Approval loop exercised for real** (library level — `install_artifact.py` /
`staging_lib.py` driven directly, not through Telegram buttons):

| Tier | Action | Result |
|---|---|---|
| `inert` | `reference` (`DbsDgQjJ2IA`) | fact file + index line written, status persisted |
| `config` | `skill` (`DbZOkjRptrR`) | installed — **appeared in the live skill list mid-session**, proving the tier is correctly not `inert` |
| `config` | `git_repo` impeccable (`DbZMxr4ptIt`) | cloned to `~/tools/impeccable` |
| `exec` | `package_install` (`DboafZtRTgd`) | exit 0 in 13.5s — **but installed to the wrong place, see backlog** |

**Collision: all three resolutions verified** on a genuine corpus duplicate
(`impeccable`, proposed by 3 separate posts). `install` detected and refused to
overwrite, leaving the action `pending` (correct — not a final decision);
`keep_both` → `~/tools/impeccable-2`; `replace` backed up to
`staging/DbJvSDzpf47/replaced-impeccable/` first. The two clones are
byte-identical — duplicate-artifact risk is now realized, not hypothetical.

**Rejection with reason verified** (`DbtvMqgJDPI`): both pending actions →
`skipped` with timestamps, proposal → `decided`, reason logged.

**Exec-tier previews: 9/9 carry the literal command**, verbatim. The guard
holds. Note it is load-bearing: `install()` runs the model's string through
`shell=True`, and one real proposal is `sudo apt install zoxide`.

**Auto-discard: 4/42 = 9.5%.** Three correct (a Grokbot opinion piece arguing
*against* adoption; a Hebrew personal essay; a "148 skills" post whose list is
genuinely gated behind "comment 'toolbox'" so nothing is in the post to
capture). **One questionable:** `DbL4CqApA45` (Opus 5 benchmarks/pricing) was
discarded at 0.97 confidence for being "unsupported and potentially distorted
by ASR" — yet three near-identical model-news posts (`Da3tYG3JDdJ` Kimi K3,
`Da588rhJHnI` cost comparison, `DchXjiTJBHX` GLM 5.3) were **kept as
`reference`**. Same shape, opposite outcome. Nothing valuable was lost
silently, but the classifier is inconsistent at the reference/discard boundary.

### Image/carousel posts: cause found, corrected once (see the correction)

Session 2 reported the 12 `redirect to login page` failures as "the Instagram
cookie session went dead again (PLAN.md §8 risk #2, recurring)". Measured:

- All 12 are **image/carousel posts on the gallery-dl track**. Zero video posts
  failed this way — the video track authenticated fine throughout.
- The jar in place at the time held `ps_l, ps_n, ig_did, mid, datr, csrftoken,
  ds_user_id, rur` and **no `sessionid`** — the actual Instagram auth cookie.
  gallery-dl requires it; yt-dlp does not for public posts. That asymmetry is
  the whole reason the failure looked track-specific.

**A wrong intermediate conclusion, corrected — do not carry it forward.**
Mid-session this was diagnosed as "yt-dlp's `--cookies` rewrites the jar and
strips `sessionid`", and `fetch.py` was patched to hand yt-dlp a disposable
copy. The circumstantial evidence was real (the jar's header reads
`# This file is generated by yt-dlp.`, and its mtime moved on every fetch) but
the conclusion was wrong. Once Dan supplied a jar that actually contained
`sessionid` (2026-09-04), the decisive test became possible: running yt-dlp
against a copy left **all 10 cookies including `sessionid` intact**. The
`fetch.py` patch was therefore **reverted** — it defended against a mechanism
that does not exist.

The real cause was simply an **incomplete cookie export**. Nothing was
clobbering anything.

Also measured, and worth knowing: **gallery-dl does rewrite the jar** (it
dropped the harmless `wd` entry), but it *preserves* `sessionid` and refreshes
the session as Instagram rotates it. That write-back is desirable — leave it
alone.

**Current state: fixed and verified.** Dan re-exported a complete jar
(installed 2026-09-04, `sessionid` valid to 2027-09-04, mode 0600, the source
file shredded from the repo — it is gitignored, so nothing leaked). gallery-dl
now authenticates, and a previously-blocked carousel (`Da3bnlEnI_h`) fetched
cleanly: **9 slides, 20 files**. The 12 blocked posts are unblocked and can be
requeued.

### Telegram approval loop: the real blocker, fixed

The pilot could not tap buttons because **there were none to tap**, and this
was a genuine defect rather than a missing process:

- Backfill-origin proposals are never pushed with buttons by design — a sweep
  emits only a digest (`33 proposals: 20 tools, 15 rules, …`), which is what
  Dan was seeing.
- That makes `/pending` the only route to a swept proposal, and `/pending`
  rendered a **plain text list with no `reply_markup`**.
- `telegram_bot._proposal_buttons()` existed but was **never called** — dead
  code. The entire callback machinery behind it (`approve_all`, `pick`,
  `toggle`, `confirm_pick`, `show`, `discard`, and the collision
  Replace/Keep both/Cancel row) was complete and reachable only from a
  telegram-origin post.

So all 36 pending backfill proposals were unreachable through the UI. Fixed:
`/pending` now sends one message per proposal carrying the same button row a
telegram-origin proposal gets, batched (`DEFAULT_PENDING_BATCH = 5`, override
with `/pending N`) so a 40-proposal corpus does not flood the chat or trip
Telegram's rate limit, and it records each `message_id` so later callbacks can
edit the right message. Four tests added (204 total, was 200).


### Still open — needs Dan

1. **Tap through the loop for real.** `telegram_bot.py` was **not running** at
   any point this session, so every install above was driven directly through
   `install_artifact.py` / `staging_lib.py`. The button path is now
   reachable and unit-tested, but no real callback has round-tripped through a
   live bot. Start the bot and worker, send `/pending`, and tap.
2. **Requeue the 12 unblocked image posts** — they failed only for the missing
   `sessionid` and should now succeed.
3. **Hand-fed pilot posts were never sent.** The corpus is still 100% backfill,
   still one creator (`@chase.h.ai`) plus the 7-post design sample. The variety
   asked for above — a creator-authored comment link (to exercise tiers 1-2 for
   the first time), a genuinely name-hiding post (tier 4 on real content), a
   non-Hebrew carousel, and 2-3 posts from outside AI/dev content — remains
   untested. **Tiers 1-2 have still never fired correctly on any post**: the
   corpus's single tier-2 hit is the false positive documented in the backlog.
