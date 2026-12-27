"""What kept the pilot from reaching a proposal: harness probes under cron's PATH, absent
harnesses, audits judged without them, entries that are no tool, and posts waiting unannounced.

Offline and synthetic.    python3 -m pytest tests/test_itv_pilot_stuck.py -v"""
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402
from itv import decisions, workflow_change  # noqa: E402
from itv import workflow_profile as wp  # noqa: E402
from itv.audit import latest_audit, rejudge_setup  # noqa: E402
from itv.pointers import extract  # noqa: E402
from itv.records import ParsedEntry  # noqa: E402
from test_approval import no_network  # noqa: E402,F401
from test_audit import (NOW, PROFILE, Web, entity, post_of, reg,  # noqa: E402,F401
                        repo_pages, repo_search, run)
from test_itv_pilot import Pilot, add_report, report  # noqa: E402
from test_workflow_change import home, tree  # noqa: E402,F401

README = "zed is a Claude Code skill that keeps one fact per note on Linux and macOS.\n"
ANSWER = {"summary_quotes": [README.strip()], "claim_quotes": [], "risk_quotes": [],
          "overlaps": [], "alternatives": []}


def with_codex(text, version):
    return text.replace("\n\n## OS / server",
                        f"\n| Codex | {version} | unknown | unknown | probe | 2026-12-15 |"
                        "\n\n## OS / server", 1)


def all_unprobed(text):
    for version in ("2.1.300", "1.5.2"):
        text = text.replace(f"| {version} |", "| unknown: missing |")
    return text


def web():
    return Web(repo_pages("zed", f"# zed\n{README}"), repo_search("zed"), {"zed": ANSWER})


def reasons(reg):
    return latest_audit(reg, entity(reg, "zed")["id"])["findings"]["verdict"]["reasons"]


# --- the probes ------------------------------------------------------------------------------

def test_a_harness_outside_crons_path_is_still_found(tmp_path, monkeypatch):
    binary = tmp_path / ".local/bin/claude"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", "/nonexistent")

    def answer(argv, **kwargs):
        assert argv[0] == str(binary)
        return subprocess.CompletedProcess(argv, 0, "2.1.358 (Claude Code)", "")

    assert wp.run_probe("claude", run=answer) == wp.Probe("ok", "2.1.358")
    assert wp.run_probe("codex", run=answer).status == "missing"


def test_an_approved_command_finds_programs_outside_crons_path(tmp_path, monkeypatch):
    binary = tmp_path / ".local/bin/synthprog"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\nexit 0\n")
    binary.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    itv_pilot.find_user_programs()
    itv_pilot.find_user_programs()
    assert os.environ["PATH"] == f"/usr/bin:/bin:{binary.parent}"      # after the system's own
    assert workflow_change.run_command(["synthprog"], tmp_path) == 0


# --- verdicts --------------------------------------------------------------------------------

def test_an_absent_harness_does_not_block_a_verdict(reg):
    post = post_of(reg, "zed")
    run(reg, post, web(), profile=with_codex(PROFILE, "unknown: missing"))
    assert not [r for r in reasons(reg) if "setup fact" in r]


def test_when_no_harness_is_found_the_probe_is_doubted(reg):
    post = post_of(reg, "zed")
    run(reg, post, web(), profile=all_unprobed(PROFILE))
    assert [r for r in reasons(reg) if r.startswith("setup fact unknown")]


def test_audits_judged_without_the_harnesses_are_judged_again_once(reg):
    broken = all_unprobed(with_codex(PROFILE, "unknown: missing"))
    post = post_of(reg, "zed")
    run(reg, post, web(), profile=broken)
    zed = entity(reg, "zed")["id"]
    before = latest_audit(reg, zed)
    assert before["disposition"] == "compare"

    assert rejudge_setup(reg, profile_text=broken, now=NOW) == 0     # still not known
    fixed = with_codex(PROFILE, "unknown: missing")
    later = NOW + timedelta(days=2)
    assert rejudge_setup(reg, profile_text=fixed, now=later) == 1

    after = latest_audit(reg, zed)
    assert after["disposition"] == "shortlist" and after["at"] == before["at"]
    assert not [f for f in after["profile_facts"] if f["state"] != "fresh" or f["key"] == "Codex"]
    assert "setup fact" not in after["uncertainty"]
    assert reg.get_post(post)["disposition"] == "shortlist"
    assert rejudge_setup(reg, profile_text=fixed, now=later) == 0
    calls = web()
    run(reg, post, calls, profile=fixed, now=later)
    assert calls.calls == 0


