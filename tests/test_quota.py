"""Quota adapter tests on recorded /usage fixtures only: no network, no QuotaPulse, no agent.
    python3 -m pytest tests/test_quota.py -v"""
import json
from pathlib import Path

import pytest

from itv.quota import MANUAL, WATCH, Job, ReserveConfig, schedule, telemetry_state
from quota_router import pick_quota

_FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "usage_states.json").read_text())
NOW = _FIXTURE["now"]
STATES = _FIXTURE["states"]

# DATA-001 "Deterministic selection examples" (QuotaPulse sign:
# positive pace_delta = headroom, so the largest wins).
EXPECTED_PICK = {
    "headroom": "claude",
    "claude_five_hour_spent": "codex",
    "claude_five_hour_already_reset": "claude",
    "claude_week_used_up": "agy-gemini",
    "all_pace_unknown": None,
}


def _jobs():
    return [Job("w1", WATCH), Job("m1", MANUAL), Job("w2", WATCH), Job("m2", MANUAL)]


@pytest.mark.parametrize("name,expected", EXPECTED_PICK.items())
def test_selection_matches_quotapulse(name, expected):
    assert pick_quota(STATES[name], NOW) == expected
    plan = schedule([Job("m", MANUAL)], STATES[name], NOW)
    if expected is None:
        assert [d.reason for d in plan.deferred] == ["no_quota"]
    else:
        assert [d.quota for d in plan.run] == [expected]


def test_unreachable_bridge_defers_everything():
    plan = schedule(_jobs(), None, NOW)
    assert not plan.run
    assert {d.reason for d in plan.deferred} == {"no_quota"}


def test_healthy_state_runs_manual_before_watch():
    plan = schedule(_jobs(), STATES["headroom"], NOW)
    assert [d.job.id for d in plan.run] == ["m1", "m2", "w1", "w2"]
    assert not plan.deferred


@pytest.mark.parametrize("name,reason", [
    ("low_weekly_headroom", "protected_reserve"),
    ("behind_pace", "behind_pace"),
    ("busy_five_hour", "five_hour_reserve"),
    ("stale_flagged", "telemetry_stale"),
    ("stale_antigravity_dump", "telemetry_stale"),
    ("stale_old_fetch", "telemetry_stale"),
])
def test_background_deferred_manual_still_runs(name, reason):
    plan = schedule(_jobs(), STATES[name], NOW)
    assert [d.job.id for d in plan.run] == ["m1", "m2"]
    assert [d.job.id for d in plan.deferred] == ["w1", "w2"]
    assert {d.reason for d in plan.deferred} == {reason}


def test_manual_never_deferred_behind_watch_in_any_state():
    for name, usage in STATES.items():
        if pick_quota(usage, NOW) is None:
            continue
        plan = schedule(_jobs(), usage, NOW)
        assert {d.job.id for d in plan.run} >= {"m1", "m2"}, name
        ranks = [d.job.kind == MANUAL for d in plan.run]
        assert ranks == sorted(ranks, reverse=True), name


def test_unavailable_telemetry_defers_background():
    usage = dict(STATES["headroom"], claude=None, codex=None)
    assert telemetry_state(usage, NOW, "claude") == "unavailable"
    assert telemetry_state(None, NOW, "claude") == "unavailable"


def test_missing_fetched_at_is_stale():
    usage = {k: v for k, v in STATES["headroom"].items() if k != "fetched_at"}
    assert telemetry_state(usage, NOW, "claude") == "stale"
    plan = schedule([Job("w", WATCH), Job("m", MANUAL)], usage, NOW)
    assert [d.job.id for d in plan.run] == ["m"]
    assert [d.reason for d in plan.deferred] == ["telemetry_stale"]


def test_thresholds_are_configurable():
    loose = ReserveConfig(min_weekly_headroom_pct=10)
    assert [d.job.id for d in schedule([Job("w", WATCH)], STATES["low_weekly_headroom"], NOW, loose).run] == ["w"]
    strict = ReserveConfig(max_telemetry_age_s=10)
    assert not schedule([Job("w", WATCH)], STATES["headroom"], NOW, strict).run
    assert ReserveConfig().min_pace_delta == 0.0


def test_quota_router_unchanged_sign_contract():
    # The adapter consumes the pick; a larger positive pace_delta must win.
    usage = json.loads(json.dumps(STATES["headroom"]))
    usage["codex"]["weekly"]["pace_delta"] = 50.0
    assert pick_quota(usage, NOW) == "codex"
    assert schedule([Job("m", MANUAL)], usage, NOW).run[0].quota == "codex"
