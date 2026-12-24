"""Session-counted passive trials and the Keep/Revert check-in (PLAN rev 7 § Trial window; AC-4, AC-7).

The change is approved and applied through the real consumer and apply code in a temporary tree (see
test_workflow_change); session telemetry and Telegram are fakes.
    python3 -m pytest tests/test_passive_trial.py -v"""
import json
from datetime import timedelta

import pytest

from itv import approval, passive_trial
from itv.change_plan import Trial
from itv.records import Lifecycle, utc_iso
from itv.telegram_workflow import build_consumer
from test_approval import CHAT, common, no_network, verified  # noqa: F401
from test_workflow_change import RULE, World, home, tree  # noqa: F401

BASELINE = {"sample": 6, "metrics": {"total_tokens": {"value": 1000, "better": "lower"}}}


class Trials(World):
    def __init__(self, tmp_path, root):
        super().__init__(tmp_path, root)
        self.bot.consumer = build_consumer(
            self.registry, chat_id=CHAT, clock=self.clock,
            callbacks={**approval.callbacks(), **passive_trial.callbacks()})
        self.count = 0

    def begin(self, sessions=3, plan=None, smoke=True, **kwargs):
        if plan is None:
            from itv import change_plan
            meta = common(self.entity_id)
            meta["trial"] = Trial(sessions, ("Diffs are reviewed",))
            plan = change_plan.rule_change(plan_id="rule:diff-review", target="SHARED.md",
                                           addition=verified(RULE), home=self.home, **meta)
        self.approve(plan)
        self.before = tree(self.home)
        outcome = self.apply(plan)
        assert outcome.state == "applied", outcome.reason
        self.effect_key = outcome.record["effect_key"]
        self.trial_id = passive_trial.start_trial(self.registry, self.effect_key,
                                                  now=self.clock(), **kwargs)
        if smoke:
            passive_trial.record_smoke(self.registry, self.trial_id, True, "rule is in the files")
        self.clock.advance(minutes=1)
        return self.trial_id

    def session(self, session_id=None, **over):
        self.count += 1
        meta = {"session_id": session_id or f"s{self.count}", "harness": "claude",
                "origin": "interactive", "started_at": utc_iso(self.clock()), "turns": 4}
        meta.update(over)
        meta = {k: v for k, v in meta.items() if v is not None}
        return passive_trial.observe_session(self.registry, self.trial_id, meta)

    def process(self):
        states = passive_trial.process(self.registry, home=self.home, now=self.clock())
        self.bot.run()
        return states

    def status(self):
        return passive_trial.status(self.registry, self.trial_id)

    def checkins(self):
        self.bot.run()
        return [m for m in self.bot.api.sent if m["text"].startswith("ITV trial check-in")]

    def lifecycle(self):
        return self.registry.get_entity(self.entity_id)["lifecycle"]


@pytest.fixture
def world(tmp_path, home):  # noqa: F811
    world = Trials(tmp_path, home)
    yield world
    world.registry.close()


# --- AC-4 ------------------------------------------------------------------------------------

def test_requires_comparable_evidence(world):
    world.begin(sessions=3, baseline=BASELINE)
    assert world.lifecycle() == Lifecycle.TRIED

    # Only real, comparable sessions that started after the apply count.
    assert world.session(metrics={"total_tokens": 700}).comparable is True
    assert world.session(origin="subagent").comparable is False
    assert world.session(turns=0).comparable is False
    old = utc_iso(world.clock() - timedelta(hours=1))
    assert world.session(started_at=old).comparable is False
    # Unknown stays unknown: never counted, never guessed.
    assert world.session(harness=None).comparable is None
    assert world.session(origin=None).comparable is None
    assert world.session(started_at="yesterday").comparable is None
    assert world.status().observed == 1
    assert world.status().unknown == 3

    world.session(metrics={"total_tokens": 900}, notes=["read the diff unprompted"])
    assert world.checkins() == []
    world.session()
    [card] = world.checkins()
    text = card["text"]
    assert "3 of 3 comparable sessions" in text
    assert "baseline 1000 (sample 6)" in text
    assert "observed 800 (sample 2)" in text
    assert "improved by 200" in text
    assert "read the diff unprompted" in text
    assert "3 could not be classified" in text
    assert "~/agent-skills/global-rules/SHARED.md" in text      # the restore path
    assert [label for row in card["buttons"] for label, _ in row] == ["Keep", "Revert"]


