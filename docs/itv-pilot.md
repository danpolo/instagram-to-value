# The Saved pilot: operator steps

One command takes new Saved reports through research, approval, apply and trial. It runs as two
processes that share one data directory, `~/.local/share/instagram-to-value/`:

| Process | Command | Runs |
|---|---|---|
| Pass | `python scripts/itv_pilot.py run` | from cron, one bounded pass |
| Bot | `python scripts/itv_pilot.py bot` | all the time, sends messages and takes button taps |

Start the bot with `itv_pilot.py bot`, not `itv_bot.py`: the latter has no Approve, Keep or Revert
buttons. Keep the legacy `scripts/telegram_bot.py` stopped, because one bot token can have only one
consumer.

Other commands: `check` (what is still missing before the first pass, read-only; see Setup),
`status` (every selected post with its disposition or why it waits, and what failed),
`retry` (try again what was given up after repeated failures),
`observe FILE...` (session records by hand, for open trials), `canary claude|agy` (planner read-only
check).

## What a pass does

1. Reads new and changed Drive reports (read-only) and stores them.
2. Refreshes `WORKFLOW-PROFILE.md`.
3. Applies approved changes. Quota never holds these, or step 5, back.
4. Records the finished sessions of each trial still counting (see Session records).
5. Carries out Keep, Revert and stops.
6. Answers each "change the plan" note with a revised card, or says why it cannot (see below).
7. Reports requests that expired, and answers each **Ask again** tap (see below).
8. Researches selected posts as QuotaPulse allows, 20 at most (`--max-posts`).
9. Looks up at most 3 shortlisted repositories and asks about at most one new change at a time.

Posts never tried go first. A post that failed, or waited for a route or for capacity, is tried again
after them, longest untried first. A link you submitted yourself is the exception: once it has
failed, it is tried again ahead of the never-tried backlog. Your failing links never take the last
place in a pass from a post that has not been tried. If the retry of a link also ends the model reads,
later passes still include it, but read it after the backlog posts.

When no model route works (provider down, quota or cap spent, missing key), the pass stops reading
posts and tells you. When the post itself is the trouble (`prompt_too_large`, or a reply in the wrong
shape, `schema_mismatch`), only that post waits, the next ones are still read, and you are told at
most once a day.

When posts or picks you are waiting for are held because QuotaPulse gives no usage data or shows no
usable quota, the pass tells you, at most once a day, and exits 1. Backlog posts wait in silence.

A pass is safe to repeat. A second pass started while one runs does nothing. A failed step is sent
to you once in Telegram, and again only if it fails after it has worked in between; the pass exits 1. Watchlist posts are stored but not processed.

## When something goes wrong

One post, tool, pick or proposal that raises an unexpected error costs only itself: the pass goes on
with the next. The log shows `FAILED <item>:` with the error's type and place, never its message, and
`status` lists it. After 3 failed tries it is left alone and you are told once. `itv_pilot.py retry`
clears the counts, so the next pass tries everything again; it does nothing while a pass runs. A post
that changes in a report, or a new audit of an entry, also starts its own count again.

A pass ends itself after 45 minutes (`run --time-limit MINUTES`), which frees the lock. The log then
shows `Timeout` and where the pass was. The next pass says in the log, in Telegram and in `status`
that the last one did not finish, and counts a failed try for what it was working on. `status` also
says so while a pass is running. The cron line adds an outer limit for a process that cannot end
itself.

A repository found by searching for a tool's name, which no saved post links, can still be
shortlisted. Its card says so in the first risk line: check that it is the one you meant.

## Notes on a card

Tap **Approve with notes**, reply with the note, then pick **Revise the plan**. That closes the old
card for good. The next pass reads the note with fixed forms, not a model:

| The note can | For example |
|---|---|
| keep only some harnesses (skills only) | `only Claude Code`, `claude and codex only` |
| leave a harness out (skills only) | `not for agy`, `skip Codex` |
| set the trial length, 1 to 50 sessions | `trial 8 sessions` |
| ask for the same plan again | `send it again` |

You get a new version with its own Approve button. A note never adds anything the noted version did
not have. The shared `~/.agents` root is kept only while both Codex and agy are kept.

If any part of the note is something else, none of it is applied. One message says why, and a reply
to that message is a new note. A plugin reaches only Claude Code already.

A trial of a skill limited to some harnesses counts sessions from those only, whether a pass
collects them or you give them to `observe`. A stop signal from an excluded harness is ignored.

## Expired requests

A request not answered within 7 days grants nothing. The pass tells you, with an **Ask again**
button. A tap grants nothing either: it asks the next pass for a new version with its own card. That
pass calls no model and fetches nothing. It takes the stored plan, narrowed as you left it, against
today's files. It says why instead when the entry is no longer shortlisted or was decided since, the
latest audit names another repository or none, the skill or marketplace is already there, or a file
it would change no longer matches.

