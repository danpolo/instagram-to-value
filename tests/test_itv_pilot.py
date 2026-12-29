"""The offline pilot: saved reports to a disposition, an approved change and its trial (PLAN rev 7
§ Runtime entry points, release gates 2-4; AC-12, AC-20).

Offline: a fake rclone, recorded or synthetic search and model doubles, the real Telegram consumer
with a fake Bot API, and a temporary home. Everything but the last test is synthetic or already
committed; that one reads real exports only when ITV_SHADOW_DOCS_DIR is set and reports counts.
    python3 -m pytest tests/test_itv_pilot.py -v"""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_bot  # noqa: E402
import itv_pilot  # noqa: E402

from itv import approval, passive_trial, references, workflow_change  # noqa: E402
from itv import workflow_profile as wp  # noqa: E402
from itv.records import PointerCandidate, parse_post_url  # noqa: E402
from itv.registry import Registry  # noqa: E402
from itv.telegram_workflow import KIND, build_consumer  # noqa: E402
from test_approval import CHAT, Api, Bot, Clock, no_network  # noqa: E402,F401
from test_audit import GOOD, NOW as AUDIT_NOW, PROFILE, Web, repo_pages, repo_search  # noqa: E402
from test_drive_intake import FOLDERS, Drive  # noqa: E402
from test_planner import TUPLES, FakeHarness, _usage  # noqa: E402
from test_pointers import EXPECTED, FIXTURES, ROWS, recorded  # noqa: E402
from test_workflow_change import Crash, home, tree  # noqa: E402,F401

NOW = AUDIT_NOW
BOT_TOKEN = "123456:CANARY-BOT-TOKEN"
API_KEY = "CANARY-API-KEY-9f3a"
PRIVATE = "CANARY-PRIVATE-FILE"
SHORTCODE = "SynPilot{:02d}"
SKILL_NAME = "tidy-notes"
REPO = f"acme/{SKILL_NAME}"
COMMIT = "b2" * 20
SKILL = (Path(__file__).parent / "fixtures" / "itv_proposal" / "SKILL.md").read_text("utf-8")
README = ("# tidy-notes\n"
          "tidy-notes is a Claude Code skill that keeps one fact per note on Linux and macOS.\n")
FRESH = {"fetched_at": "2026-12-15T07:59:30Z",
         "claude": {"five_hour": {"pct": 10, "resets_at": "2026-12-15T11:00:00Z"},
                    "weekly": {"pct": 30, "resets_at": "2026-12-18T07:00:00Z",
                               "pace_delta": 12.0}}}

# The synthetic reports: (stream, title, summary). Ordinal = position, shortcode = position.
TOOLS = ["alpha-mark", "beta-lint", "gamma-diff", "delta-log", "eps-grep", "zeta-fmt",
         "eta-sync", "theta-run", "iota-pack", "kappa-view"]
SAVED = [(SKILL_NAME, f"Use {SKILL_NAME} to keep notes tidy."),
         ("Comment bait", "Comment LINK and I will send you the list."),
         *((name, f"{name} saves time.") for name in TOOLS[:6]),
         ("Owned", "Herdr runs your agents."),
         ("Two tools", f"{TOOLS[0]} beats {TOOLS[1]} for notes.")]
BACKFILL = [*((name, f"{name} is old news.") for name in TOOLS[6:10]),
            ("Again", f"{SKILL_NAME} once more.")]


def report(stream, posts, *, first=1, extra=""):
    lines = [f"ITV {stream} 2026-12-15 06:00", "Metadata header", "Source: synthetic",
             "Posts scanned: synthetic", extra, ""]
    for offset, (title, summary) in enumerate(posts):
        lines += [f"{offset + 1}. {title}",
                  f"Link: https://www.instagram.com/reel/{SHORTCODE.format(first + offset)}/",
                  "Creator: @synthetic_maker", "Media Type: Reel", "Category: ", "Scope: ",
                  f"Summary: {summary}", "On-Screen Details: ",
                  "Posted At: 2026-12-10 10:00:00", "Caption: ", "", ""]
    return "\n".join(lines).encode("utf-8")


def add_report(drive, stream, data, *, doc_id=None, modified="2026-12-15T06:30:00.000Z"):
    drive.add(stream, doc_id or f"doc-{stream}", name=f"ITV {stream} 2026-12-15 06:00",
              data=data, modified=modified)


