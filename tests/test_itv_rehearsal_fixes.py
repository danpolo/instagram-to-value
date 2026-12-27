"""Regression tests for skill rollback links, skipped-video status, and card risk ordering.

Offline and synthetic.    python3 -m pytest -n 0 tests/test_itv_rehearsal_fixes.py -v"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402
from itv import change_plan, proposal, workflow_change  # noqa: E402
from itv.audit import latest_audit  # noqa: E402
from itv.registry import Registry  # noqa: E402
from test_approval import common, no_network, verified  # noqa: E402,F401
from test_audit import GOOD, NOW, entity, post_of, reg  # noqa: E402,F401
from test_itv_bad_item import (PLUGIN_REPO, SKILL_REPO, Repository, messages,  # noqa: E402
                               run_post, synthetic)
from test_itv_pilot import SKILL_NAME  # noqa: E402
from test_itv_references import Videos, clip, decide, saved, start, watch  # noqa: E402
from test_workflow_change import Crash, home, put, tree, world  # noqa: E402,F401

STATEFUL_INSTALL = """#!/usr/bin/env bash
set -euo pipefail
exec python3 - "$@" <<'PYEOF'
import os, sys, tempfile
from pathlib import Path
home = Path(os.environ["HOME"]).resolve()
root = home / "agent-skills"
state_file = home / ".local/state/agent-skills/managed-links.txt"
old = set(state_file.read_text("utf-8").splitlines()) if state_file.is_file() else set()
wanted = set()
for rel, mf in ((".claude/skills", "claude"), (".agents/skills", "agents"),
                (".gemini/config/skills", "agy")):
    dest_dir = home / rel
    dest_dir.mkdir(parents=True, exist_ok=True)
    for line in (root / "config/active-skills" / f"{mf}.txt").read_text("utf-8").splitlines():
        name = line.split("#", 1)[0].strip()
        if not name:
            continue
        link = dest_dir / name
        target = root / "skills" / name
        if link.is_symlink() and os.readlink(link) != str(target):
            link.unlink()
        if not link.is_symlink():
            link.symlink_to(target)
        wanted.add(str(link))
    for item in list(dest_dir.iterdir()):
        if item.is_symlink() and str(item) in old - wanted:
            item.unlink()
if not (home / "skip-state-write").exists():
    state_file.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="managed-links-", dir=state_file.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write("\\n".join(sorted(wanted)) + "\\n")
    Path(tmp).replace(state_file)
