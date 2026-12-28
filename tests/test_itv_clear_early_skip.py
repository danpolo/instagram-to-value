"""`clear` on a post skipped before there was a `decide` command, and the outcome of an approved
evaluation. Offline, on the pilot's harness: every post and tool here is invented.
    python3 -m pytest tests/test_itv_clear_early_skip.py -q"""
import pytest

from itv import approval, workflow_change
from itv.change_plan import ChangePlan, Evaluation, Source
from itv.records import digest
from itv.registry import Registry
from test_approval import common, no_network, vet  # noqa: F401
from test_itv_pilot import Pilot, itv_pilot
from test_itv_references import Videos, decide, post_url, saved, start
from test_workflow_change import home  # noqa: F401

LATER = "2030-01-01T00:00:00Z"          # every report here is older: all of it is backlog
BAIT = "Comment LINK below and I will send it to you."


def only_post(pilot):
    [row] = pilot.rows("SELECT id, disposition, disposition_reason FROM post WHERE selected = 1")
    return row


def research_jobs(pilot):
    with pilot.registry() as reg:
        run = itv_pilot.Pass(
            reg, pilot.data, secrets=None, drive_run=None, routes=None, now=None, usage=None,
            home=None, command_run=None, isolation=None, probe=None, host=None)
        return sorted(run._jobs())


def results(pilot):
    return [m for m in pilot.messages() if m.startswith("Result for ")]


def skipped_early(tmp_path, home, summary, **kw):
    """A researched post, then marked as the one-off script marked it."""
    pilot = start(tmp_path, home, Videos(), **kw)
    saved(pilot, ("First", summary))
    assert pilot.run() == 0
    post = only_post(pilot)
    assert post["disposition"] and not research_jobs(pilot)
    with pilot.registry() as reg:
        reg.set_disposition(post["id"], "no_action", "Dan skipped it (2026-12-24)")
    return pilot


@pytest.mark.parametrize("summary", ["mu-scribe saves time.", BAIT], ids=["tool", "no tool"])
def test_a_cleared_early_skip_is_researched_again(summary, tmp_path, home):  # noqa: F811
    pilot = skipped_early(tmp_path, home, summary)
    with pilot.registry() as reg:
        post_id = only_post(pilot)["id"]
        before = reg.current_evidence(post_id)["id"]
        assert reg.get_state("pilot", f"done:{before}")

    assert decide(pilot, tmp_path, f"{post_url(1)} clear") == 0

    post = only_post(pilot)
    assert (post["disposition"], post["disposition_reason"]) == (None, "")
    assert research_jobs(pilot) == [f"post:{post['id']}"]
    with pilot.registry() as reg:
        assert reg.get_state("pilot", f"done:{before}") is None

    assert pilot.run() == 0

    assert only_post(pilot)["disposition"] and not research_jobs(pilot)
    assert "Dan skipped it" not in only_post(pilot)["disposition_reason"]


def test_no_result_goes_out_before_the_new_research(tmp_path, home):  # noqa: F811
    pilot = start(tmp_path, home, Videos())
    saved(pilot, ("First", "mu-scribe saves time."))
    pilot.usage = {}
    pilot.run()                                             # read, not researched
    post = only_post(pilot)
    with pilot.registry() as reg:
        reg.set_disposition(post["id"], "no_action", "Dan skipped it")

    assert decide(pilot, tmp_path, f"{post_url(1)} clear") == 0
    pilot.bot(backlog_until="2026-12-01T00:00:00Z")

    assert not results(pilot)


def test_a_cleared_early_skip_can_be_skipped_again_and_cleared_twice(tmp_path, home):  # noqa: F811
    pilot = skipped_early(tmp_path, home, "mu-scribe saves time.", backlog_until=LATER)
    line = post_url(1)

    assert decide(pilot, tmp_path, f"{line} clear") == 0
    assert decide(pilot, tmp_path, f"{line} clear") == 0
    assert only_post(pilot)["disposition"] is None and research_jobs(pilot)
    assert decide(pilot, tmp_path, f"{line} skip") == 0
    assert not research_jobs(pilot)


@pytest.mark.parametrize("choice", ["skip", None], ids=["decided", "undecided"])
def test_clear_keeps_a_real_result(choice, tmp_path, home):  # noqa: F811
    pilot = start(tmp_path, home, Videos())
    saved(pilot, ("First", "mu-scribe saves time."))
    assert pilot.run() == 0
    before = only_post(pilot)
    if choice:
        assert decide(pilot, tmp_path, f"{post_url(1)} {choice}") == 0

    assert decide(pilot, tmp_path, f"{post_url(1)} clear") == 0

    assert only_post(pilot) == before and not research_jobs(pilot)


def test_clearing_an_early_skip_is_stored_whole_or_not_at_all(tmp_path, home,  # noqa: F811
                                                              monkeypatch):
    pilot = skipped_early(tmp_path, home, "mu-scribe saves time.")
    before = only_post(pilot)
    store = Registry.set_state

    def full_disk(registry, namespace, key, value):
        if key.startswith("done:"):
            raise OSError("no space")
        store(registry, namespace, key, value)

    monkeypatch.setattr(Registry, "set_state", full_disk)
    with pytest.raises(OSError):
        decide(pilot, tmp_path, f"{post_url(1)} clear")

    assert only_post(pilot) == before
    assert pilot.rows("SELECT key FROM lane_state WHERE namespace = 'decisions'") == []


def test_approved_evaluation_reports_its_outcome(tmp_path, home):  # noqa: F811
    pilot = Pilot(tmp_path, home, secrets=False)
    with pilot.registry() as reg:
        entity_id = vet(reg, "oak-eval")
        approval.propose(reg, ChangePlan(
            plan_id="eval:oak", kind="plugin",
            evaluation=Evaluation(("Inspect sample",), commands=(("sh", "-c", "echo ok"),),
                                  write_scope=("none",), privileges=("no private access",)),
            sources=(Source("https://example.test/oak", digest("oak"), "2026-12-15"),),
            rollback_commands=(("true",),), privileges=(workflow_change.OWN_FILES,),
            write_scope=("none",), risks=(), **common(entity_id)), now=pilot.clock())
    pilot.bot(("Approve", "PRIVILEGED EVALUATION"))

    class Isolation:
        def run(self, argv):
            if "echo ready" in argv[-1]:
                return 0, "ready\n"
            return 0, "" if "home-visible" in argv[-1] else "eval-ok\n"

    assert itv_pilot.main(
        ["run", "--data-dir", str(pilot.data), "--secrets", str(pilot.secrets)],
        drive_run=pilot.drive, routes=pilot.cloud, now=pilot.clock, usage=lambda: pilot.usage,
        home=pilot.home, command_run=pilot.command_run, isolation=Isolation(), host=lambda: {},
        probe=lambda _argv: itv_pilot.wp.Probe("ok", "1.0.0")) == 0

    assert any("Evaluation of eval:oak: evaluated" in m for m in pilot.messages())