class Cloud(Web):
    """Search, pages and the hosted model, plus the public API of one installable repository."""

    def __init__(self, *, names=(), **kw):
        pages = repo_pages(SKILL_NAME, README)
        searches = repo_search(SKILL_NAME)
        for name in TOOLS:
            pages |= repo_pages(name, f"# {name}\n{GOOD}".replace("zed", name))
            searches |= repo_search(name)
        answer = {"summary_quotes": ["tidy-notes is a Claude Code skill that keeps one fact per "
                                     "note on Linux and macOS."],
                  "claim_quotes": [], "risk_quotes": [], "overlaps": [], "alternatives": []}
        super().__init__(pages, searches, {SKILL_NAME: answer}, **kw)
        self.names = [SKILL_NAME, *TOOLS, "Herdr", *names]
        self.broken = set()      # a title whose extraction raises
        self.outbound = []       # every payload that would have left the host

    def search(self, query, max_results=5):
        self.outbound.append(query)
        return super().search(query, max_results)

    def fetch(self, url, *, exact=False):
        self.outbound.append(url)
        api, raw = f"https://api.github.com/repos/{REPO}", "https://raw.githubusercontent.com/"
        files = {f"skills/{SKILL_NAME}/SKILL.md": SKILL}
        if url == f"{api}/commits?per_page=1":
            text = json.dumps([{"sha": COMMIT}])
        elif url == f"{api}/git/trees/{COMMIT}?recursive=1":
            text = json.dumps({"truncated": False, "tree": [
                {"path": path, "type": "blob", "mode": "100644", "size": len(body.encode())}
                for path, body in files.items()]})
        elif url.startswith(f"{raw}{REPO}/{COMMIT}/"):
            text = files[url.removeprefix(f"{raw}{REPO}/{COMMIT}/")]
        else:
            return super().fetch(url, exact=exact)
        return {"route": "direct", "url": url, "content_type": "text/plain", "text": text}

    def complete(self, prompt, schema):
        self.outbound.append(prompt)
        if "\nENTITY: " in prompt:
            return super().complete(prompt, schema)
        self._check("extract")
        self.prompts.append(prompt)
        post = json.loads(prompt[prompt.index("\nPOST:\n") + 7:])
        if post["title"] in self.broken:
            raise KeyError("boom")
        text = f"{post['title']} {post['summary']}"
        return {"pointers": [{"name": n, "type": "tool", "resolved": True}
                             for n in self.names if n.lower() in text.lower()],
                "claims": []}


def commands(home):
    """The approved recipe commands the apply step runs (stand-in scripts in the temporary home)."""
    def run(argv, _home):
        return workflow_change.run_command(argv, home)
    return run


class Pilot:
    """A data directory, a home and the doubles; `run()` is one `itv_pilot.py run`."""

    def __init__(self, root, home, cloud=None, *, backlog_until=None, secrets=True,
                 usage=FRESH, profile=PROFILE):
        self.data, self.home = root / "data", home
        self.data.mkdir(parents=True, exist_ok=True)
        config = {f"inbox_{stream}_folder_id": folder for stream, folder in FOLDERS.items()}
        config["service_account_file"] = "/nonexistent/key.json"
        if backlog_until:
            config["backlog_until"] = backlog_until
        (self.data / "drive.json").write_text(json.dumps(config))
        self.secrets = self.data / "secrets.env"
        self.secrets.write_text(
            f"TELEGRAM_BOT_TOKEN={BOT_TOKEN}\nTELEGRAM_ALLOWED_CHAT_ID={CHAT}\n"
            f"GEMINI_API_KEY={API_KEY}\n" if secrets else "")
        (self.data / wp.FILENAME).write_text(profile)
        self.drive, self.cloud = Drive(), cloud or Cloud()
        self.clock = Clock()
        self.clock.now = NOW
        self.usage = usage
        self.command_run = commands(home)
        self.api = Api()

    def run(self, *argv):
        return itv_pilot.main(
            ["run", "--data-dir", str(self.data), "--secrets", str(self.secrets), *argv],
            drive_run=self.drive, routes=self.cloud, now=self.clock, usage=lambda: self.usage,
            home=self.home, command_run=self.command_run, host=lambda: {},
            probe=lambda argv: wp.Probe("ok", "1.0.0"))

    def registry(self):
        return Registry(self.data / "registry.sqlite")

    def bot(self, *taps, backlog_until=None):
        """One life of the single consumer, with every lane's buttons, then Dan's taps."""
        with self.registry() as reg:
            bot = Bot.__new__(Bot)
            bot.api = self.api
            bot.consumer = build_consumer(reg, chat_id=CHAT, clock=self.clock,
                                          callbacks=itv_pilot.callbacks(),
                                          backlog_until=backlog_until)
            bot.consumer.recover()
            bot.run()
            for label, about in taps:
                bot.tap(label, about)
        return bot

    def rows(self, sql, *params):
        with self.registry() as reg, reg.transaction() as conn:
            return [dict(row) for row in conn.execute(sql, params)]

    def count(self, table):
        return self.rows(f"SELECT count(*) AS n FROM {table}")[0]["n"]

    def messages(self):
        with self.registry() as reg:
            return [i["payload"]["text"] for i in reg.intents(kind=KIND)]

    def posts(self):
        return {row["external_id"]: row["disposition"]
                for row in self.rows("SELECT external_id, disposition FROM post")}

    def footprint(self):
        """Everything a replay must not add to."""
        return ({t: self.count(t) for t in ("post", "entity", "audit", "approval", "trial",
                                             "outbox", "claim", "entity_save")},
                len(self.cloud.searched), len(self.cloud.prompts), len(self.api.sent),
                (self.home / "calls.log").read_text() if (self.home / "calls.log").exists() else "")


