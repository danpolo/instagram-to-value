"""The pilot keeps moving: failing posts and repositories do not hold back the rest, and the bot
follows `drive.json` without a restart (ITV-IMPL-17).

Offline and synthetic, with the doubles of the pilot's own tests.
    python3 -m pytest tests/test_itv_pass_retry.py -v"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_bot  # noqa: E402
import itv_pilot  # noqa: E402

from itv import proposal  # noqa: E402
from itv.records import parse_post_url  # noqa: E402
from itv.routes import RouteDeferred  # noqa: E402
from test_approval import no_network  # noqa: E402,F401
from test_itv_pilot import (NOW, REPO, SAVED, SHORTCODE, SKILL_NAME, Cloud,  # noqa: E402
                            Pilot, add_report, report)
from test_workflow_change import home  # noqa: E402,F401


_INSTALL_FILES = ("/commits?", "/git/trees/", "raw.githubusercontent.com")


class Flaky(Cloud):
    """Records every post read; `stuck` titles never get a model route."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.read, self.stuck = [], set()
        self.fails_at, self.asked = None, []    # fetches of the files to install

    def complete(self, prompt, schema):
        if "\nPOST:\n" in prompt:
            title = json.loads(prompt[prompt.index("\nPOST:\n") + 7:])["title"]
            self.read.append(title)
            if title in self.stuck:
                raise RouteDeferred({"gemini": "too_large"})
        return super().complete(prompt, schema)

    def fetch(self, url, *, exact=False):
        # The audit also reads the GitHub API exactly; those are not counted here.
        if exact and any(part in url for part in _INSTALL_FILES):
            self.asked.append(url)
            if self.fails_at and self.fails_at in url:
                raise RouteDeferred({"direct": "http_403"})
        return super().fetch(url, exact=exact)


def done(pilot, *ordinals):
    posts = pilot.posts()
    return [bool(posts[SHORTCODE.format(n)]) for n in ordinals]


# --- failing posts ---------------------------------------------------------------------------

def test_twenty_failing_posts_do_not_hold_back_a_new_one(tmp_path, home):
    cloud = Flaky()
    failing = [f"Broken {n}" for n in range(20)]
    cloud.broken = set(failing)
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved", report("saved", [*((t, "x") for t in failing),
                                                      ("Fresh", "gamma-diff saves time.")]))
    assert pilot.run() == 1
    assert done(pilot, 21) == [False] and len(cloud.read) == 20
    pilot.clock.advance(hours=1)

    cloud.read.clear()
    assert pilot.run() == 1

    assert done(pilot, 21) == [True]
    assert cloud.read[0] == "Fresh"
    assert len(cloud.read) == 20 and set(cloud.read[1:]) <= set(failing)     # still retried

    cloud.broken = set()                                    # they recover, and nothing doubles
    for _ in range(3):
        pilot.clock.advance(hours=1)
        assert pilot.run() == 0
    assert done(pilot, *range(1, 22)) == [True] * 21
    settled = pilot.footprint()
    assert pilot.run() == 0
    assert pilot.footprint() == settled


def test_retries_take_turns_oldest_first(tmp_path, home):
    cloud = Flaky()
    cloud.broken = {"A", "B", "C"}
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved", report("saved", [("A", "x"), ("B", "x"), ("C", "x")]))
    seen = []
    for _ in range(4):
        cloud.read.clear()
        pilot.run("--max-posts", "2")
        seen.append("".join(cloud.read))
        pilot.clock.advance(hours=1)

    # Equal ages go in id order. A failed three times by the fourth pass and is left alone.
    assert seen == ["AB", "CA", "BA", "CB"], seen


def test_a_post_without_a_model_route_does_not_block_the_next(tmp_path, home):
    cloud = Flaky()
    cloud.stuck = {"Stuck"}
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved",
               report("saved", [("Stuck", "x"), ("Fresh", "gamma-diff saves time.")]))
    assert pilot.run() == 0
    pilot.clock.advance(hours=1)

    assert pilot.run() == 0

    assert done(pilot, 1, 2) == [False, True]


def test_a_new_backlog_post_is_not_held_back_by_a_failing_newer_save(tmp_path, home):
    cloud = Flaky()
    cloud.broken = {"Broken"}
    pilot = Pilot(tmp_path, home, cloud, secrets=False, backlog_until="2030-01-01T00:00:00Z")
    add_report(pilot.drive, "backfill", report("backfill", [("Old", "gamma-diff.")]))
    with pilot.registry() as reg:
        key = parse_post_url(f"https://www.instagram.com/reel/{SHORTCODE.format(50)}/")
        post = reg.upsert_post(key, seen_at=NOW, selected=True).id
        reg.add_evidence(post, {"url": key.canonical_url, "title": "Broken", "summary": "x"},
                         bot_update_id="1", seen_at=NOW)
    pilot.run("--max-posts", "1")                           # Dan's own link goes first, fails
    pilot.clock.advance(hours=1)

    pilot.run("--max-posts", "1")

    assert done(pilot, 1) == [True]