@pytest.mark.parametrize("baseline,observed", [
    (None, 700),                                                                # no baseline
    ({"sample": 0, "metrics": {"total_tokens": {"value": 1000, "better": "lower"}}}, 700),
    (BASELINE, 1200),                                                           # worse
    (BASELINE, None),                                                           # nothing seen
])
def test_no_numeric_claim_without_baseline_sample_and_positive_result(world, baseline, observed):
    world.begin(sessions=1, baseline=baseline)
    world.session(metrics=None if observed is None else {"total_tokens": observed})
    [card] = world.checkins()
    assert "improved" not in card["text"]
    if not baseline or not baseline["sample"]:
        assert "No baseline recorded" in card["text"]


def test_overlapping_change_is_noted(world):
    world.begin(sessions=2)
    passive_trial.note_overlap(world.registry, world.trial_id, "codex CLI was upgraded")
    world.session()
    world.session()
    [card] = world.checkins()
    assert "Overlapping changes" in card["text"] and "codex CLI was upgraded" in card["text"]


def test_a_second_trial_is_noted_as_overlapping(world):
    world.begin(sessions=2)
    first = world.trial_id
    world.begin(plan=world.skill())
    for _ in range(world.status().target):
        world.session()
    [card] = world.checkins()
    assert "rule:diff-review" in card["text"]
    assert passive_trial.status(world.registry, first).state == "observing"
    for n in range(2):
        passive_trial.observe_session(
            world.registry, first,
            {"session_id": f"first-{n}", "harness": "claude", "origin": "interactive",
             "started_at": utc_iso(world.clock()), "turns": 3})
    cards = world.checkins()
    assert len(cards) == 2 and "skill:diff-review" in cards[1]["text"]


# --- ending: the session count or a stop, never time ------------------------------------------

def test_elapsed_time_alone_never_ends_a_trial(world):
    world.begin(sessions=3)
    world.session()
    world.clock.advance(days=400)
    assert world.process() == {}
    assert world.status().state == "observing" and world.checkins() == []


def test_short_trial_waits_for_the_smoke_check(world):
    world.begin(sessions=2, smoke=False)
    world.session()
    world.session()
    assert world.checkins() == [] and world.status().state == "observing"
    passive_trial.record_smoke(world.registry, world.trial_id, True, "ok")
    assert len(world.checkins()) == 1


def test_default_session_counts():
    assert 10 <= passive_trial.default_sessions(quantitative=True) <= 15
    assert 3 <= passive_trial.default_sessions(quantitative=False) <= 5


def test_long_quantitative_trial_needs_no_smoke_check(world):
    world.begin(sessions=10, smoke=False)
    for _ in range(9):
        world.session()
    assert world.checkins() == []
    world.session()
    assert len(world.checkins()) == 1


def test_duplicate_sessions_count_once(world):
    world.begin(sessions=2)
    world.session("same")
    world.session("same")
    assert world.status().observed == 1 and world.checkins() == []


def test_an_unknown_session_can_be_classified_later(world):
    world.begin(sessions=1)
    world.session("late", harness=None)
    world.session("late")
    assert world.status().observed == 1 and world.status().unknown == 0


@pytest.mark.parametrize("signal", [
    {"startup_failure": True}, {"breakage": "the harness does not start"},
    {"scope_violation": "wrote ~/.ssh"}, {"metrics": {"total_tokens": 5000}},
])
def test_stop_signal_restores_and_verifies(world, signal):
    world.begin(sessions=3, stop_thresholds={"total_tokens": 2000})
    world.session(**signal)
    assert world.status().state == "stop_requested"
    assert world.process() == {world.trial_id: "stopped"}
    assert tree(world.home) == world.before
    assert world.lifecycle() == Lifecycle.TRIED      # Dan has not rejected it
    assert world.checkins() == []
    assert sum("Trial stopped" in m["text"] for m in world.bot.api.sent) == 1
    assert world.process() == {}


def test_failed_smoke_check_stops_the_trial(world):
    world.begin(sessions=3, smoke=False)
    passive_trial.record_smoke(world.registry, world.trial_id, False, "rule is not loaded")
    assert world.process() == {world.trial_id: "stopped"}
    assert tree(world.home) == world.before


def test_breakage_after_the_check_in_still_stops(world):
    world.begin(sessions=1)
    world.session()
    world.checkins()
    world.session(startup_failure=True)
    world.process()
    world.bot.tap("Keep")
    world.process()
    assert world.status().state == "stopped" and world.lifecycle() == Lifecycle.TRIED


def test_unsafe_restore_asks_for_recovery_then_retries(world):
    world.begin(sessions=3)
    rules = world.home / "agent-skills/global-rules/SHARED.md"
    applied = rules.read_text()
    rules.write_text(applied + "- Dan's later edit.\n")
    world.session(startup_failure=True)
    assert world.process() == {world.trial_id: "recovery_needed"}
    assert "Dan's later edit" in rules.read_text()
    assert world.process() == {}                    # waits for Dan
    rules.write_text(applied)
    world.bot.tap("Retry restore")
    assert world.process() == {world.trial_id: "stopped"}
    assert tree(world.home) == world.before