Only one card waits for you at a time, so a tap made while another is open is answered after it.
Without a tap nothing is asked again. A request with a declined scope has no button, and a second
tap or a tap under an older version changes nothing. One reported as expired by an earlier version
of the pilot is reported once more, with the button, on the first pass of this one.

## Session records

Each pass reads the harnesses' own logs for every trial still counting. It takes the session id (from
the file name), the start time, the number of typed prompts and the marks that say how the session
was started. It stores no prompt or reply text and sends nothing.

A session is read once its log has been still for an hour. It must have started after the apply and
have an answer in it. Subagents are not sessions of their own.

| Harness | Log, below the home directory | Can the log tell how it was started? |
|---|---|---|
| Claude Code | `.claude/projects/*/<id>.jsonl` | Terminal or headless (`claude -p`, SDK): yes. Person or program typing: no |
| Codex | `.codex/sessions/<year>/<month>/<day>/rollout-*.jsonl` | Terminal or `codex exec`: yes. Person or program typing: no |
| agy | `.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript.jsonl` | Partly: only an id in `history.jsonl` shows terminal typing. Person or program: no |

So a session is never recorded as `interactive`. A terminal session is `delegated`, which counts the
same. Any other session has no origin: the card reports it as "could not be classified" and it is
not counted. A session whose prompts cannot be recognised is reported the same way. On a busy host
many headless runs will appear there.

No metrics, notes or issues are collected, and breakage and scope violations are never inferred:
report those with `observe`. The logs are read from the pilot user's home only; `CODEX_HOME` and
`CLAUDE_CONFIG_DIR` are not followed. The Codex layout was taken from local tools that read it, not
from a log on this host, which has none.

## Setup, once

### 1. Pin the code

Run the pilot from the reviewed `main` revision, never from a development checkout.

```bash
git -C ~/projects/instagram-to-value worktree add --detach ~/.local/share/itv-release <revision>
```

Write `<revision>` into the evidence form below. The commands here use
`~/.local/share/itv-release` and `~/projects/instagram-to-value/.venv/bin/python`.

### 2. Drive: `drive.json` and the service account

```bash
mkdir -p ~/.local/share/instagram-to-value
cp ~/.local/share/itv-release/config/drive.example.json ~/.local/share/instagram-to-value/drive.json
```

Edit the copy:

- The three folder ids: the Muse shadow folders `inbox/saved`, `inbox/watchlist` and
  `inbox/backfill`, listed in `server-muse-bridge/docs/ITV-MUSE-CUTOVER.md` §1.
- `service_account_file`: `~/.config/instagram-to-value/REPLACE_WITH_KEY_FILE.json` (mode 600). Share the
  Muse shadow folder with that account as **Viewer**, and nothing more.
- Add `backlog_until`: the moment the pilot starts, with an offset, such as
  `"2026-12-27T09:00:00+02:00"`. Posts first selected by then are researched only with spare quota
  and send you no reply. A link you submit by hand is always answered.
- Keep `manual_link_gap_hours` at 36, because Muse runs once a day. It and `silence_hours` can be at
  most 8760 (a year).

With a bot token and chat id set and no `backlog_until`, the pass reads no reports and tells you.
The running bot reads `drive.json` again before each round of replies, so a change needs no restart.
If the file cannot be read, the bot keeps the last good settings and tells you once. It does not
start with a broken file.

### 3. Keys: `~/.config/instagram-to-value/secrets.env`

| Name | Needed for |
|---|---|
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_CHAT_ID` | the bot |
| `TELEGRAM_ALLOWED_USER_ID` | only if the chat is not your private chat |
| `GEMINI_API_KEY` | reading posts and research (free tier) |
| `OPENROUTER_API_KEY` | fallback model (free tier) |
| `TAVILY_API_KEY` | fallback search (free tier) |

QuotaPulse also needs `~/.quotapulse/.bridge_token`. Without quota data, research waits and you are
told.

### 4. Search: SearXNG

The pass searches at `http://127.0.0.1:8888/search` and needs the JSON format. Nothing in this repo
starts it. Without SearXNG or a Tavily key, research waits. These commands have not been run here:

```bash
mkdir -p ~/.config/itv-searxng
cat > ~/.config/itv-searxng/settings.yml <<EOF
use_default_settings: true
server:
  secret_key: "$(openssl rand -hex 32)"
  limiter: false
search:
  formats: [html, json]
EOF
podman run -d --name itv-searxng -p 127.0.0.1:8888:8080 \
  -v ~/.config/itv-searxng:/etc/searxng docker.io/searxng/searxng:latest
curl 'http://127.0.0.1:8888/search?q=test&format=json'
```

