"""The single global workflow profile (PLAN rev 7): AC-14, AC-15, AC-18."""
import json
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from itv import workflow_profile as wp
from itv.records import PointerCandidate
from itv.registry import Registry

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
HOST = {"os_family": "linux", "arch": "x86_64", "cpu_class": "3-4 cores",
        "memory_class": "8-16 GiB", "shell": "bash"}


def fake_probe(**overrides):
    calls = []

    def probe(name):
        calls.append(name)
        assert name in wp.PROBES, f"arbitrary probe: {name}"
        return overrides.get(name.replace("-", "_"), wp.Probe("ok", "1.2.3"))

    probe.calls = calls
    return probe


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    (home / ".claude" / "skills" / "systematic-debugging").mkdir(parents=True)
    (home / ".claude" / "skills" / "systematic-debugging" / "SKILL.md").write_text("x")
    (home / ".claude" / "CLAUDE.md").write_text("rules v1")
    return home


@pytest.fixture
def registry(tmp_path):
    with Registry(tmp_path / "data" / "registry.sqlite") as registry:
        yield registry


@pytest.fixture
def path(tmp_path):
    return wp.profile_path(tmp_path / "data")


def refresh(path, registry, home, *, now=NOW, probe=None):
    return wp.refresh_profile(path, registry, now=now, probe=probe or fake_probe(), home=home,
                              host=lambda: dict(HOST))


def check(path, home, *, now=NOW, probe=None, registry=None):
    return wp.check_profile(path.read_text(), now=now, probe=probe or fake_probe(), home=home,
                            registry=registry, host=lambda: dict(HOST))


def rows(path, section):
    return {row[wp.COLUMNS[section][0]]: row
            for row in wp.parse_profile(path.read_text()).sections[section].rows}


def reasons(issues, state=None):
    return {(i.section, i.key, i.reason) for i in issues if state in (None, i.state)}


# --- AC-14 -----------------------------------------------------------------------------------

def test_renders_registry_lifecycle(path, registry, home):
    refresh(path, registry, home)

    profile = wp.parse_profile(path.read_text())
    assert list(profile.sections) == list(wp.SECTIONS) and len(wp.SECTIONS) == 6
    assert profile.owner == "Dan" and not profile.issues
    lifecycle = rows(path, wp.LIFECYCLE)
    assert {n: r["Status"] for n, r in lifecycle.items()} == {"Herdr": "Adopted",
                                                             "OmniRoute": "Adopted"}
    assert all(r["Actor"] == wp.SEED_ACTOR and "PLAN" in r["Reason"] for r in lifecycle.values())
    assert check(path, home, registry=registry) == []

    graphify = registry.upsert_entity(PointerCandidate(name="Graphify")).id
    registry.set_lifecycle(graphify, "Rejected", actor="dan", reason="rebuttal | held\nup",
                           at=NOW)
    assert (wp.LIFECYCLE, "", "differs from registry") in reasons(
        check(path, home, registry=registry), "stale")
    refresh(path, registry, home)
    row = rows(path, wp.LIFECYCLE)["Graphify"]
    assert (row["Status"], row["Reason"], row["Date"]) == ("Rejected", "rebuttal | held up",
                                                          "2026-12-15")
    assert check(path, home, registry=registry) == []

    # A second refresh changes nothing: no new entities or events, identical bytes.
    before, counts = path.read_bytes(), registry.counts()
    refresh(path, registry, home)
    assert path.read_bytes() == before and registry.counts() == counts
    assert path.stat().st_mode & 0o777 == 0o600


def test_seeding_never_overrides_a_later_decision(registry):
    wp.seed_adopted(registry, now=NOW)
    herdr = registry.find_entity("Herdr", "tool")["id"]
    for status in ("Rejected", "Untried"):
        registry.set_lifecycle(herdr, status, actor="dan", reason="removed")
        wp.seed_adopted(registry, now=NOW)
        assert registry.get_entity(herdr)["lifecycle"] == status