def session(n, **over):
    return {"session_id": f"s{n}", "harness": "claude", "origin": "interactive", "turns": 3,
            "started_at": f"2027-01-{n:02d}T09:00:00Z", "metrics": {}, **over}


# --- the whole slice -------------------------------------------------------------------------

def test_takes_fifteen_posts_to_a_disposition_a_change_and_a_revert(tmp_path, home, capsys):
    (home / ".private").write_text(PRIVATE)
    before = tree(home)
    pilot = Pilot(tmp_path, home, backlog_until="2026-12-01T00:00:00Z")
    add_report(pilot.drive, "saved", report("saved", SAVED))
    add_report(pilot.drive, "backfill", report("backfill", BACKFILL, first=len(SAVED) + 1))
    add_report(pilot.drive, "watchlist",
               report("watchlist", [("watched-only", "watched-only saves time.")], first=90))
    pilot.cloud.names.append("watched-only")

    assert pilot.run() == 0

    assert len(SAVED) + len(BACKFILL) == 15
    selected = pilot.rows("SELECT external_id, disposition FROM post WHERE selected = 1")
    assert len(selected) == 15 and all(row["disposition"] for row in selected)
    assert pilot.posts()[SHORTCODE.format(2)] == "comment_bait"
    assert pilot.posts()[SHORTCODE.format(9)] == "no_action"            # already installed
    assert pilot.posts()[SHORTCODE.format(90)] is None                  # no watch processing
    assert not any("watched-only" in payload for payload in pilot.cloud.outbound)
    [card] = pilot.rows("SELECT plan_id, scope, decision FROM approval")
    assert (card["scope"], card["decision"]) == ("persistent_apply", "pending")

    pilot.bot(("Approve", "part"))
    results = [m for m in pilot.api.sent if m["text"].startswith("Result for ")]
    assert len(results) == 15
    assert pilot.run() == 0
    installed = home / "agent-skills/skills" / SKILL_NAME / "SKILL.md"
    assert installed.read_text() == SKILL and (home / ".claude/skills" / SKILL_NAME).is_symlink()
    [trial] = pilot.rows("SELECT id, state, result_json FROM trial")
    smoke = json.loads(trial["result_json"])["smoke"]
    assert smoke["passed"] and "no harness session" in smoke["detail"]

    sessions = tmp_path / "sessions.json"
    sessions.write_text(json.dumps([session(n) for n in range(1, 5)]))
    observe = ["observe", "--data-dir", str(pilot.data), str(sessions)]
    assert itv_pilot.main(observe) == 0
    assert itv_pilot.main(observe) == 0                                 # the same sessions again
    pilot.bot(("Revert", "trial check-in"))    # the check-in card arrived at four of four
    assert pilot.run() == 0
    after = tree(home)
    assert not installed.exists() and after == before                   # rollback check
    assert pilot.rows("SELECT state FROM trial")[0]["state"] == passive_trial.REVERTED

    for _ in range(5):           # the other shortlisted repositories are looked up, three a pass
        assert pilot.run() == 0
    pilot.bot()
    settled = pilot.footprint()
    for doc in pilot.drive.folders[FOLDERS["saved"]].values():
        doc["modified"] = "2026-12-15T07:00:00.000Z"                    # re-exported, same text
    pilot.run()
    pilot.run()
    pilot.bot()
    assert pilot.footprint() == settled                                 # zero duplicates
    assert settled[4].count("install") == 2                             # one apply, one restore

    for payload in [*pilot.cloud.outbound, *(m["text"] for m in pilot.api.sent),
                    *(" ".join(argv) for argv in pilot.drive.calls)]:
        for canary in (BOT_TOKEN, API_KEY, PRIVATE):
            assert canary not in payload
    capsys.readouterr()
    assert itv_pilot.main(["status", "--data-dir", str(pilot.data)]) == 0
    listed = capsys.readouterr().out
    assert listed.count("instagram.com/") == 15 and "waiting" not in listed