# --- a repository that cannot be fetched -----------------------------------------------------

def _shortlisted(tmp_path, home, fails_at):
    cloud = Flaky()
    cloud.fails_at = fails_at
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved", report("saved", SAVED[:1]))
    return pilot, cloud


def _hourly(pilot, hours):
    for _ in range(hours):
        assert pilot.run() == 0
        pilot.clock.advance(hours=1)


@pytest.mark.parametrize("fails_at", ["/commits?", "/git/trees/", "/SKILL.md"])
def test_an_unfetchable_repository_is_asked_rarely_and_stays_visible(tmp_path, home, capsys,
                                                                     fails_at):
    pilot, cloud = _shortlisted(tmp_path, home, fails_at)

    _hourly(pilot, 24)
    first_day = len(cloud.asked)
    assert 2 <= first_day <= 6, cloud.asked
    _hourly(pilot, 48)
    assert len(cloud.asked) - first_day <= 3          # at most 24 h apart, and never given up
    assert len(cloud.asked) > first_day
    assert pilot.count("approval") == 0
    assert sum("could not be fetched" in m for m in pilot.messages()) == 1

    capsys.readouterr()
    assert itv_pilot.main(["status", "--data-dir", str(pilot.data)]) == 0
    [line] = [x for x in capsys.readouterr().out.splitlines() if "could not be fetched" in x]
    assert SKILL_NAME in line and "next try" in line

    cloud.fails_at = None
    _hourly(pilot, 25)
    assert pilot.count("approval") == 1
    capsys.readouterr()
    assert itv_pilot.main(["status", "--data-dir", str(pilot.data)]) == 0
    assert "could not be fetched" not in capsys.readouterr().out


def test_a_new_post_naming_it_tries_sooner_once(tmp_path, home):
    pilot, cloud = _shortlisted(tmp_path, home, "/commits?")
    _hourly(pilot, 2)
    assert len(cloud.asked) == 1

    add_report(pilot.drive, "backfill",
               report("backfill", [("Again", f"{SKILL_NAME} once more.")], first=40))
    with pilot.registry() as reg:
        [entity] = [r[0] for r in reg._conn.execute(
            "SELECT id FROM entity WHERE display_name = ?", (SKILL_NAME,))]
        assert not proposal.retry_due(reg, entity, NOW)
    pilot.clock.now = NOW.replace(minute=3)           # inside the first delay, quota still fresh
    config = json.loads((pilot.data / "drive.json").read_text())
    (pilot.data / "drive.json").write_text(
        json.dumps(config | {"backlog_until": "2030-01-01T00:00:00Z"}))

    assert pilot.run() == 0
    assert len(cloud.asked) == 2
    assert pilot.run() == 0
    assert len(cloud.asked) == 2
    assert REPO in cloud.asked[-1]


# --- the bot follows drive.json --------------------------------------------------------------

def test_the_running_bot_follows_drive_json(tmp_path, home, monkeypatch):
    pilot = Pilot(tmp_path, home)
    path = pilot.data / "drive.json"
    base = json.loads(path.read_text())
    ran = []

    def told(consumer):
        return sum("drive.json" in i["payload"]["text"]
                   for i in consumer.registry.intents(kind="telegram_send"))

    async def serve(consumer, bot, chat_id):
        reg = consumer.registry
        assert consumer.backlog_until is None

        path.write_text(json.dumps(base | {"backlog_until": "2030-01-01T02:00:00+02:00",
                                           "manual_link_gap_hours": 50}))
        consumer.refresh()
        assert consumer.backlog_until == "2030-01-01T00:00:00Z" and consumer.gap_hours == 50

        for broken in ('{"inbox_saved', "", json.dumps(base | {"surprise": 1})):
            path.write_text(broken)
            consumer.refresh()
            consumer.refresh()
        assert consumer.backlog_until == "2030-01-01T00:00:00Z" and consumer.gap_hours == 50
        assert told(consumer) == 1
        path.unlink()
        consumer.refresh()
        assert consumer.gap_hours == 50 and told(consumer) == 1

        path.write_text(json.dumps(base))
        consumer.refresh()
        assert consumer.backlog_until is None and consumer.gap_hours == 36
        pilot.clock.advance(minutes=1)
        path.write_text("{")
        consumer.refresh()
        assert told(consumer) == 2                  # a new episode after a good file
        ran.append(True)

    monkeypatch.setattr(itv_bot, "serve", serve)
    assert itv_pilot.main(["bot", "--data-dir", str(pilot.data),
                           "--secrets", str(pilot.secrets)]) == 0
    assert ran
