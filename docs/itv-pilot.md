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
8. Judges again, from the stored evidence, the audits that could not tell which harnesses are
   installed, once the profile can. No search or model call. A harness is found on `PATH` or in
   `~/.local/bin`; Codex not being installed is no doubt.
9. Reads the YouTube links you sent the bot and the videos that saved posts refer to (see Videos
   you send and Referenced videos).
10. Researches selected posts as QuotaPulse allows, 20 at most (`--max-posts`).
11. Looks up at most 3 shortlisted repositories and asks about at most one new change at a time.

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
usable quota, the pass tells you, at most once a day, and exits 1.

Every pass that leaves posts waiting logs one line with how many and why. Once posts have been
waiting for a day, backlog ones included, you are told at most once a day, unless a message of that
day already said why.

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

Looking for the videos a post refers to, and reading one video, count the same way: one that keeps
ending the pass is given up after 3 tries, and until then goes behind the others.

A shortlisted tool that gets no card is explained once, with its link: nothing installable, the
repository could not be read, or it was refused. A tool only your old backlog names is not
explained. A tool that a post you decided names gets a card only after you save it again; what you
decided about the tool itself still holds.

While a card waits for your answer, no other is asked. A tool that gets no card is still explained
at once. One that would get a card is told once per check that its card comes after the open one is
answered or expires; the card follows on the next pass after that.

A repository found by searching for a tool's name, which no saved post links, can still be
shortlisted. Its card says so in the first risk line: check that it is the one you meant.

## Picking a tool you already used

A pick list button queues research. For a tool you have tried, adopted or rejected it asks instead:
what you did with it and when, the last check's result and date, and two buttons.

- **Check again** queues a new check. Its result is judged as for a tool you never used, and the
  message says what you had done, the new result and whether it changed. A shortlisted result gets
  an approval card like any other. A tool that is installed is not offered again. Your earlier
  decision stays on record.
- **Leave it** ends the pick. Nothing is checked or changed.

Nothing is researched until you answer, and an open question is not repeated. It expires after 14
days. After an answer, an expiry or a finished check, picking the tool again asks again. Only the
newest question's buttons work. Posts naming the tool still say "already rejected" (or tried,
adopted).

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

## Retry restore

An apply that fails or is interrupted is put back to how it was before. When that cannot be done,
for example because a file was edited meanwhile, the message says what is in the way and what to
do, with a **Retry restore** button. Only your chat is heard, and each press gives one try on the
next pass, which checks the files again. What you changed elsewhere in the meantime is left alone
and does not hold the restore back. No other change is applied until the restore succeeds.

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
starts it. Without SearXNG or a Tavily key, research waits. By default each search request,
including `itv_pilot.py check`, asks SearXNG for `duckduckgo`, `google cse` and `yahoo`
(`engines=duckduckgo,google cse,yahoo`); no extra engine list is needed in `settings.yml`. These
commands have not been run here:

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

The bot, as a systemd user service, so that it comes back by itself after it stops or after a reboot
(a reboot needs lingering: `loginctl show-user "$USER" -p Linger` says `yes`). Save this as
`~/.config/systemd/user/itv-bot.service`:

```ini
[Unit]
Description=Instagram-to-Value Telegram bot

[Service]
Type=forking
ExecStart=/usr/bin/tmux -L itv-bot new-session -d -s itv-bot -n main 'cd %h/.local/share/itv-release && %h/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py bot'
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload && systemctl --user enable --now itv-bot
```

`tmux -L itv-bot attach` shows it. A second bot cannot run: each takes a lock beside the database and
holds it while it lives. After moving the pinned copy, `systemctl --user restart itv-bot`.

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

## Videos you send

Send the bot one or more YouTube video links from your own chat; anyone else is ignored. It answers
`Got it:` for each. The next pass reads each video once (captions only) and treats it as a saved post
you picked: it is never backlog, and its result comes to you.

- A video without usable captions gets one `Not evaluated:` answer with the reason.
- The reading rules of referenced videos apply: 10 reads a day for both together, a failed read tried
  again after 12 hours, five times in all, then the same one answer. Your links are read first. One
  over the daily cap waits for a later pass, without a message; `status` shows it.
- Watch, `youtu.be`, Shorts and live links work. A playlist or channel address names no single
  video and is not read; a watch link inside a playlist reads that one video.
- A link you send again is not read again. The cap of 3 videos per post does not apply to yours.

## Referenced videos

A YouTube video that a saved post links, or names by title and speaker, becomes a post of its own.
It is read with `yt-dlp` (captions only, no login, no cookies), then researched like any post. Its
result names the post it came from. A video from a backlog post is backlog too.

- A named video is used only on a certain match: one search result with that exact title, on that
  channel. Otherwise it is recorded as unresolved, and nothing is guessed.
- At most 3 videos per post and 10 reads a day. A video's own links and mentions are not followed.
- A video without captions is recorded once. A read that fails (YouTube blocking, network) is tried
  again after 12 hours, five times in all. Only the start of a long transcript is read (13 kB).
- `status` counts references found, read, unresolved, dropped and waiting, and lists the channels.
  A channel is not added to any watchlist: Muse watches Instagram creators only.
- Instagram and TikTok videos that a post links are recorded as dropped.

`yt-dlp` must be installed (on `PATH` or `~/.local/bin`). `pip install -U yt-dlp` or the like fixes
most `failed` reads after YouTube changes something.

## Your decisions on posts

    ~/projects/instagram-to-value/.venv/bin/python scripts/itv_pilot.py decide decisions.txt

One `<post address> try|save|skip` per line (`clear` takes one back; `#` starts a comment). A decided
post is not researched, sends no result, and the tools it names are not proposed. Videos that a `try`
or `save` post refers to are still followed; a skipped post's are not. A file with a bad line changes
nothing. A decided post that was never read has no tools on record, so a later post naming the same
tool is still researched.

## Stop and roll back

Undo an applied change first, with Revert on its card, and run one pass. Then remove the cron line
and stop the bot (`systemctl --user disable --now itv-bot`).

Going back to a revision without referenced videos needs no change to the database's structure, but
that revision would send a result for every video read from a backlog post. Stop the bot service,
let a running pass end, and take those videos off the list before the old revision starts:

```bash
~/projects/instagram-to-value/.venv/bin/python - <<'EOF'
import sqlite3
from pathlib import Path
with sqlite3.connect(Path.home() / ".local/share/instagram-to-value/registry.sqlite") as db:
    print(db.execute("""UPDATE post SET selected = 0 WHERE platform = 'youtube'
        AND id IN (SELECT post_id FROM post_evidence WHERE bot_update_id LIKE 'ref:%')
        AND id NOT IN (SELECT post_id FROM post_evidence
                       WHERE bot_update_id NOT LIKE 'ref:%')""").rowcount, "video(s) taken off")
EOF
```

The old revision also ignores what `decide` loaded: a post you decided that way is researched again.
Skips stored before `decide` existed still count.

Going back to the Meta.ai folders: put the three `ITV/inbox` folder ids back in `drive.json`, share
`ITV/inbox` with the service account as Viewer (without that it cannot read them). The bot needs no
restart.

## Not covered by the pilot

- Watchlist posts are not processed.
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