def test_trial_needs_an_applied_change(world):
    with pytest.raises(passive_trial.TrialError):
        passive_trial.start_trial(world.registry, "nothing:v1", now=world.clock())


# --- early check-in by hand (trial A, 2026-12-22) ----------------------------------------------

def _progress(world):
    world.bot.run()                                     # deliver the start message
    world.bot.tap("Check progress")
    return [m for m in world.bot.api.sent if m["text"].startswith("ITV trial progress")]


def test_start_offers_an_early_check_that_shows_the_current_count(world):
    world.begin(sessions=3, smoke=False)
    world.bot.run()
    [started] = [m for m in world.bot.api.sent if m["text"].startswith("Trial started")]
    assert "0 of 3" in started["text"]
    passive_trial.start_trial(world.registry, world.effect_key, now=world.clock())

    world.session()
    [card] = _progress(world)
    assert "1 of 3 comparable sessions" in card["text"]
    assert "Smoke check: not recorded yet" in card["text"]
    assert [label for row in card["buttons"] for label, _ in row] == ["Keep", "Revert"]
    world.session()
    assert "2 of 3 comparable sessions" in _progress(world)[-1]["text"]
    # Looking decides nothing: the trial goes on to its count.
    assert world.status().state == "observing" and world.process() == {}
    assert sum(m["text"].startswith("Trial started") for m in world.bot.api.sent) == 1
    world.session()
    passive_trial.record_smoke(world.registry, world.trial_id, True, "ok")
    assert len(world.checkins()) == 1


@pytest.mark.parametrize("choice", ["Keep", "Revert"])
def test_keep_or_revert_early_by_hand(world, choice):
    world.begin(sessions=5)
    applied = tree(world.home)
    world.session()
    _progress(world)
    world.bot.tap(choice)
    done = world.process()
    if choice == "Keep":
        assert done == {world.trial_id: "kept"}
        assert world.lifecycle() == Lifecycle.ADOPTED and tree(world.home) == applied
    else:
        assert done == {world.trial_id: "reverted"}
        assert world.lifecycle() == Lifecycle.REJECTED and tree(world.home) == world.before
    assert world.checkins() == []
    _progress(world)                                        # closed: no new card
    assert len([m for m in world.bot.api.sent
                if m["text"].startswith("ITV trial progress")]) == 1


def test_failed_early_keep_goes_on_counting(world):
    world.begin(sessions=2)
    _progress(world)
    rules = world.home / "agent-skills/global-rules/SHARED.md"
    applied = rules.read_text()
    rules.write_text("# Global rules\n")
    world.bot.tap("Keep")
    assert world.process() == {world.trial_id: "observing"}
    assert world.status().decision is None and world.lifecycle() == Lifecycle.TRIED
    rules.write_text(applied)
    world.session()
    world.session()
    assert len(world.checkins()) == 1


def test_sessions_during_a_refused_early_keep_still_count(world):
    world.begin(sessions=2)
    world.session()
    _progress(world)
    world.bot.tap("Keep")
    world.session()                                         # before `process` looks at the Keep
    rules = world.home / "agent-skills/global-rules/SHARED.md"
    rules.write_text("# Global rules\n")
    assert world.process() == {world.trial_id: "awaiting_decision"}
    assert world.status().observed == 2 and world.status().decision is None
    assert len(world.checkins()) == 1


# --- AC-7 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("choice", ["Keep", "Revert"])
def test_replays_keep_or_revert_safely(world, choice):
    world.begin(sessions=2)
    assert passive_trial.start_trial(world.registry, world.effect_key,
                                     now=world.clock()) == world.trial_id
    for session_id in ("a", "b", "a", "b", "c"):
        world.session(session_id)
    applied = tree(world.home)
    [card] = world.checkins()

    # Silence stays pending, however long.
    world.clock.advance(days=90)
    assert world.process() == {}
    assert world.status().state == "awaiting_decision"
    assert world.lifecycle() == Lifecycle.TRIED

    data = world.bot.button(choice)
    world.bot.api.tap(data, user=999)                       # not Dan
    world.bot.api.tap(data.replace(data.split(":")[2], "0" * 8))    # forged
    world.bot.run()
    assert world.status().state == "awaiting_decision"

    world.bot.api.tap(data)
    world.bot.api.tap(data)
    world.bot.api.tap(world.bot.button("Revert" if choice == "Keep" else "Keep"))
    world.bot.run()
    done = world.process()
    world.bot.api.tap(data)
    world.bot.run()
    assert world.process() == {}

    if choice == "Keep":
        assert done == {world.trial_id: "kept"}
        assert world.lifecycle() == Lifecycle.ADOPTED and tree(world.home) == applied
    else:
        assert done == {world.trial_id: "reverted"}
        assert world.lifecycle() == Lifecycle.REJECTED and tree(world.home) == world.before
    assert len(world.checkins()) == 1
    events = [e for e in world.registry._all("SELECT * FROM entity_event")]
    assert len(events) == 2


