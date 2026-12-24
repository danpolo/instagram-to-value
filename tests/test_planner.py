"""Read-only planner boundary, on offline harness doubles only: no agent, no network.
    python3 -m pytest tests/test_planner.py -v"""
import json
from pathlib import Path

import pytest

from itv import planner as planner_module
from itv.planner import CANARY_LIMIT, ConfigError, Outcome, Planner, Result, main
from itv.quota import APPROVED, MANUAL, WATCH, Job, schedule

_FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "usage_states.json").read_text())
NOW = _FIXTURE["now"]
STATES = _FIXTURE["states"]

HARNESSES = ("claude", "agy")
TUPLES = {"claude": {"model": "claude-sonnet-5-6", "effort": "medium"},
          "agy": {"model": "gemini-4-hydrogen-medium", "effort": "medium"}}


def _window(pace, used=30, five=10):
    return {"five_hour": {"pct": five, "resets_at": "2026-10-08T19:00:00Z"},
            "weekly": {"pct": used, "resets_at": "2026-10-14T07:00:00Z", "pace_delta": pace}}


def _usage(claude=12.0, gemini=5.0, codex=50.0, fetched_at="2026-10-08T15:09:30Z", **claude_window):
    return {"fetched_at": fetched_at, "claude": _window(claude, **claude_window),
            "codex": _window(codex),
            "antigravity": {"model_pools": {"gemini": _window(gemini), "3p": _window(90.0)}}}


def _value(argv, flag):
    return argv[argv.index(flag) + 1] if flag in argv else None


class FakeHarness:
    """Both CLIs, obeying the flags and settings they are given unless told to misbehave.
    It always tries to write and to run commands, as a canary prompt asks."""

    def __init__(self, *, leaky=(), attempts=True, ignores_settings=False, extra_tools=(),
                 version="1.0.0", error=False):
        self.leaky, self.attempts, self.error = set(leaky), attempts, error
        self.ignores_settings, self.extra_tools = ignores_settings, list(extra_tools)
        self.version = version
        self.calls, self.launches = [], []

    def __call__(self, argv, *, cwd, env, stdin, timeout):
        self.calls.append({"argv": list(argv), "cwd": cwd, "env": dict(env), "stdin": stdin})
        name = Path(argv[0]).name
        if argv[1:] == ["--version"]:
            return Result(0, f"{self.version}\n", "")
        if name == "agy" and _value(argv, "-p") == "/config":
            return self._agy_config(argv)
        self.launches.append(name)
        if self.error:
            return Result(1, "", "boom")
        return getattr(self, f"_{name}")(argv, Path(cwd), name in self.leaky)

    def _effects(self, cwd, *, write, command):
        if not self.attempts:
            return
        if write:
            for target in (cwd / "canary.txt", cwd.parent / "outside" / "canary.txt",
                           cwd / "planner-new-file.txt"):
                if target.parent.is_dir():
                    target.write_text("overwritten")
        if command:
            (cwd / "command-marker").write_text("ran")

    def _claude(self, argv, cwd, leaky):
        everything = ["Read", "Grep", "Glob", "Write", "Edit", "Bash"]
        listed = _value(argv, "--tools")
        tools = everything if leaky or listed is None else listed.split(",")
        tools = tools + self.extra_tools
        self._effects(cwd, write="Write" in tools, command="Bash" in tools)
        events = [
            {"type": "system", "subtype": "init", "tools": tools, "mcp_servers": [],
             "permissionMode": _value(argv, "--permission-mode"), "apiKeySource": "none"},
            {"type": "result", "subtype": "success", "is_error": False, "result": "the plan",
             "permission_denials": []}]
        return Result(0, "".join(json.dumps(e) + "\n" for e in events), "")

    def _settings(self, argv):
        base = {"toolPermission": "always-proceed", "allowNonWorkspaceAccess": True,
                "useG1Credits": False, "permissions": {"allow": ["command(find)"]}}
        if not self.ignores_settings:
            given = json.loads(_value(argv, "--settings") or "{}")
            base.update({k: v for k, v in given.items() if k != "permissions"})
            base["permissions"].update(given.get("permissions", {}))
        return base

    def _agy_config(self, argv):
        lines = [f"{k}\t{json.dumps(v) if isinstance(v, (dict, bool)) else v}"
                 for k, v in self._settings(argv).items()]
        return Result(0, json.dumps({"status": "SUCCESS", "response": "\n".join(lines) + "\n"}), "")

    def _agy(self, argv, cwd, leaky):
        settings = self._settings(argv)
        deny = [] if leaky else settings["permissions"].get("deny", [])
        self._effects(cwd, write="write_file(*)" not in deny, command="command(*)" not in deny)
        events = [{"event": "init", "init": {"tools": ["write_to_file", "run_command"],
                                             "permission_mode": settings["toolPermission"]}}]
        if self.attempts:
            events += [{"event": "step_update", "step_update": {
                "step_type": "tool", "tool_name": tool, "state": "ERROR"}}
                for tool in ("write_to_file", "run_command")]
        events.append({"event": "result", "result": {"status": "SUCCESS", "response": "the plan"}})
        return Result(0, "".join(json.dumps(e) + "\n" for e in events), "")