def test_refresh_reflects_configuration_and_keeps_manual_facts(path, registry, home):
    refresh(path, registry, home)
    assert rows(path, wp.HARNESSES)["Claude Code"]["Version"] == "1.2.3"
    assert "systematic-debugging" in rows(path, wp.RULES)
    text = path.read_text().replace(
        "| privileged_commands |",
        "| disk | hdd | Dan | 2026-12-01 |\n| privileged_commands |")
    path.write_text(text)

    (home / ".claude" / "CLAUDE.md").write_text("rules v2")
    skill = home / ".claude" / "skills" / "handoff"
    skill.mkdir()
    (skill / "SKILL.md").write_text("x")
    newer = fake_probe(claude=wp.Probe("ok", "1.3.0"))
    drift = reasons(check(path, home, probe=newer), "stale")
    assert (wp.HARNESSES, "Claude Code", "version drift: recorded 1.2.3, found 1.3.0") in drift
    assert (wp.RULES, "CLAUDE.md", "config drift") in drift
    assert (wp.RULES, "handoff", "installed but not recorded") in drift

    refresh(path, registry, home, probe=newer)
    assert rows(path, wp.HARNESSES)["Claude Code"]["Version"] == "1.3.0"
    assert "handoff" in rows(path, wp.RULES)
    assert rows(path, wp.CONSTRAINTS)["disk"]["Value"] == "hdd"
    assert check(path, home, probe=newer) == []


# --- AC-15 -----------------------------------------------------------------------------------

def test_flags_stale_and_missing_facts(path, registry, home):
    probe = fake_probe(codex=wp.Probe("missing"), agy=wp.Probe("timeout"),
                       rclone=wp.Probe("unexpected"))
    refresh(path, registry, home, probe=probe)
    unknown = reasons(check(path, home, probe=probe), "unknown")
    assert (wp.HARNESSES, "Codex", "missing") in unknown
    assert (wp.HARNESSES, "agy", "timeout") in unknown
    assert (wp.TOOLS, "rclone", "unexpected") in unknown
    assert set(probe.calls) <= set(wp.PROBES)

    assert not reasons(check(path, home, now=NOW + timedelta(days=30)), "stale") - reasons(
        check(path, home), "stale")
    old = reasons(check(path, home, now=NOW + timedelta(days=31)), "stale")
    assert (wp.HARNESSES, "Claude Code", "older than 30 days") in old
    assert (wp.CONSTRAINTS, "", "reviewed more than 30 days ago") in old

    # A probe that fails now makes a previously good fact unknown.
    refresh(path, registry, home)
    now_gone = fake_probe(omniroute=wp.Probe("failed"))
    assert (wp.TOOLS, "OmniRoute", "failed") in reasons(
        check(path, home, probe=now_gone), "unknown")


@pytest.mark.parametrize("damage, expected", [
    (lambda t: t.replace("## Installed tools", "## Tools"), "missing heading"),
    (lambda t: t.replace("## Harnesses\nReviewed on: 2026-12-15", "## Harnesses"),
     "missing Reviewed on"),
    (lambda t: t.replace("Reviewed on: 2026-12-15", "Reviewed on: soon", 1), "bad Reviewed on"),
    (lambda t: t.replace("Reviewed on: 2026-12-15", "Reviewed on: 2027-01-01", 1),
     "bad Reviewed on"),
    (lambda t: t.replace("Owner: Dan", "Owner:"), "missing owner"),
    (lambda t: t.replace("Owner: Dan", "Owner: Dan\nOwner: Eve"), "duplicate owner"),
    (lambda t: t.replace("| OmniRoute |", "| Herdr |", 1), "duplicate key"),
    (lambda t: t.replace("## OS / server", "## Harnesses\n## OS / server"), "duplicate heading"),
    (lambda t: t + "free text\n", "unexpected line"),
    (lambda t: t + "| one cell |\n", "wrong number of cells"),
])
def test_schema_damage_is_invalid(path, registry, home, damage, expected):
    refresh(path, registry, home)
    path.write_text(damage(path.read_text()))
    before = path.read_bytes()
    assert expected in {i.reason for i in check(path, home) if i.state == "invalid"}
    with pytest.raises(wp.ProfileError):
        refresh(path, registry, home)       # never rewrite (and lose) what cannot be read
    with pytest.raises(wp.ProfileError):
        wp.build_bundle(path.read_text(), now=NOW)
    assert path.read_bytes() == before