PYEOF
"""


def _stateful_home(home):
    put(home / "agent-skills/scripts/install-skills.sh", STATEFUL_INSTALL)
    (home / "agent-skills/scripts/install-skills.sh").chmod(0o755)
    managed = []
    for rel in (".claude/skills", ".agents/skills", ".gemini/config/skills"):
        d = home / rel
        d.mkdir(parents=True, exist_ok=True)
        link = d / "handoff"
        if not link.is_symlink():
            link.symlink_to(home / "agent-skills/skills/handoff")
        managed.append(str(link))
    put(home / ".local/state/agent-skills/managed-links.txt", "\n".join(sorted(managed)) + "\n")


def change_plan_copy(world, plan_id, name):
    return change_plan.skill_change(
        plan_id=plan_id,
        name=name,
        files={"SKILL.md": verified("Read it.\n")},
        home=world.home,
        **common(world.entity_id),
    )


def test_interrupted_skill_apply_unlinks_dangling_links_left_before_state_update(world, home):
    _stateful_home(home)
    plan = world.approve(world.skill())
    baseline = tree(home)

    def crash_before_state(argv, root):
        if Path(argv[1]).name == "install-skills.sh":
            (root / "skip-state-write").write_text("1", encoding="utf-8")
            code = workflow_change.run_command(argv, root)
            assert code == 0
            (root / "skip-state-write").unlink()
            raise Crash()
        return workflow_change.run_command(argv, root)

    try:
        world.apply(plan, run=crash_before_state)
        raise AssertionError("expected Crash")
    except Crash:
        pass

    assert (home / ".claude/skills/diff-review").is_symlink()
    outcome = world.apply(plan)
    assert outcome.state == workflow_change.RESTORED, outcome.reason
    assert tree(home) == baseline

    # A post-apply restore (guard already dropped) still flags a broken installer's dangling link.
    second_plan = world.approve(change_plan_copy(world, "skill:diff-review-2", "diff-review-2"))
    applied = world.apply(second_plan)
    assert applied.state == workflow_change.APPLIED
    broken = "#!/usr/bin/env bash\nexit 0\n"
    put(home / "agent-skills/scripts/install-skills.sh", broken)
    (home / "agent-skills/scripts/install-skills.sh").chmod(0o755)
    after_apply_restore = world.restore(applied)
    assert after_apply_restore.state == workflow_change.RECOVERY


def test_interrupted_skill_apply_preserves_preexisting_dangling_link(world, home):
    _stateful_home(home)
    pre = home / ".claude/skills/diff-review"
    pre.symlink_to(home / "agent-skills/skills/other-missing")
    plan = world.approve(world.skill())

    def crash_after_write(argv, root):
        raise Crash()

    try:
        world.apply(plan, run=crash_after_write)
        raise AssertionError("expected Crash")
    except Crash:
        pass

    outcome = world.apply(plan)
    assert pre.is_symlink() and os.readlink(pre) == str(home / "agent-skills/skills/other-missing")
    assert outcome.state == workflow_change.RECOVERY


def test_status_marks_video_from_skipped_post_as_not_evaluated(tmp_path, home, capsys):
    vid = "SynVideo009"
    cloud = Videos([clip(vid, text="today we show mu-scribe for notes " * 20)])
    pilot = start(tmp_path, home, cloud)
    pilot.usage = None
    saved(pilot, ("SkipLater", f"Watch {watch(vid)} today."))
    assert pilot.run() == 1
    assert decide(pilot, tmp_path, "https://www.instagram.com/reel/SynPilot01/ skip") == 0

    capsys.readouterr()
    assert itv_pilot.main(["status", "--data-dir", str(pilot.data)]) == 0
    out = capsys.readouterr().out
    line = next(l for l in out.splitlines() if vid in l)
    assert "not evaluated: its post was skipped" in line
    assert "waiting:" not in line


def test_status_keeps_the_result_of_a_video_evaluated_before_its_post_was_skipped(
        tmp_path, home, capsys):
    vid = "SynVideo010"
    pilot = start(tmp_path, home, Videos([clip(vid, text="today we show mu-scribe for notes " * 20)]))
    saved(pilot, ("SkipLater", f"Watch {watch(vid)} today."))
    pilot.run()
    with Registry(pilot.data / "registry.sqlite") as registry, registry.transaction() as conn:
        found = conn.execute("SELECT disposition FROM post WHERE external_id = ?", (vid,)).fetchone()[0]
    assert found
    assert decide(pilot, tmp_path, "https://www.instagram.com/reel/SynPilot01/ skip") == 0

    capsys.readouterr()
    assert itv_pilot.main(["status", "--data-dir", str(pilot.data)]) == 0
    line = next(l for l in capsys.readouterr().out.splitlines() if vid in l)
    assert found.replace("_", " ") in line
    assert "not evaluated" not in line


@pytest.mark.parametrize("repo_files", [SKILL_REPO, PLUGIN_REPO], ids=["skill", "plugin"])
def test_name_matched_repository_warning_is_first_risk_line(reg, home, repo_files):
    name = SKILL_NAME
    post_id = post_of(reg, name, summary="A note keeper.")
    web = synthetic(name, f"# {name}\n{GOOD}".replace("zed", name))
    run_post(reg, post_id, web)
    item = entity(reg, name)["id"]
    assert latest_audit(reg, item)["disposition"] == "shortlist"
    assert proposal.propose_change(
        reg, item, routes=Repository(repo_files), home=home, now=NOW
    ).status == "proposed"
    card = "\n".join(messages(reg))
    assert "Risks:\n- Found by searching for the name; no saved post links this repository:" in card
