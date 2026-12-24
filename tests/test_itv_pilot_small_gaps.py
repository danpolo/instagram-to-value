"""Three small pilot gaps (ITV-PILOT-SMALL-GAPS): a post without a usable model answer does not
block the pass, Dan's failed link is retried ahead of the backlog, and a setting that would
overflow date arithmetic is refused.

Offline and synthetic, with the doubles of the pilot's own tests.
    python3 -m pytest tests/test_itv_pilot_small_gaps.py -v"""
import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_bot  # noqa: E402
import itv_pilot  # noqa: E402

from itv import drive_intake as di  # noqa: E402
from itv.records import parse_post_url, utc_iso  # noqa: E402
from itv.routes import RouteDeferred  # noqa: E402
from test_approval import no_network  # noqa: E402,F401
from test_drive_intake import key_file, write_config  # noqa: E402,F401
from test_itv_pass_retry import done  # noqa: E402
from test_itv_pilot import (NOW, SHORTCODE, Cloud, Pilot, add_report,  # noqa: E402
                            report)
from test_workflow_change import home  # noqa: E402,F401


class Answers(Cloud):
    """Records every post read; `fails` maps a title to the reasons its routes give."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.read, self.fails = [], {}

    def complete(self, prompt, schema):
        if "\nPOST:\n" in prompt:
            title = json.loads(prompt[prompt.index("\nPOST:\n") + 7:])["title"]
            self.read.append(title)
            if title in self.fails:
                raise RouteDeferred(self.fails[title])
        return super().complete(prompt, schema)


NO_KEY = "missing_key:OPENROUTER_API_KEY"


def about(pilot, words):
    return [m for m in pilot.messages() if words in m]


# --- a post that gets no usable answer -------------------------------------------------------

@pytest.mark.parametrize("reasons", [
    {"gemini": "schema_mismatch", "openrouter": NO_KEY},
    {"gemini": "prompt_too_large", "openrouter": "prompt_too_large"},
    {"gemini": "cap:requests", "openrouter": "schema_mismatch"},
])
def test_twenty_unusable_posts_do_not_block_newer_ones(tmp_path, home, reasons):
    cloud = Answers()
    bad = [f"Odd {n}" for n in range(20)]
    cloud.fails = dict.fromkeys(bad, reasons)
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved",
               report("saved", [*((t, "x") for t in bad),
                                *((f"Fresh {n}", "gamma-diff.") for n in range(5))]))

    assert pilot.run("--max-posts", "24") == 0

    assert done(pilot, 21, 22, 23, 24, 25) == [True] * 4 + [False]     # all that fit the limit
    assert len(cloud.read) == 24
    [notice] = about(pilot, "usable answer")
    assert not about(pilot, "no model route")


@pytest.mark.parametrize("reasons", [
    {"gemini": "http_503", "openrouter": NO_KEY},
    {"gemini": "cap:requests", "openrouter": "cap:tokens"},
    {"gemini": "bad_response", "openrouter": NO_KEY},
    {},
])
def test_a_provider_or_quota_failure_still_ends_model_reads(tmp_path, home, reasons):
    cloud = Answers()
    cloud.fails = {"Stuck": reasons}
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved",
               report("saved", [("Stuck", "x"), ("Fresh", "gamma-diff.")]))

    assert pilot.run() == 0

    assert cloud.read == ["Stuck"] and done(pilot, 2) == [False]
    assert about(pilot, "no model route")


# --- Dan's own link --------------------------------------------------------------------------

def _backlogged(tmp_path, home, cloud, *mine, count=6):
    """A backlog of `count` posts and Dan's own links, which are both submitted and in a report
    (only a report gives a post anything to research)."""
    pilot = Pilot(tmp_path, home, cloud, secrets=False,
                  backlog_until=utc_iso(NOW + timedelta(seconds=30)))
    add_report(pilot.drive, "backfill",
               report("backfill", [(f"Old {n}", "gamma-diff.") for n in range(count)]))
    add_report(pilot.drive, "saved",
               report("saved", [(title, "x") for title in mine], first=50))
    with pilot.registry() as reg:
        for ordinal in range(50, 50 + len(mine)):
            key = parse_post_url(f"https://www.instagram.com/reel/{SHORTCODE.format(ordinal)}/")
            post = reg.upsert_post(key, seen_at=NOW, selected=True).id
            reg.add_evidence(post, {"url": key.canonical_url}, bot_update_id=str(ordinal),
                             seen_at=NOW)
    return pilot


def _pass(pilot, cloud, limit):
    cloud.read.clear()
    pilot.run("--max-posts", str(limit))
    pilot.clock.advance(seconds=10)         # the quota reading stays fresh
    return list(cloud.read)


def test_a_failed_link_is_retried_before_the_backlog(tmp_path, home):
    cloud = Answers()
    cloud.broken = {"Mine"}
    pilot = _backlogged(tmp_path, home, cloud, "Mine")
    assert _pass(pilot, cloud, 2)[0] == "Mine"
    cloud.broken = set()

    assert _pass(pilot, cloud, 2)[0] == "Mine"
    assert done(pilot, 50) == [True]


def test_a_link_without_a_route_is_retried_before_the_backlog(tmp_path, home):
    cloud = Answers()
    cloud.fails = {"Mine": {"gemini": "http_503"}}
    pilot = _backlogged(tmp_path, home, cloud, "Mine")
    assert _pass(pilot, cloud, 3) == ["Mine"]
    cloud.fails = {}

    assert _pass(pilot, cloud, 3)[0] == "Mine"


def test_failing_links_leave_room_for_other_posts(tmp_path, home):
    cloud = Answers()
    cloud.broken = {"Mine 1", "Mine 2", "Mine 3"}
    pilot = _backlogged(tmp_path, home, cloud, "Mine 1", "Mine 2", "Mine 3")
    assert sorted(_pass(pilot, cloud, 3)) == ["Mine 1", "Mine 2", "Mine 3"]

    second = _pass(pilot, cloud, 3)

    assert [t.split()[0] for t in second] == ["Mine", "Mine", "Old"]
    pilot.drive.add("saved", "doc-new", name="ITV saved 2026-12-16 06:00",   # past the cut-off
                    data=report("saved", [("New", "gamma-diff.")], first=60),
                    modified="2026-12-15T06:30:00.000Z")     # a post never tried still goes first
    assert _pass(pilot, cloud, 3)[0] == "New"
    for _ in range(6):
        _pass(pilot, cloud, 3)
    assert done(pilot, *range(1, 7)) == [True] * 6 and done(pilot, 60) == [True]


def test_a_link_that_keeps_ending_the_reads_does_not_stop_the_backlog(tmp_path, home):
    cloud = Answers()
    cloud.fails = {"Mine": {"gemini": "bad_response", "openrouter": NO_KEY}}
    pilot = _backlogged(tmp_path, home, cloud, "Mine")
    assert _pass(pilot, cloud, 4) == ["Mine"]
    assert _pass(pilot, cloud, 4) == ["Mine"]       # its retry comes first, and fails again

    for _ in range(2):                              # then it keeps a place, but is read last
        reads = _pass(pilot, cloud, 4)
        assert len(reads) == 4 and reads[-1] == "Mine"
    assert done(pilot, *range(1, 7)) == [True] * 6

    cloud.fails = {}
    _pass(pilot, cloud, 4)
    assert done(pilot, 50) == [True]


def test_without_a_backlog_all_failed_posts_take_turns(tmp_path, home):
    cloud = Answers()
    cloud.broken = {"Mine", "Old 0"}
    pilot = _backlogged(tmp_path, home, cloud, "Mine", count=1)

    seen = [_pass(pilot, cloud, 1) for _ in range(5)]

    assert seen == [["Mine"], ["Old 0"], ["Mine"], ["Old 0"], ["Mine"]]


# --- an absurd setting -----------------------------------------------------------------------

@pytest.mark.parametrize("key, value", [
    ("manual_link_gap_hours", 1e9), ("manual_link_gap_hours", 10 ** 30),
    ("manual_link_gap_hours", float("inf")), ("silence_hours", 1e12),
    ("silence_hours", float("inf")), ("backlog_until", "0001-01-01T00:00:00+02:00"),
    ("backlog_until", "9999-12-31T23:00:00-02:00"),
])
def test_a_setting_that_overflows_is_refused(tmp_path, key_file, key, value):
    with pytest.raises(ValueError, match=f"drive config: {key} "):
        di.load_config(write_config(tmp_path, key_file, **{key: value}))


def test_a_year_of_hours_is_still_accepted(tmp_path, key_file):
    config = di.load_config(write_config(tmp_path, key_file, silence_hours=8760,
                                         manual_link_gap_hours=8760))
    assert config.manual_link_gap_hours == 8760


def test_the_running_bot_keeps_its_settings_through_an_absurd_one(tmp_path, home, monkeypatch):
    pilot = Pilot(tmp_path, home)
    path = pilot.data / "drive.json"
    base = json.loads(path.read_text())
    ran = []

    async def serve(consumer, bot, chat_id):
        for _ in range(2):
            path.write_text(json.dumps(base | {"manual_link_gap_hours": 1e9}))
            consumer.refresh()
        assert consumer.gap_hours == 36
        told = [i for i in consumer.registry.intents(kind="telegram_send")
                if "drive.json" in i["payload"]["text"]]
        assert len(told) == 1
        ran.append(True)

    monkeypatch.setattr(itv_bot, "serve", serve)
    assert itv_pilot.main(["bot", "--data-dir", str(pilot.data),
                           "--secrets", str(pilot.secrets)]) == 0
    assert ran