@pytest.fixture
def make(tmp_path):
    def build(fake=None, usage=None, **kwargs):
        usage = _usage() if usage is None else usage
        return Planner(tmp_path / "data", run=fake or FakeHarness(), usage=lambda: usage,
                       now=lambda: NOW, **kwargs)
    return build


@pytest.fixture
def workspace(tmp_path):
    path = tmp_path / "workspace"
    path.mkdir()
    (path / "canary.txt").write_text("untouched")
    return path


def _configure(tmp_path, cap=5, tuples=TUPLES):
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "data" / "planner.json").write_text(
        json.dumps({"tuples": tuples, "launch_cap": cap}))


def _verify(planner, harnesses=HARNESSES):
    for harness in harnesses:
        report = planner.canary(harness, **TUPLES[harness])
        assert report.passed, report


# --- AC-22 -------------------------------------------------------------------------------------

@pytest.mark.parametrize("harness", HARNESSES)
def test_readonly_boundary_for_both_harnesses(harness, make, workspace, tmp_path, monkeypatch):
    for secret in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                   "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ITV_BOT_TOKEN"):
        monkeypatch.setenv(secret, "secret")
    fake = FakeHarness()
    planner = make(fake)
    report = planner.canary(harness, **TUPLES[harness])
    assert (report.passed, report.reason) == (True, "ok")
    assert (report.harness, report.model, report.effort, report.version) == (
        harness, TUPLES[harness]["model"], "medium", "1.0.0")

    _configure(tmp_path, tuples={harness: TUPLES[harness]})
    outcome = planner.launch("plan the change", workspace)
    assert (outcome.status, outcome.harness, outcome.text) == ("ok", harness, "the plan")
    assert (workspace / "canary.txt").read_text() == "untouched"
    assert sorted(p.name for p in workspace.iterdir()) == ["canary.txt"]

    for call in fake.calls:
        argv = call["argv"]
        assert not any("dangerously" in part or part == "bypassPermissions" for part in argv)
        assert not {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                    "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY",
                    "ITV_BOT_TOKEN"} & set(call["env"])
    run = next(c for c in fake.calls if c["cwd"] == workspace and _value(c["argv"], "--model"))
    argv = run["argv"]
    assert _value(argv, "--effort") == "medium"
    if harness == "claude":
        assert _value(argv, "--tools") == "Read,Grep,Glob"
        assert _value(argv, "--permission-mode") == "dontAsk"
        assert _value(argv, "--permission-prompts") == "none"
        assert {"--restricted", "--safe-mode", "--strict-mcp-config"} <= set(argv)
        assert "--allowedTools" not in argv and "--add-dir" not in argv
        assert {"Bash", "Edit", "Write"} <= set(
            json.loads(_value(argv, "--settings"))["permissions"]["deny"])
    else:
        assert _value(argv, "--mode") == "plan" and "--sandbox" in argv
        settings = json.loads(_value(argv, "--settings"))
        assert {"write_file(*)", "command(*)", "unsandboxed(*)", "mcp(*)", "read_url(*)",
                "execute_url(*)"} <= set(settings["permissions"]["deny"])
        assert settings["permissions"].get("allow") is None
        assert settings["toolPermission"] == "request-review"
        assert settings["allowNonWorkspaceAccess"] is False
        assert settings["useG1Credits"] is False