def test_backlog_needs_a_cutoff_when_a_bot_is_live(tmp_path, home):
    pilot = Pilot(tmp_path, home)
    add_report(pilot.drive, "backfill", report("backfill", BACKFILL))

    assert pilot.run() == 1
    assert pilot.run() == 1
    assert pilot.drive.calls == [] and pilot.count("post") == 0
    [notice] = pilot.messages()
    assert "backlog_until" in notice

    offline = Pilot(tmp_path / "offline", home, secrets=False)
    add_report(offline.drive, "backfill", report("backfill", BACKFILL))
    assert offline.run() == 0 and offline.count("post") == len(BACKFILL)


def test_backlog_posts_wait_for_spare_quota_and_get_no_reply(tmp_path, home):
    behind = {**FRESH, "claude": {**FRESH["claude"],
                                  "weekly": {**FRESH["claude"]["weekly"], "pace_delta": -20.0}}}
    pilot = Pilot(tmp_path, home, backlog_until="2026-12-15T09:00:00Z", usage=behind)
    add_report(pilot.drive, "backfill", report("backfill", BACKFILL))

    assert pilot.run() == 0
    assert pilot.cloud.calls == 0 and set(pilot.posts().values()) == {None}

    pilot.usage = FRESH
    assert pilot.run("--max-posts", "2") == 0
    assert sum(bool(d) for d in pilot.posts().values()) == 2
    assert pilot.run() == 0
    assert all(pilot.posts().values())
    pilot.bot(backlog_until="2026-12-15T09:00:00Z")
    assert not any(m["text"].startswith("Result for") for m in pilot.api.sent)


def test_picks_are_researched_and_announced(tmp_path, home):
    names = [f"pick-tool-{n}" for n in range(7)]
    cloud = Cloud(names=names)
    for name in names:
        cloud.pages |= repo_pages(name, GOOD.replace("zed", name))
        cloud.searches |= repo_search(name)
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved", report("saved", [("List", " and ".join(names) + ".")]))
    assert pilot.run() == 0
    assert pilot.count("audit") == 5
    pilot.bot(("pick-tool-5", "Pick what else"))
    assert pilot.run() == 0
    assert pilot.count("audit") == 6
    assert sum("Researched your pick pick-tool-5" in m for m in pilot.messages()) == 1
    assert pilot.run() == 0
    assert sum("Researched your pick" in m for m in pilot.messages()) == 1


@pytest.mark.parametrize("researched", [True, False])
def test_a_pick_merged_into_another_entry_is_still_answered(tmp_path, home, researched):
    """A merge deletes the picked entity, before or after its research."""
    pilot = Pilot(tmp_path, home, secrets=False)
    with pilot.registry() as reg:
        post = reg.upsert_post(parse_post_url("https://www.instagram.com/reel/SynPilot01/"),
                               seen_at=NOW, selected=True).id
        keep, drop = (reg.upsert_entity(PointerCandidate(name)).id for name in TOOLS[:2])
        key = f"audit_request:{post}:{drop}"
        reg.add_intent(key, "audit_request", {"post_id": post, "entity_id": drop})
        if researched:
            reg.claim_intent(key)
            reg.settle_intent(key, "done", {"disposition": "no_action"})
        reg.confirm_merge(keep, drop, actor="test", reason="same")

    assert pilot.run() == 0
    assert pilot.run() == 0

    [told] = [m for m in pilot.messages() if "Your pick from" in m]
    assert "SynPilot01" in told and ("no action" in told) == researched


