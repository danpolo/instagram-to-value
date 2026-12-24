"""A trial of a change limited to some harnesses counts sessions from those only, however they
arrive (PLAN rev 7 § Trial window and check-in; AC-4, AC-7).

The skill is narrowed by the real "change the plan" rule; every session here is invented.
    python3 -m pytest tests/test_itv_trial_harness_scope.py -v"""
import importlib.util
import json
from pathlib import Path

import pytest

from itv import passive_trial, proposal, session_records
from itv.records import utc_iso
from test_approval import no_network  # noqa: F401
from test_itv_session_records import ALL, Logs, open_pass
from test_passive_trial import Trials
from test_workflow_change import home  # noqa: F401

LIMITED = [("only Claude Code", {"claude"}), ("not for Claude", {"codex", "agy"}),
           ("codex only", {"codex"}), ("agy only", {"agy"})]


@pytest.fixture
def world(tmp_path, home):  # noqa: F811
    world = Trials(tmp_path, home)
    yield world
    world.registry.close()


def begin(world, note=None):
    """A trial of a new skill, four sessions long (its plan's count), narrowed by `note`."""
    plan = world.skill()
    if note:
        plan = proposal.revise_plan(plan, note, 1, home=world.home)
    world.begin(plan=plan)
    return plan


@pytest.mark.parametrize("note, kept", LIMITED)
def test_an_observed_session_of_an_excluded_harness_is_not_counted(world, note, kept):
    begin(world, note)
    found = {harness: world.session(harness=harness).comparable for harness in ALL}
    assert found == {harness: harness in kept for harness in ALL}
    assert (world.status().observed, world.status().unknown) == (len(kept), 0)


def test_excluded_harnesses_never_bring_the_check_in(world):
    begin(world, "only Claude Code")
    for harness in ("codex", "agy", "codex", "agy"):
        world.session(harness=harness)
    assert (world.status().observed, world.status().state) == (0, passive_trial.OBSERVING)
    assert world.checkins() == []

    for _ in range(4):
        world.session()
    assert (world.status().observed, world.status().state) == (4, passive_trial.AWAITING)


def test_the_observe_command_counts_the_included_harness_only(world, tmp_path, capsys):
    script = Path(__file__).resolve().parents[1] / "scripts" / "itv_pilot.py"
    spec = importlib.util.spec_from_file_location("itv_pilot_scope", script)
    pilot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)
    begin(world, "only Claude Code")
    sessions = tmp_path / "sessions.json"
    sessions.write_text(json.dumps([
        {"session_id": f"by-hand-{harness}", "harness": harness, "origin": "interactive",
         "turns": 3, "started_at": utc_iso(world.clock())} for harness in ALL]))

    pilot.observe(world.registry, [sessions])

    assert world.status().observed == 1
    assert "1/4 comparable" in capsys.readouterr().out


@pytest.mark.parametrize("note, kept", LIMITED)
def test_collected_and_observed_sessions_follow_one_rule(world, tmp_path, note, kept):
    plan = begin(world, note)
    logs = Logs(tmp_path / "logs")
    at = world.clock()
    logs.claude(1, at)
    logs.codex(2, at)
    logs.agy(3, at)

    assert open_pass(world, logs)[world.trial_id].observed == len(kept)
    for harness in ALL:
        world.session(f"by-hand-{harness}", harness=harness)

    assert world.status().observed == 2 * len(kept)
    assert passive_trial.covers(plan) == kept
    assert session_records.covers is passive_trial.covers


# --- controls ----------------------------------------------------------------------------------

def test_an_unlimited_skill_counts_every_harness(world):
    begin(world)
    harnesses = (*ALL, "claude")
    assert [world.session(harness=harness).comparable for harness in harnesses] == [True] * 4
    assert (world.status().observed, world.status().state) == (4, passive_trial.AWAITING)


@pytest.mark.parametrize("signal", ["startup_failure", "breakage", "scope_violation"])
def test_only_an_included_harness_can_stop_a_limited_trial(world, signal):
    begin(world, "only Claude Code")
    for harness in ("codex", "agy"):
        world.session(harness=harness, **{signal: "it broke"})
    assert world.status().state == passive_trial.OBSERVING

    world.session(**{signal: "it broke"})
    assert world.status().state == passive_trial.STOP_REQUESTED