def test_a_tool_found_installed_is_not_shortlisted(reg):
    post = post_of(reg, "zed")
    run(reg, post, web(), profile=all_unprobed(PROFILE))
    fixed = PROFILE.replace("| Herdr | herdr-core |", "| zed | - |")
    assert rejudge_setup(reg, profile_text=fixed, now=NOW) == 1
    after = latest_audit(reg, entity(reg, "zed")["id"])
    assert after["disposition"] == "no_action" and reasons(reg) == ["already installed"]
    assert ("zed", "fresh") in {(f["key"], f["state"]) for f in after["profile_facts"]}
    assert "not installed" not in {f["value"] for f in after["profile_facts"]}
    assert reg.get_post(post)["disposition"] == "no_action"


def test_a_skipped_post_stays_skipped(reg):
    post = post_of(reg, "zed")
    run(reg, post, web(), profile=all_unprobed(PROFILE))
    reg.set_disposition(post, "no_action", "Dan skipped it")      # how the first skips were kept
    assert rejudge_setup(reg, profile_text=PROFILE, now=NOW) == 1
    assert decisions.of(reg, post) == "skip"


# --- names that are no tool ------------------------------------------------------------------

def test_hashtags_and_the_bare_word_prompt_are_not_tools():
    entry = ParsedEntry(url="https://www.instagram.com/p/T1/", ordinal=1, title="zed",
                        summary="Give zed this prompt. #vendorx #zed")
    names = [{"name": n, "type": "tool", "resolved": True} for n in ("zed", "vendorx")]
    names.append({"name": "prompt", "type": "prompt_rule", "resolved": False})
    found = extract(entry, complete=lambda p, s: {"pointers": names, "claims": []})
    assert [p.name for p in found.pointers] == ["zed"]


# --- posts left waiting ----------------------------------------------------------------------

SPENT = {"fetched_at": "2026-12-15T07:59:30Z",
         "claude": {"five_hour": {"pct": 80, "resets_at": "2026-12-15T11:00:00Z"},
                    "weekly": {"pct": 30, "resets_at": "2026-12-18T07:00:00Z",
                               "pace_delta": 12.0}}}
BACKLOG = [("One", "gamma-diff saves time."), ("Two", "delta-log saves time.")]


def waiting_pilot(tmp_path, home):
    """Two backlog posts held by the five-hour reserve."""
    pilot = Pilot(tmp_path, home, secrets=False, usage=SPENT,
                  backlog_until="2026-12-15T09:00:00Z")
    add_report(pilot.drive, "saved", report("saved", BACKLOG))
    return pilot


def told(pilot):
    return [m for m in pilot.messages() if "waiting" in m.lower()]


def test_waiting_posts_are_logged_each_pass_and_told_once_a_day(tmp_path, home, capsys):
    pilot = waiting_pilot(tmp_path, home)
    assert pilot.run() == 0
    assert "waiting: 2 post(s): 2 quota: five hour reserve" in capsys.readouterr().out
    assert told(pilot) == []            # a short wait for spare quota is normal
    for expected, step in ((1, timedelta(days=1)), (1, timedelta(hours=1)), (2, timedelta(days=1))):
        pilot.clock.now += step
        window = {"pct": 80, "resets_at": (pilot.clock.now + timedelta(hours=3)).isoformat()}
        pilot.usage = {"fetched_at": pilot.clock.now.isoformat(),
                       "claude": {**SPENT["claude"], "five_hour": window}}
        pilot.run()
        assert "waiting: 2 post(s)" in capsys.readouterr().out
        assert len(told(pilot)) == expected and "2 post(s)" in told(pilot)[0]


def test_a_cleared_reason_is_not_shown_as_none(tmp_path, home, capsys):
    pilot = waiting_pilot(tmp_path, home)
    pilot.run()
    ids = [row["id"] for row in pilot.rows("SELECT id FROM post")]
    capsys.readouterr()
    with pilot.registry() as reg:
        for post_id in ids:
            reg.set_state("pilot", f"waiting:{post_id}", None)
        itv_pilot.Pass(reg, pilot.data, secrets=None, drive_run=None, routes=None,
                       now=pilot.clock, usage=None, home=home, command_run=None, isolation=None,
                       probe=None, host=None).report_waiting()
    assert "waiting: 2 post(s): 2 the next pass" in capsys.readouterr().out


def test_a_decided_post_no_longer_waits(tmp_path, home, capsys):
    pilot = waiting_pilot(tmp_path, home)
    pilot.run()
    with pilot.registry() as reg:
        post = reg.find_post(decisions.parse(
            "https://www.instagram.com/reel/SynPilot01/ try")[0][0])
        decisions.record(reg, decisions.parse(
            "https://www.instagram.com/reel/SynPilot01/ try"), now=NOW)
    capsys.readouterr()
    pilot.run()
    assert "waiting: 1 post(s)" in capsys.readouterr().out
    with pilot.registry() as reg:
        assert reg.get_state("pilot", f"waiting:{post['id']}") is None