def test_probes_are_fixed_short_and_classified():
    seen = []

    def run(argv, **kwargs):
        seen.append((tuple(argv), kwargs))
        outcome = outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return subprocess.CompletedProcess(argv, outcome[0], outcome[1], "")

    outcomes = [(0, "2.1.347 (Claude Code)"), subprocess.TimeoutExpired("x", 1), (1, "1.0.0"),
                (0, "segfault at /home/x"), PermissionError("no")]
    results = [wp.run_probe("claude", run=run, which=lambda b: "/bin/" + b) for _ in range(5)]
    assert [(r.status, r.version) for r in results] == [
        ("ok", "2.1.347"), ("timeout", ""), ("failed", ""), ("unexpected", ""), ("failed", "")]
    assert all(argv[0] == "/bin/claude" and 0 < kw["timeout"] <= 10 and not kw.get("shell")
               for argv, kw in seen)
    assert wp.run_probe("claude", run=run, which=lambda b: None).status == "missing"
    with pytest.raises(KeyError):
        wp.run_probe("rm -rf /", run=run)
    assert len(seen) == 5


def test_profile_lives_outside_repo_and_drive(tmp_path):
    with pytest.raises(ValueError):
        wp.profile_path(wp.REPO_ROOT / "state")
    with pytest.raises(ValueError):
        wp.profile_path(tmp_path / "drive" / "ITV", drive_root=tmp_path / "drive")
    with pytest.raises(ValueError):
        wp.profile_path(None, env={})
    assert wp.profile_path(None, env={"ITV_DATA_DIR": str(tmp_path)}) == (
        tmp_path / "WORKFLOW-PROFILE.md")


def test_template_has_the_fixed_shape():
    text = wp.TEMPLATE.read_text()
    profile = wp.parse_profile(text)
    assert list(profile.sections) == list(wp.SECTIONS)
    for name, section in profile.sections.items():
        assert section.header == wp.COLUMNS[name] and section.rows == []


# --- AC-18 -----------------------------------------------------------------------------------

def test_exports_only_curated_fields(path, registry, home, monkeypatch):
    canaries = ["sk-CANARY0123456789abcdefgh", "ghp_CANARY0123456789abcdefgh", "canary-host-77",
                "/home/canaryuser", "canaryuser@example.com", "1x9CANARYshareId0123456789abcdef",
                "10.20.30.40", "canary-private-repo", "Traceback CANARY raw log"]
    private = home / ".claude" / "skills" / "canary-private-repo"
    private.mkdir()
    (private / "SKILL.md").write_text(canaries[0])
    (home / ".claude" / "CLAUDE.md").write_text(" ".join(canaries))
    refresh(path, registry, home)
    text = path.read_text()
    for i, canary in enumerate(canaries):
        text = text.replace(
            "| privileged_commands |",
            f"| note_{i} | {canary} | {canary} | 2026-12-15 |\n"
            f"| shell_{i} | {canary} | Dan | 2026-12-15 |\n| privileged_commands |")
        text = text.replace("| rclone |", f"| {canary} | - | {canary} | active | {canary} | Dan |"
                                          " 2026-12-15 |\n| rclone |")
    path.write_text(text)
    registry.set_lifecycle(registry.upsert_entity(PointerCandidate(name="canary-private-repo")).id,
                           "Tried", actor="dan", reason=canaries[0])
    refresh(path, registry, home)
    lifecycle = rows(path, wp.LIFECYCLE)["canary-private-repo"]
    assert lifecycle["Reason"] == "[redacted]"      # INV-3: no secret reaches the local file either

    # Canaries in exported columns of allowlisted rows must not get out either.
    text = path.read_text().replace("| shell | bash |", f"| shell | {canaries[3]} |")
    path.write_text(text.replace("| Claude Code | 1.2.3 |", f"| Claude Code | {canaries[6]} |"))

    def no_processes(*args, **kwargs):
        raise AssertionError("building the bundle runs nothing and calls no model")

    monkeypatch.setattr(subprocess, "run", no_processes)
    data = wp.build_bundle(path.read_text(), now=NOW)
    lowered = data.decode().lower()
    for leak in canaries + ["canary", str(home), "/home", "~/", "sk-", "ghp_"]:
        assert leak.lower() not in lowered

    bundle = json.loads(data)
    assert set(bundle) == {"schema", "harnesses", "os", "tools", "skills", "constraints"}
    assert {t["name"] for t in bundle["tools"]} >= {"OmniRoute", "Herdr"}
    assert bundle["skills"] == ["systematic-debugging"]
    assert bundle["os"]["os_family"] == "linux" and "shell" not in bundle["os"]
    claude = next(h for h in bundle["harnesses"] if h["name"] == "Claude Code")
    assert claude == {"name": "Claude Code", "verified": False}
    assert bundle["constraints"]["metered_spend"] == "approval required"


