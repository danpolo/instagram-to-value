"""Posts held for want of quota are told to Dan, and `check` lists what is missing before the pilot
starts (ITV-SILENT-HOLDS).

Offline and synthetic, with the doubles of the pilot's own tests.
    python3 -m pytest tests/test_itv_silent_holds.py -v"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402

from itv.routes import Response, TransportError  # noqa: E402
from quota_router import fetch_usage  # noqa: E402
from test_approval import no_network  # noqa: E402,F401
from test_audit import repo_pages, repo_search, GOOD  # noqa: E402
from test_drive_intake import FOLDERS  # noqa: E402
from test_itv_pilot import (API_KEY, BOT_TOKEN, CHAT, FRESH, NOW, Cloud, Pilot,  # noqa: E402
                            add_report, report)
from test_workflow_change import home, tree  # noqa: E402,F401

SPENT = {**FRESH, "claude": {**FRESH["claude"],
                             "weekly": {**FRESH["claude"]["weekly"], "pct": 100}}}
BEHIND = {**FRESH, "claude": {**FRESH["claude"],
                              "weekly": {**FRESH["claude"]["weekly"], "pace_delta": -20.0}}}
CUTOFF = "2026-12-15T09:00:00Z"
ONE = [("Held", "gamma-diff saves time.")]


def held(pilot):
    return [m for m in pilot.messages() if "quota" in m.lower()]


def new_post(tmp_path, home, usage, **kw):
    pilot = Pilot(tmp_path, home, secrets=False, usage=usage, **kw)
    add_report(pilot.drive, "saved", report("saved", ONE))
    return pilot


def episode(pilot):
    with pilot.registry() as reg:
        return reg.get_state("pilot", "failing:quota")


# --- held posts are told ---------------------------------------------------------------------

def _raises():
    raise OSError("synthetic")


@pytest.mark.parametrize("usage", [None, _raises, {}, SPENT],
                         ids=["no answer", "raises", "no quota in it", "week used up"])
def test_a_held_post_is_told_once_a_day_and_fails_the_pass(tmp_path, home, monkeypatch, usage):
    pilot = new_post(tmp_path, home, usage)
    if usage is _raises:
        real = itv_pilot.main
        monkeypatch.setattr(itv_pilot, "main",
                            lambda argv, **kw: real(argv, **{**kw, "usage": _raises}))

    assert pilot.run() == 1
    [notice] = held(pilot)
    assert "1 " in notice and "status" in notice
    pilot.clock.advance(hours=1)
    assert pilot.run() == 1
    assert held(pilot) == [notice] and pilot.cloud.calls == 0

    pilot.clock.advance(hours=24)
    assert pilot.run() == 1
    assert len(held(pilot)) == 2


def test_recovery_clears_the_episode(tmp_path, home):
    pilot = new_post(tmp_path, home, None)
    assert pilot.run() == 1 and episode(pilot)

    pilot.usage = FRESH
    assert pilot.run() == 0
    assert not episode(pilot) and all(pilot.posts().values())

    pilot.clock.advance(hours=24)
    pilot.usage = None
    assert pilot.run() == 0                      # nothing is waiting any more
    add_report(pilot.drive, "saved", report("saved", [("Later", "delta-log.")], first=2),
               doc_id="doc-later")
    assert pilot.run() == 1
    assert len(held(pilot)) == 2


def test_an_outage_that_comes_back_the_same_day_is_not_told_again(tmp_path, home):
    pilot = new_post(tmp_path, home, None)
    assert pilot.run() == 1
    pilot.usage = FRESH
    assert pilot.run() == 0
    add_report(pilot.drive, "saved", report("saved", [("Later", "delta-log.")], first=2),
               doc_id="doc-later")
    pilot.usage = None

    assert pilot.run() == 1

    assert len(held(pilot)) == 1


def test_a_pick_that_is_held_is_told(tmp_path, home):
    names = [f"pick-tool-{n}" for n in range(6)]
    cloud = Cloud(names=names)
    for name in names:
        cloud.pages |= repo_pages(name, GOOD.replace("zed", name))
        cloud.searches |= repo_search(name)
    pilot = Pilot(tmp_path, home, cloud, secrets=False)
    add_report(pilot.drive, "saved", report("saved", [("List", " and ".join(names) + ".")]))
    assert pilot.run() == 0
    pilot.bot(("pick-tool-5", "Pick what else"))
    pilot.usage = None

    assert pilot.run() == 1

    assert len(held(pilot)) == 1


# --- controls --------------------------------------------------------------------------------

@pytest.mark.parametrize("usage", [BEHIND, SPENT, None], ids=["behind pace", "used up", "none"])
def test_held_backlog_stays_silent(tmp_path, home, usage):
    pilot = Pilot(tmp_path, home, secrets=False, usage=usage, backlog_until=CUTOFF)
    add_report(pilot.drive, "backfill", report("backfill", ONE))

    assert pilot.run() == 0

    assert pilot.messages() == [] and pilot.cloud.calls == 0 and not episode(pilot)


@pytest.mark.parametrize("usage", [None, {}])
def test_an_empty_queue_says_nothing(tmp_path, home, usage):
    pilot = Pilot(tmp_path, home, secrets=False, usage=usage)

    assert pilot.run() == 0

    assert pilot.messages() == []


# --- check -----------------------------------------------------------------------------------

class Search:
    """SearXNG as `check` sees it."""

    def __init__(self, status=200, body=b'{"results": [{"url": "https://example.org"}]}',
                 error=None):
        self.status, self.body, self.error, self.asked = status, body, error, []

    def __call__(self, method, url, headers, body, ip, timeout, max_bytes):
        self.asked.append((method, url))
        if self.error:
            raise TransportError(self.error)
        return Response(self.status, {}, self.body)


class Setup:
    def __init__(self, root):
        self.root, self.data = root, root / "data"
        self.secrets, self.account = root / "secrets.env", root / "sa.json"
        self.usage, self.search = FRESH, Search()

    def drive(self, **over):
        self.data.mkdir(parents=True, exist_ok=True)
        config = {f"inbox_{stream}_folder_id": folder for stream, folder in FOLDERS.items()}
        config |= {"service_account_file": str(self.account), "backlog_until": CUTOFF, **over}
        (self.data / "drive.json").write_text(
            json.dumps({k: v for k, v in config.items() if v is not None}))

    def keys(self, **values):
        self.secrets.write_text("".join(f"{k}={v}\n" for k, v in values.items()))

    def ready(self):
        self.drive()
        self.account.write_text('{"private_key": "CANARY-SA-KEY"}')
        self.keys(TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_ALLOWED_CHAT_ID=CHAT,
                  GEMINI_API_KEY=API_KEY)
        return self

    def check(self, capsys):
        capsys.readouterr()
        code = itv_pilot.main(
            ["check", "--data-dir", str(self.data), "--secrets", str(self.secrets)],
            usage=self.usage if callable(self.usage) else lambda: self.usage,
            transport=self.search, now=lambda: NOW)
        out, err = capsys.readouterr()
        for secret in (BOT_TOKEN, API_KEY, str(CHAT), "CANARY", *FOLDERS.values()):
            assert secret not in out + err
        found = dict(line.split(": ", 1) for line in out.splitlines() if ": " in line)
        return code, {k.strip(): v for k, v in found.items()}, out


def missing(found):
    return {name for name, state in found.items() if state.startswith("MISSING")}


def test_check_on_an_untouched_host_names_everything_and_writes_nothing(tmp_path, capsys):
    setup = Setup(tmp_path)
    setup.usage, setup.search = None, Search(error="connection_error")

    code, found, _ = setup.check(capsys)

    assert code == 1
    assert {"drive.json", "service account file", "TELEGRAM_BOT_TOKEN",
            "TELEGRAM_ALLOWED_CHAT_ID", "model key", "QuotaPulse usage",
            "search"} <= missing(found)
    assert list(tmp_path.iterdir()) == []


def test_check_on_a_ready_host_passes_and_changes_nothing(tmp_path, capsys):
    setup = Setup(tmp_path).ready()
    before = tree(tmp_path)

    code, found, out = setup.check(capsys)

    assert code == 0 and not missing(found), out
    assert tree(tmp_path) == before
    assert found["TELEGRAM_ALLOWED_USER_ID"].startswith("not set")
    assert found["TAVILY_API_KEY"].startswith("not set")
    [(method, url)] = setup.search.asked
    assert method == "GET" and url.startswith("http://127.0.0.1:8888/search?") \
        and "format=json" in url


def test_check_names_every_key_of_the_setup_table(tmp_path, capsys):
    docs = (Path(__file__).resolve().parents[1] / "docs" / "itv-pilot.md").read_text("utf-8")
    table = docs[docs.index("### 3. Keys"):docs.index("### 4. ")]
    names = re.findall(r"`([A-Z][A-Z0-9_]+)`",
                       "".join(row.split("|")[1] for row in table.splitlines()
                               if row.startswith("| `")))
    assert len(names) == 6

    _, found, _ = Setup(tmp_path).check(capsys)

    assert set(names) <= set(found)
    assert "itv_pilot.py check" in docs


def test_check_wants_a_backlog_cutoff_only_with_a_bot(tmp_path, capsys):
    setup = Setup(tmp_path).ready()
    setup.drive(backlog_until=None)
    code, found, _ = setup.check(capsys)
    assert code == 1 and missing(found) == {"backlog_until"}

    setup.keys(GEMINI_API_KEY=API_KEY)
    _, found, _ = setup.check(capsys)
    assert "backlog_until" not in missing(found)


@pytest.mark.parametrize("break_it, name", [
    (lambda s: (s.data / "drive.json").write_text("{CANARY"), "drive.json"),
    (lambda s: s.drive(inbox_saved_folder_id="REPLACE_WITH_SAVED_FOLDER_ID"), "drive.json"),
    (lambda s: s.account.unlink(), "service account file"),
    (lambda s: s.keys(TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_ALLOWED_CHAT_ID=CHAT), "model key"),
    (lambda s: setattr(s, "usage", None), "QuotaPulse usage"),
    (lambda s: setattr(s, "usage", _raises), "QuotaPulse usage"),
    (lambda s: setattr(s, "usage", SPENT), "QuotaPulse usage"),
    (lambda s: setattr(s, "search", Search(status=403, body=b"<html>")), "search"),
    (lambda s: setattr(s, "search", Search(body=b"<html>")), "search"),
    (lambda s: setattr(s, "search", Search(
        body=b'{"results": [], "unresponsive_engines": [["x", "y"]]}')), "search"),
    (lambda s: s.secrets.write_bytes(b"\xff\xfeCANARY"), "secrets file"),
], ids=["bad drive.json", "example ids", "no account file", "no model key", "no usage", "usage raises",
        "no quota", "json off", "not json", "engines down", "bad secrets"])
def test_check_reports_each_gap(tmp_path, capsys, break_it, name):
    setup = Setup(tmp_path).ready()
    break_it(setup)

    code, found, _ = setup.check(capsys)

    assert code == 1 and name in missing(found)


def test_a_malformed_bridge_token_is_not_printed(tmp_path, capsys):
    setup = Setup(tmp_path).ready()
    token = tmp_path / "bridge_token"
    token.write_text("CANARY-BRIDGE\nsecond-line")      # refused as a header, before any connection
    setup.usage = lambda: fetch_usage("http://127.0.0.1:9/usage", token)

    code, found, _ = setup.check(capsys)

    assert code == 1 and missing(found) == {"QuotaPulse usage"}


def test_a_tavily_key_stands_in_for_searxng(tmp_path, capsys):
    setup = Setup(tmp_path).ready()
    setup.search = Search(error="connection_error")
    setup.keys(TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_ALLOWED_CHAT_ID=CHAT,
               OPENROUTER_API_KEY=API_KEY, TAVILY_API_KEY=API_KEY)

    code, found, out = setup.check(capsys)

    assert code == 0 and not missing(found), out