The last command must print JSON. After a reboot run `podman start itv-searxng`.

### 5. Planner canaries

The pass itself starts no planner. The release gate needs one live read-only check of each harness.
Write `~/.local/share/instagram-to-value/planner.json`, with your launch cap (1 to 10):

```json
{"tuples": {"claude": {"model": "claude-sonnet-5-6", "effort": "medium"},
            "agy": {"model": "gemini-4-hydrogen-medium", "effort": "medium"}},
 "launch_cap": 2}
```

Each canary starts one model session:

```bash
cd ~/.local/share/itv-release
~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py canary claude
~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py canary agy
```

Both must print `"passed": true`. Do not run `python -m itv.planner` without `--data-dir`, because
its default data directory is a different one.

### 6. Check what is missing

```bash
cd ~/.local/share/itv-release && ~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py check
```

It lists `drive.json`, the service account file, `backlog_until`, the key names of step 3, the
QuotaPulse usage and the search route, each with its state and never a value. It asks QuotaPulse, and
SearXNG for one `test` search; it sends no message and writes nothing. It exits 1 while a line says
`MISSING`. A set key is not tried, and the planner canaries of step 5 are not part of it.

## Start

The bot, in its own window (again after a reboot):

```bash
/usr/bin/tmux new-window -d -t agents -n itv-bot 'cd ~/.local/share/itv-release && ~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py bot'
```

One pass by hand first, and check its output:

```bash
cd ~/.local/share/itv-release && ~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py run
```

Then hourly with `crontab -e`:

```cron
15 * * * * /usr/bin/tmux new-window -d -t agents -n 'cron-itv-pilot' 'cd ~/.local/share/itv-release && timeout -v --kill-after=1m 50m ~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py run 2>&1 | tee -a ~/.local/share/instagram-to-value/pilot.log'
```

A repository that could not be fetched waits 2, 4, 8, 16 and then 24 hours between tries, so it does
not eat GitHub's 60 unauthenticated calls an hour. A new post that names it allows one try sooner.
`status` lists it with its next try.

Every 30 days, review the dated sections of `WORKFLOW-PROFILE.md` and update `Reviewed on`.

## Operator checks

**OP-4b, steady polling.** Over at least two scheduled Muse runs, `pilot.log` shows their reports
read, no unexplained Drive-silence alarm arrives, and the service account is still only a Viewer.

**OP-3, real dispositions.** Run `itv_pilot.py status`. Check a sample, including one `no action` and
one `shortlist` or `defer`, against your setup and the primary sources.

**OP-2, first real improvement.** Pick a real post, inspect the evidence and the prepared change on
the Telegram card, and approve its exact scope. The next pass applies it and starts the trial. Its
smoke check only confirms the files are in place; it starts no harness session. Your real sessions
are collected by the pass (see Session records). To stop a trial, or to add a session the pass cannot
read, write it by hand:

```bash
~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py observe sessions.json
```

```json
[{"session_id": "a-unique-id", "harness": "claude", "origin": "interactive", "turns": 12,
  "started_at": "2026-12-28T09:00:00+02:00", "metrics": {}, "issues": [], "notes": []}]
```

`harness` is `claude`, `codex` or `agy`; `origin` is `interactive` or `delegated`. Use the harness's
own session id as `session_id`, so that a session the pass also reads counts once. Add
`startup_failure`, `breakage` or `scope_violation` with a short text to stop the trial. After the
last comparable session the bot asks you to Keep or Revert, and the next pass carries it out.

## Stop and roll back

Undo an applied change first, with Revert on its card, and run one pass. Then remove the cron line
and close the `itv-bot` window.

Going back to the Meta.ai folders: put the three `ITV/inbox` folder ids back in `drive.json`, share
`ITV/inbox` with the service account as Viewer (without that it cannot read them). The bot needs no
restart.

## Not covered by the pilot

- Videos are not researched, and watchlist posts are not processed.
- A note cannot change what is installed, only where it loads and how long the trial runs.
- An expired request is not asked again unless you tap **Ask again**.
- Collected sessions carry no metrics, so the check-in card shows no numbers from them.

## Evidence form

Copy this to the data directory and fill it there. It can name real posts, so keep it out of the repo.

```text
Pinned main revision:
Pilot started (backlog_until):
Canary claude: passed/failed, harness version, date:
Canary agy:    passed/failed, harness version, date:
OP-4b: first and last scheduled poll, reports read, gaps:        Signed (Dan), date:
OP-3:  posts checked, what was wrong:                            Signed (Dan), date:
OP-2:  plan id and version, approved at, trial id,
       comparable sessions, Keep or Revert, why:                 Signed (Dan), date:
```