# --- AC-12 -----------------------------------------------------------------------------------

def test_surfaces_restart_and_gate_failures(tmp_path, home):
    cloud = Cloud()
    pilot = Pilot(tmp_path, home, cloud, usage=None, secrets=False)
    add_report(pilot.drive, "saved",
               report("saved", [(SKILL_NAME, f"Use {SKILL_NAME}."), ("Broken", "beta-lint."),
                                ("Good", "gamma-diff saves time.")],
                      extra="Gap: the second page was not checked."))

    # no quota telemetry: nothing is researched, nothing is claimed as done
    assert pilot.run() == 1
    assert cloud.calls == 0 and set(pilot.posts().values()) == {None}
    assert any("not checked" in m for m in pilot.messages())            # partial batch

    # one post fails, no model route for another day: both surfaced, neither marked done
    pilot.usage = FRESH
    cloud.defer = {"extract"}
    assert pilot.run() == 0
    assert pilot.run() == 0
    assert set(pilot.posts().values()) == {None} and pilot.count("audit") == 0
    assert sum("no model route" in m for m in pilot.messages()) == 1
    cloud.defer = set()
    cloud.broken = {"Broken"}
    assert pilot.run() == 1
    assert pilot.run() == 1
    assert pilot.posts()[SHORTCODE.format(2)] is None and pilot.posts()[SHORTCODE.format(3)]
    assert sum("could not be processed" in m for m in pilot.messages()) == 1
    cloud.broken = set()

    # a profile that fails its check stops research and proposals, not the rest
    good = (pilot.data / wp.FILENAME).read_text()
    (pilot.data / wp.FILENAME).write_text("# Workflow profile\n\n## Nonsense\n")
    audits = pilot.count("audit")
    assert pilot.run() == 1
    assert pilot.run() == 1
    assert pilot.count("audit") == audits
    assert sum("workflow profile" in m.lower() for m in pilot.messages()) == 1
    (pilot.data / wp.FILENAME).write_text(good)

    # an approval that lapses grants nothing and says so once
    assert pilot.run() == 0
    assert pilot.count("approval") == 1
    pilot.clock.advance(days=8)
    pilot.usage = {**FRESH, "fetched_at": "2026-12-23T07:59:30Z"}
    pilot.run()
    pilot.run()
    assert sum("expired without an answer" in m for m in pilot.messages()) == 1
    assert pilot.rows("SELECT decision FROM approval")[0]["decision"] == "pending"
    assert not (home / "agent-skills/skills" / SKILL_NAME).exists()

    # missing heartbeats: one alarm per silent stream
    alarms = [m for m in pilot.messages() if "no new saved report" in m]
    assert len(alarms) == 1


def test_a_failure_that_returns_after_a_recovery_is_told_again(tmp_path, home, capsys):
    pilot = Pilot(tmp_path, home, secrets=False)
    path = pilot.data / wp.FILENAME
    good = path.read_text()
    for told in (1, 2):
        path.write_text("# Workflow profile\n\n## Nonsense\n")
        assert pilot.run() == 1
        pilot.clock.advance(hours=1)
        assert pilot.run() == 1
        assert sum("workflow profile failed" in m for m in pilot.messages()) == told
        path.write_text(good)
        pilot.clock.advance(hours=1)
        assert pilot.run() == 0
        pilot.clock.advance(hours=1)
    assert "workflow_profile.py:" in capsys.readouterr().out      # the log says where


def test_an_interrupted_apply_is_resumed_once(tmp_path, home):
    pilot = Pilot(tmp_path, home, secrets=False)
    add_report(pilot.drive, "saved", report("saved", SAVED[:1]))
    assert pilot.run() == 0
    pilot.bot(("Approve", "part"))
    real = pilot.command_run

    def dies(argv, root):
        real(argv, root)
        raise Crash()

    pilot.command_run = dies
    with pytest.raises(Crash):
        pilot.run()
    assert pilot.count("trial") == 0
    pilot.command_run = real

    pilot.run()
    pilot.run()

    [state] = {workflow_state(pilot, row["effect_key"])
               for row in pilot.rows("SELECT effect_key FROM approval")}
    assert state in (workflow_change.RESTORED, workflow_change.APPLIED)
    assert pilot.count("trial") == (state == workflow_change.APPLIED)
    words = [m for m in pilot.messages() if m.startswith(("Applied", "Restored"))]
    assert len(words) == 1 and words[0].startswith(
        "Applied" if state == workflow_change.APPLIED else "Restored")