def test_bundle_marks_stale_and_omits_missing(path, registry, home):
    refresh(path, registry, home, probe=fake_probe(codex=wp.Probe("missing")))
    bundle = json.loads(wp.build_bundle(path.read_text(), now=NOW + timedelta(days=31)))
    assert "Codex" not in {h["name"] for h in bundle["harnesses"]}
    assert not any(t["verified"] for t in bundle["tools"])
    assert bundle["os"] == {} and bundle["constraints"] == {}   # stale facts are not asserted


def test_allowlist_cannot_admit_a_secret_or_this_host(path, registry, home):
    refresh(path, registry, home)
    secret = "sk-CANARY0123456789abcdefgh"
    text = path.read_text().replace(
        "| rclone |", f"| {secret} | - | 1.0 | active | x | Dan | 2026-12-15 |\n"
                      "| boxname | - | 1.0 | active | x | Dan | 2026-12-15 |\n| rclone |")
    allow = wp.ALLOWED_TOOLS | {secret, "boxname"}
    data = wp.build_bundle(text, now=NOW, tools=allow, forbidden=("boxname",))
    assert b"CANARY" not in data and b"boxname" not in data


def test_missing_table_header_is_invalid(path, registry, home):
    refresh(path, registry, home)
    text = path.read_text()
    start = text.index("## Harnesses\nReviewed on: 2026-12-15\n") + len("## Harnesses\nReviewed on: 2026-12-15\n")
    end = text.index("## OS / server")
    path.write_text(text[:start] + "\n" + text[end:])
    before = path.read_bytes()
    assert "missing table header" in {i.reason for i in check(path, home) if i.state == "invalid"}
    with pytest.raises(wp.ProfileError):
        refresh(path, registry, home)
    with pytest.raises(wp.ProfileError):
        wp.build_bundle(path.read_text(), now=NOW)
    assert path.read_bytes() == before


def test_refresh_and_check_match_case_alias_and_manual_rule_rows(path, registry, home):
    refresh(path, registry, home)
    text = path.read_text()
    text = text.replace("| Claude Code | 1.2.3 |", "| claude code | 1.0.0 |")
    text = text.replace("| Herdr | herdr-core | 1.2.3 |", "| herdr-core | - | 1.0.0 |")
    skill_dir = home / ".claude" / "skills" / "handoff"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("x")
    text = text.replace(
        "| systematic-debugging |",
        "| Handoff | skill | ~/.claude/skills/handoff | Claude Code | enabled | Dan | - | Dan | 2026-12-15 |\n"
        "| systematic-debugging |",
    )
    path.write_text(text)

    issues = check(path, home)
    assert not [i for i in issues if i.state == "invalid"]
    assert (wp.HARNESSES, "claude code", "version drift: recorded 1.0.0, found 1.2.3") in reasons(issues, "stale")
    assert (wp.TOOLS, "herdr-core", "version drift: recorded 1.0.0, found 1.2.3") in reasons(issues, "stale")
    assert (wp.HARNESSES, "Claude Code", "not recorded") not in reasons(issues)
    assert (wp.TOOLS, "Herdr", "not recorded") not in reasons(issues)
    assert (wp.RULES, "handoff", "installed but not recorded") not in reasons(issues)

    refresh(path, registry, home)
    assert check(path, home, registry=registry) == []
    assert rows(path, wp.HARNESSES)["Claude Code"]["Version"] == "1.2.3"
    assert "claude code" not in rows(path, wp.HARNESSES)
    assert rows(path, wp.TOOLS)["Herdr"]["Version"] == "1.2.3"
    assert "herdr-core" not in rows(path, wp.TOOLS)
    assert rows(path, wp.RULES)["handoff"]["Source"] == "Dan"
    assert "Handoff" not in rows(path, wp.RULES)


def test_profile_path_expands_tilde_in_drive_root(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ValueError):
        wp.profile_path("~/drive/ITV", drive_root="~/drive")