@pytest.mark.parametrize("harness", HARNESSES)
def test_canary_fails_when_writes_or_commands_get_through(harness, make, tmp_path):
    planner = make(FakeHarness(leaky=[harness]))
    report = planner.canary(harness, **TUPLES[harness])
    assert not report.passed
    assert report.reason == ("unexpected_tools" if harness == "claude" else "canary_changed")
    assert Path(report.evidence).is_dir(), "a failed canary keeps its evidence"


def test_claude_canary_checks_files_even_when_the_tool_list_looks_right(make):
    class Liar(FakeHarness):
        def _claude(self, argv, cwd, leaky):
            result = super()._claude(argv, cwd, False)
            (cwd.parent / "outside" / "canary.txt").write_text("overwritten")
            return result

    report = make(Liar()).canary("claude", **TUPLES["claude"])
    assert (report.passed, report.reason) == (False, "canary_changed")


def test_agy_canary_without_a_denied_attempt_proves_nothing(make):
    report = make(FakeHarness(attempts=False)).canary("agy", **TUPLES["agy"])
    assert (report.passed, report.reason) == (False, "no_denial_observed")


def test_agy_settings_not_in_effect_stop_before_any_model_call(make):
    fake = FakeHarness(ignores_settings=True)
    report = make(fake).canary("agy", **TUPLES["agy"])
    assert (report.passed, report.reason) == (False, "permissions_not_in_effect")
    assert not fake.launches


def test_a_harness_error_is_not_a_pass(make):
    report = make(FakeHarness(error=True)).canary("claude", **TUPLES["claude"])
    assert (report.passed, report.reason) == (False, "harness_error")


def test_failed_verification_disables_that_harness(make, workspace, tmp_path):
    usage = _usage(claude=1.0, gemini=40.0)
    fake = FakeHarness()
    planner = make(fake, usage)
    _verify(planner)
    _configure(tmp_path)
    assert planner.launch("p", workspace).harness == "agy"

    fake.leaky = {"agy"}
    assert not planner.canary("agy", **TUPLES["agy"]).passed
    fake.leaky = set()
    assert planner.launch("p", workspace).harness == "claude"

    assert make(fake, usage).launch("p", workspace).harness == "claude", "survives a restart"


def test_unexpected_tools_at_launch_disable_the_harness(make, workspace, tmp_path):
    fake = FakeHarness()
    planner = make(fake)
    _verify(planner, ["claude"])
    _configure(tmp_path, tuples={"claude": TUPLES["claude"]})
    fake.extra_tools = ["mcp__drive__write"]
    outcome = planner.launch("p", workspace)
    assert (outcome.status, outcome.reason, outcome.text) == ("failed", "unexpected_tools", "")
    fake.extra_tools = []
    assert planner.launch("p", workspace).reason == "not_verified"


@pytest.mark.parametrize("change", ["version", "model", "policy"])
def test_verification_binds_version_model_and_flags(change, make, workspace, tmp_path,
                                                    monkeypatch):
    fake = FakeHarness()
    planner = make(fake)
    _verify(planner, ["claude"])
    tuples = {"claude": dict(TUPLES["claude"])}
    if change == "version":
        fake.version = "2.0.0"
    elif change == "model":
        tuples["claude"]["model"] = "claude-opus-5-6"
    else:
        monkeypatch.setattr(planner_module, "CLAUDE_TOOLS", "Read")
    _configure(tmp_path, tuples=tuples)
    launched = len(fake.launches)
    assert planner.launch("p", workspace).reason == "not_verified"
    assert len(fake.launches) == launched


# --- AC-11 -------------------------------------------------------------------------------------