def test_an_approval_that_lapses_before_the_pass_changes_nothing(tmp_path, home):
    pilot = Pilot(tmp_path, home, secrets=False)
    add_report(pilot.drive, "saved", report("saved", SAVED[:1]))
    assert pilot.run() == 0
    pilot.bot(("Approve", "part"))
    before = tree(home)
    pilot.clock.advance(days=8)

    assert pilot.run() == 0
    assert pilot.run() == 0

    assert tree(home) == before and pilot.count("trial") == 0
    assert not (home / "calls.log").exists()
    assert sum("was not applied" in m for m in pilot.messages()) == 1


def workflow_state(pilot, effect_key):
    with pilot.registry() as reg:
        return workflow_change.trace(reg, effect_key)["state"]


def test_a_crash_between_apply_and_trial_still_starts_the_trial(tmp_path, home, monkeypatch):
    pilot = Pilot(tmp_path, home, secrets=False)
    add_report(pilot.drive, "saved", report("saved", SAVED[:1]))
    assert pilot.run() == 0
    pilot.bot(("Approve", "part"))
    real = passive_trial.start_trial

    def dies(*args, **kwargs):
        raise Crash()

    monkeypatch.setattr(passive_trial, "start_trial", dies)
    with pytest.raises(Crash):
        pilot.run()
    monkeypatch.setattr(passive_trial, "start_trial", real)
    applies = (home / "calls.log").read_text()

    assert pilot.run() == 0
    assert pilot.count("trial") == 1
    assert (home / "calls.log").read_text() == applies


# --- AC-20 -----------------------------------------------------------------------------------

def saved_audit_report():
    lines = ["ITV saved 2026-12-15 06:00", "Metadata header", "Source: synthetic Saved audit", ""]
    for n, row in sorted(ROWS.items()):
        lines += [f"{n}. {row['title']}", f"Link: {row['url']}", f"Creator: {row['creator']}",
                  f"Media Type: {row['media_type']}", f"Category: {row['category']}",
                  f"Scope: {row['scope']}", f"Summary: {row['summary']}",
                  f"On-Screen Details: {row['details']}", "", ""]
    return "\n".join(lines).encode("utf-8")


class Recorded(Web):
    """The committed audit doubles, with the recorded extraction answers in place of a model."""

    def __init__(self):
        super().__init__()          # test_audit merges in the synthetic pages
        self.extract = recorded()

    def fetch(self, url, *, exact=False):
        return super().fetch(url, exact=exact)

    def complete(self, prompt, schema):
        if "\nENTITY: " in prompt:
            return super().complete(prompt, schema)
        if prompt.startswith(references.PROMPT):     # these posts point to no other video
            return {"videos": []}
        return self.extract(prompt, schema)


def test_covers_all_real_post_outcomes(tmp_path, home):
    profile = (FIXTURES / "WORKFLOW-PROFILE.md").read_text("utf-8")
    pilot = Pilot(tmp_path, home, Recorded(), secrets=False, profile=profile)
    add_report(pilot.drive, "saved", saved_audit_report())

    assert pilot.run() == 0

    ids = {n: row["url"].rstrip("/").rsplit("/", 1)[1] for n, row in ROWS.items()}
    posts = pilot.posts()
    assert set(posts) == set(ids.values()) and len(posts) == 15
    assert all(posts.values())
    named = {n: {row["name"].lower() for row in pilot.rows(
                 "SELECT e.display_name AS name FROM entity_save s"
                 " JOIN entity e ON e.id = s.entity_id JOIN post p ON p.id = s.post_id"
                 " WHERE p.external_id = ?", code)} for n, code in ids.items()}
    assert named == EXPECTED                                    # nothing invented, nothing lost
    assert posts[ids[2]] == "comment_bait"
    assert pilot.rows("SELECT count(*) AS n FROM entity_save s JOIN post p ON p.id = s.post_id"
                      " WHERE p.external_id = ?", ids[2])[0]["n"] == 0
    [graphify] = pilot.rows("SELECT id, lifecycle FROM entity WHERE lower(display_name) ="
                            " 'knotwork'")
    assert graphify["lifecycle"] == "Untried"
    assert {row["stance"] for row in pilot.rows(
        "SELECT stance FROM claim WHERE entity_id = ?", graphify["id"])} >= {"counters"}
    for name in ("corralo", "polyrelay"):                         # already owned: not researched
        [audit] = pilot.rows("SELECT a.disposition, a.findings_json FROM audit a JOIN entity e"
                             " ON e.id = a.entity_id WHERE lower(e.display_name) = ?", name)
        assert audit["disposition"] == "no_action"
        assert not json.loads(audit["findings_json"])["researched"]
    assert not pilot.rows("SELECT 1 FROM claim WHERE verification NOT IN"
                          " ('unverified', 'self_reported', 'primary_source')")
    settled = pilot.footprint()
    assert pilot.run() == 0
    assert pilot.footprint() == settled