def test_keep_is_not_recorded_if_the_change_is_gone(world):
    world.begin(sessions=1)
    world.session()
    world.checkins()
    rules = world.home / "agent-skills/global-rules/SHARED.md"
    rules.write_text("# Global rules\n")
    world.bot.tap("Keep")
    assert world.process() == {world.trial_id: "awaiting_decision"}
    assert world.status().decision is None
    assert world.lifecycle() == Lifecycle.TRIED
    assert any("Keep not recorded" in m["text"] for m in world.bot.api.sent)


def test_stale_keep_and_undo_do_not_queue_messages(world):
    world.begin(sessions=1)
    world.session()
    world.checkins()
    world.bot.tap("Keep")
    stale_keep = passive_trial._load(world.registry, world.trial_id)
    with world.registry.transaction() as conn:
        conn.execute("UPDATE trial SET state = 'stopped' WHERE id = ?", (world.trial_id,))
    assert passive_trial._keep(world.registry, stale_keep, world.home, world.clock()) is None

    world.begin(plan=world.skill())
    for _ in range(world.status().target):
        world.session()
    world.checkins()
    world.bot.tap("Revert")
    stale_undo = passive_trial._load(world.registry, world.trial_id)
    with world.registry.transaction() as conn:
        conn.execute("UPDATE trial SET state = 'stopped' WHERE id = ?", (world.trial_id,))
    assert passive_trial._undo(world.registry, stale_undo, world.home, None, None,
                               world.clock()) is None
    world.bot.run()
    assert not any(
        m["text"].startswith(("Kept ", "Reverted ", "Trial stopped:"))
        or "Keep not recorded" in m["text"] or "restore is not verified" in m["text"]
        for m in world.bot.api.sent)


def test_unrelated_harness_does_not_stop_or_pollute_plugin_trial(world):
    world.begin(plan=world.plugin())
    wrong = world.session(harness="codex", startup_failure=True, issues=["codex crash"])
    assert wrong.comparable is False
    assert world.status().state == "observing"

    for _ in range(world.status().target):
        world.session(harness="claude")
    [card] = world.checkins()
    assert "Issues: none reported" in card["text"]
    assert "codex crash" not in card["text"]

    plugins_file = world.home / ".claude/plugins/installed_plugins.json"
    saved = plugins_file.read_text()
    plugins_file.write_text(json.dumps({"version": 2, "plugins": {}}))
    world.bot.tap("Keep")
    assert world.process() == {world.trial_id: "awaiting_decision"}
    assert world.status().decision is None
    assert world.lifecycle() == Lifecycle.TRIED

    plugins_file.write_text(saved)
    world.session(harness="claude", turns=0, startup_failure=True)
    assert world.process() == {world.trial_id: "stopped"}
    assert json.loads(plugins_file.read_text())["plugins"] == {}
    assert json.loads((world.home / ".claude/plugins/known_marketplaces.json").read_text()) == {}


def test_non_finite_metrics_and_bool_baseline_are_ignored(world):
    world.begin(sessions=1, baseline={"sample": True,
                                      "metrics": {"total_tokens": {"value": 1000, "better": "lower"}}})
    world.session(metrics={"total_tokens": float("nan"), "latency": float("inf")})
    [card] = world.checkins()
    assert "No baseline recorded" in card["text"]
    assert "improved" not in card["text"]
    assert "nan" not in card["text"].lower()
    assert "inf" not in card["text"].lower()


def test_keep_refuses_symlinked_target(world):
    world.begin(sessions=1)
    world.session()
    world.checkins()
    rules = world.home / "agent-skills/global-rules/SHARED.md"
    outside = world.home / "outside.md"
    outside.write_text(rules.read_text())
    rules.unlink()
    rules.symlink_to(outside)
    world.bot.tap("Keep")
    assert world.process() == {world.trial_id: "awaiting_decision"}
    assert world.status().decision is None
    assert world.lifecycle() == Lifecycle.TRIED


def test_revert_is_resumed_after_a_crash(world):
    world.begin(sessions=1)
    world.session()
    world.checkins()
    world.bot.tap("Revert")

    def die(argv, home):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        passive_trial.process(world.registry, home=world.home, run=die, now=world.clock())
    assert world.process() == {world.trial_id: "reverted"}
    assert tree(world.home) == world.before and world.lifecycle() == Lifecycle.REJECTED