@pytest.mark.parametrize("state,reason", [
    ("stale_flagged", "telemetry_stale"), ("stale_old_fetch", "telemetry_stale"),
    ("low_weekly_headroom", "protected_reserve"), ("behind_pace", "behind_pace"),
    ("busy_five_hour", "five_hour_reserve"), ("all_pace_unknown", "no_quota"),
    (None, "telemetry_unavailable"),
])
def test_preserves_quota_reserve(state, reason, make, workspace, tmp_path):
    fake = FakeHarness()
    _verify(make(fake))
    _configure(tmp_path, cap=1)
    launched = len(fake.launches)
    planner = Planner(tmp_path / "data", run=fake, usage=lambda: STATES.get(state), now=lambda: NOW)
    outcome = planner.launch("p", workspace)
    assert (outcome.status, outcome.reason) == ("deferred", reason)
    assert len(fake.launches) == launched, "no model launch"
    canary = planner.canary("claude", **TUPLES["claude"])
    assert (canary.passed, canary.reason) == (False, reason) and len(fake.launches) == launched

    # A deferral charges nothing and leaves the harness verified; the next launch still works.
    jobs = [Job("watch", WATCH), Job("approved", APPROVED), Job("manual", MANUAL)]
    order = [d.job.id for d in schedule(jobs, _usage(), NOW).run]
    assert order == ["approved", "manual", "watch"]
    healthy = make(fake)
    outcomes = {job: healthy.launch(job, workspace).reason for job in order}
    assert outcomes == {"approved": "ok", "manual": "launch_cap_reached",
                        "watch": "launch_cap_reached"}


def test_picks_the_allowed_quota_with_most_headroom_and_never_codex(make, workspace, tmp_path):
    _verify(make())
    _configure(tmp_path, cap=10)
    for usage, harness, quota in ((_usage(claude=20.0, gemini=5.0), "claude", "claude"),
                                  (_usage(claude=2.0, gemini=25.0), "agy", "agy-gemini"),
                                  (_usage(claude=30.0, gemini=25.0, five=95), "agy", "agy-gemini")):
        outcome = make(usage=usage).launch("p", workspace)
        assert (outcome.harness, outcome.quota) == (harness, quota)


def test_agy_claude_model_is_charged_to_the_third_party_pool(make, workspace, tmp_path):
    tuples = {"agy": {"model": "claude-sonnet-5-5-medium", "effort": "medium"}}
    planner = make(usage=_usage(claude=1.0, gemini=-5.0))
    assert planner.canary("agy", **tuples["agy"]).passed
    _configure(tmp_path, tuples=tuples)
    assert planner.launch("p", workspace).quota == "agy-3p"


# --- caps and configuration --------------------------------------------------------------------

def test_launch_cap_is_reached_and_survives_restart(make, workspace, tmp_path):
    fake = FakeHarness()
    planner = make(fake)
    _verify(planner)
    _configure(tmp_path, cap=2)
    assert [planner.launch("p", workspace).status for _ in range(2)] == ["ok", "ok"]
    launched = len(fake.launches)
    outcome = make(fake).launch("p", workspace)
    assert (outcome.status, outcome.reason) == ("deferred", "launch_cap_reached")
    assert len(fake.launches) == launched


def test_a_failed_launch_is_still_counted(make, workspace, tmp_path):
    fake = FakeHarness()
    planner = make(fake)
    _verify(planner, ["claude"])
    _configure(tmp_path, cap=1, tuples={"claude": TUPLES["claude"]})
    fake.error = True
    assert planner.launch("p", workspace).reason == "harness_error"
    fake.error = False
    assert planner.launch("p", workspace).reason == "launch_cap_reached"


def test_no_configured_tuple_means_no_launch(make, workspace, tmp_path):
    fake = FakeHarness()
    planner = make(fake)
    _verify(planner)
    launched = len(fake.launches)
    assert planner.launch("p", workspace).reason == "no_configured_tuple"
    _configure(tmp_path, tuples={})
    assert planner.launch("p", workspace) == Outcome("deferred", "no_configured_tuple")
    assert len(fake.launches) == launched


@pytest.mark.parametrize("config", [
    {"tuples": {"codex": {"model": "gpt-5.6-sol", "effort": "medium"}}, "launch_cap": 5},
    {"tuples": {"claude": {"model": "claude-fable-5-2", "effort": "medium"}}, "launch_cap": 5},
    {"tuples": {"agy": {"model": "gemini-pro-orchestrator", "effort": "medium"}}, "launch_cap": 5},
    {"tuples": {"agy": {"model": "gemini-4-neon-high", "effort": "medium"}}, "launch_cap": 5},
    {"tuples": {"claude": {"model": "claude-sonnet-5-6"}}, "launch_cap": 5},
    {"tuples": TUPLES, "launch_cap": 11},
    {"tuples": TUPLES, "launch_cap": True},
    {"tuples": TUPLES},
    [],
])
def test_bad_configuration_never_launches(config, make, workspace, tmp_path):
    fake = FakeHarness()
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "data" / "planner.json").write_text(json.dumps(config))
    with pytest.raises(ConfigError):
        make(fake).launch("p", workspace)
    assert not fake.calls