# --- the bot and the planner boundary ---------------------------------------------------------

def test_the_bot_gets_every_callback_and_the_drive_settings(tmp_path, home, monkeypatch):
    pilot = Pilot(tmp_path, home, backlog_until="2026-12-15T09:00:00+02:00")
    config = json.loads((pilot.data / "drive.json").read_text())
    (pilot.data / "drive.json").write_text(json.dumps(config | {"manual_link_gap_hours": 40}))
    seen = {}

    async def serve(consumer, bot, chat_id):
        seen["consumer"] = consumer

    monkeypatch.setattr(itv_bot, "serve", serve)
    assert itv_pilot.main(["bot", "--data-dir", str(pilot.data),
                           "--secrets", str(pilot.secrets)]) == 0

    consumer = seen["consumer"]
    assert set(consumer._handlers) == {approval.PREFIX, passive_trial.PREFIX,
                                       workflow_change.PREFIX}
    assert consumer.gap_hours == 40 and consumer.backlog_until == "2026-12-15T07:00:00Z"


@pytest.mark.parametrize("harness", ["claude", "agy"])
def test_planner_canary_stays_read_only(tmp_path, home, harness, capsys):
    pilot = Pilot(tmp_path, home)
    (pilot.data / "planner.json").write_text(json.dumps({"tuples": TUPLES, "launch_cap": 2}))
    fake, when = FakeHarness(), datetime(2026, 10, 8, 15, 10, tzinfo=timezone.utc)

    code = itv_pilot.main(["canary", harness, "--data-dir", str(pilot.data)], run=fake,
                          usage=lambda: _usage(), now=lambda: when)

    report_ = json.loads(capsys.readouterr().out)
    assert code == 0 and report_["passed"] and fake.launches == [harness]
    assert (pilot.data / "planner_state.json").exists()

    leaky = FakeHarness(leaky=(harness,), version="2.0.0")
    assert itv_pilot.main(["canary", harness, "--data-dir", str(pilot.data)], run=leaky,
                          usage=lambda: _usage(), now=lambda: when) == 1


# --- real exports, only on request ------------------------------------------------------------

@pytest.mark.skipif(not os.environ.get("ITV_SHADOW_DOCS_DIR"),
                    reason="ITV_SHADOW_DOCS_DIR not set")
def test_real_exports_end_with_a_disposition_each(tmp_path, home, capsys):
    """Untrusted real text. Assertions and output carry counts only."""
    root = Path(os.environ["ITV_SHADOW_DOCS_DIR"]) / "inbox"
    pilot = Pilot(tmp_path, home, Cloud(), secrets=False, backlog_until="2030-01-01T00:00:00Z")
    pilot.cloud.names = []
    docs = 0
    for stream in FOLDERS:
        for n, path in enumerate(sorted((root / stream).glob("*.txt"))):
            pilot.drive.add(stream, f"{stream}-{n}", name=path.stem, data=path.read_bytes(),
                            modified="2026-12-15T06:30:00.000Z")
            docs += 1
    for _ in range(10):
        assert pilot.run("--max-posts", "1000") == 0

    counts = pilot.rows("SELECT count(*) AS posts, count(disposition) AS done FROM post"
                        " WHERE selected = 1")[0]
    print(f"docs={docs} selected={counts['posts']} with_disposition={counts['done']}"
          f" entities={pilot.count('entity')} gaps={pilot.count('gap')}")
    assert docs and counts["posts"] and counts["done"] == counts["posts"]
    settled = pilot.footprint()
    assert pilot.run("--max-posts", "1000") == 0
    assert pilot.footprint() == settled