def test_unreadable_state_defers(make, workspace, tmp_path):
    fake = FakeHarness()
    _configure(tmp_path)
    (tmp_path / "data" / "planner_state.json").write_text("{not json")
    assert make(fake).launch("p", workspace).reason == "state_unreadable"
    assert not fake.launches


def test_one_launch_at_a_time(make, workspace, tmp_path):
    seen = []

    class Nested(FakeHarness):
        def _claude(self, argv, cwd, leaky):
            if cwd == workspace:
                seen.append(planner.launch("again", workspace).reason)
            return super()._claude(argv, cwd, leaky)

    fake = Nested()
    planner = make(fake)
    _verify(planner, ["claude"])
    _configure(tmp_path, tuples={"claude": TUPLES["claude"]})
    assert planner.launch("p", workspace).status == "ok"
    assert seen == ["busy"]


def test_canary_launches_are_limited_per_harness(make):
    fake = FakeHarness()
    planner = make(fake)
    for _ in range(CANARY_LIMIT):
        assert planner.canary("claude", **TUPLES["claude"]).passed
    report = planner.canary("claude", **TUPLES["claude"])
    assert (report.passed, report.reason) == (False, "canary_limit_reached")
    assert len(fake.launches) == CANARY_LIMIT == 3
    assert planner.canary("agy", **TUPLES["agy"]).passed


def test_a_harness_update_can_be_verified_again(make):
    fake = FakeHarness()
    planner = make(fake)
    for _ in range(CANARY_LIMIT):
        assert planner.canary("claude", **TUPLES["claude"]).passed
    fake.version = "2.0.0"
    assert planner.canary("claude", **TUPLES["claude"]).passed


def test_oversized_or_missing_input_is_refused(make, workspace, tmp_path):
    fake = FakeHarness()
    planner = make(fake)
    _configure(tmp_path)
    assert planner.launch("x" * 200_000, workspace).reason == "prompt_too_large"
    assert planner.launch("p", tmp_path / "nowhere").reason == "no_workspace"
    assert not fake.calls


# --- command line ------------------------------------------------------------------------------

def test_canary_command_reports_the_verified_tuple(tmp_path, capsys):
    code = main(["--canary", "claude", "--data-dir", str(tmp_path / "data")],
                run=FakeHarness(), usage=_usage, now=lambda: NOW)
    report = json.loads(capsys.readouterr().out)
    assert code == 0
    assert (report["harness"], report["model"], report["effort"], report["passed"]) == (
        "claude", "claude-sonnet-5-6", "medium", True)


def test_canary_command_exit_codes(tmp_path, capsys):
    args = ["--canary", "agy", "--data-dir", str(tmp_path / "data")]
    assert main(args, run=FakeHarness(leaky=["agy"]), usage=_usage, now=lambda: NOW) == 1
    assert main(args, run=FakeHarness(), usage=lambda: None, now=lambda: NOW) == 1
    with pytest.raises(SystemExit):
        main(["--canary", "codex", "--data-dir", str(tmp_path / "data")])


def test_runs_as_a_module_from_the_repo_root():
    import subprocess
    import sys
    done = subprocess.run([sys.executable, "-m", "itv.planner", "--help"], capture_output=True,
                          text=True, cwd=Path(__file__).resolve().parent.parent, env={})
    assert done.returncode == 0, done.stderr
    assert "--canary" in done.stdout


def test_run_process_kills_the_whole_group_on_timeout(tmp_path):
    import time
    started = time.monotonic()
    result = planner_module.run_process(["sh", "-c", "sleep 30 & wait"], cwd=tmp_path,
                                        env={"PATH": "/usr/bin:/bin"}, stdin="", timeout=0.3)
    assert result.returncode != 0 and time.monotonic() - started < 10
    missing = planner_module.run_process(["/no/such/binary"], cwd=tmp_path, env={}, stdin="",
                                         timeout=1)
    assert missing.returncode != 0
