"""Retry restore for a change that could not be undone while being applied, and the wording of the
messages around it.

Offline and synthetic.    python3 -m pytest -n 0 tests/test_itv_recovery_button.py -v"""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402
from itv import approval, audit, passive_trial, proposal, workflow_change  # noqa: E402
from itv.telegram_workflow import build_consumer  # noqa: E402
from test_approval import CHAT, no_network  # noqa: E402,F401
from test_workflow_change import Crash, World, home, tree  # noqa: E402,F401

@pytest.fixture
def world(tmp_path, home):  # noqa: F811
    world = World(tmp_path, home)
    world.bot.consumer = build_consumer(world.registry, chat_id=CHAT, clock=world.clock,
                                        callbacks=itv_pilot.callbacks())
    world.toasts = []

    async def answer(callback_id, text):
        world.toasts.append(text)

    world.bot.api.answer = answer
    yield world
    world.registry.close()


def stuck(world):
    """An apply that fails after the target was edited meanwhile, so nothing can be undone."""
    plan = world.approve(world.rule())
    rules = world.home / "agent-skills/global-rules/SHARED.md"
    before = tree(world.home)

    def edited_meanwhile(argv, root):
        rules.write_text(rules.read_text() + "- A later edit.\n")
        return 1

    outcome = world.apply(plan, run=edited_meanwhile)
    assert outcome.state == workflow_change.RECOVERY, outcome.reason
    world.bot.run()
    return plan, outcome, rules, before


def retry(world):
    workflow_change.retry_restores(world.registry, home=world.home, now=world.clock())
    world.bot.run()


def recovery(world):
    return [m for m in world.bot.api.sent if m["text"].startswith("Needs your recovery decision")]


def state(world, outcome):
    return workflow_change.trace(world.registry, outcome.record["effect_key"])["state"]


def test_a_change_that_could_not_be_undone_offers_retry_restore(world):
    plan, _, _, _ = stuck(world)
    [message] = recovery(world)
    assert plan.title in message["text"] and "proposal:" not in message["text"]
    assert "~/agent-skills/global-rules/SHARED.md" in message["text"]
    assert "What you can do:" in message["text"] and "Retry restore" in message["text"]
    assert [label for row in message["buttons"] for label, _ in row] == ["Retry restore"]


def test_retry_is_refused_again_while_the_files_do_not_match(world):
    _, outcome, rules, _ = stuck(world)
    edited = rules.read_text()
    world.bot.tap("Retry restore")
    retry(world)
    assert state(world, outcome) == workflow_change.RECOVERY and rules.read_text() == edited
    assert len(recovery(world)) == 2                # said again, with its button
    retry(world)                                    # one restore per press
    assert len(recovery(world)) == 2
    world.bot.tap("Retry restore")
    retry(world)
    assert len(recovery(world)) == 3


def test_a_successful_retry_restores_and_lets_the_next_change_run(world):
    plan, outcome, rules, before = stuck(world)
    second = world.approve(world.skill())
    held = world.apply(second)
    assert held.state == workflow_change.PAUSED and plan.title in held.reason
    rules.write_text(plan.changes[0].before)
    world.bot.tap("Retry restore")
    world.bot.tap("Retry restore")                  # a second press before the pass
    retry(world)
    assert state(world, outcome) == workflow_change.RESTORED
    assert tree(world.home) == before
    assert sum(m["text"].startswith(f"Restored: {plan.title}") for m in world.bot.api.sent) == 1
    assert world.apply(second).state == workflow_change.APPLIED
    world.bot.run()
    assert f"Applied: {second.title}." in world.bot.api.sent[-1]["text"]


def test_a_tap_after_the_restore_changes_nothing(world):
    plan, outcome, rules, _ = stuck(world)
    rules.write_text(plan.changes[0].before)
    world.bot.tap("Retry restore")
    retry(world)
    world.bot.tap("Retry restore")
    assert "Nothing changed" in world.toasts[-1]
    retry(world)
    assert state(world, outcome) == workflow_change.RESTORED


def test_only_the_owners_chat_can_retry(world):
    _, outcome, rules, _ = stuck(world)
    edited = rules.read_text()
    world.bot.tap("Retry restore", user=CHAT + 1)
    retry(world)
    assert rules.read_text() == edited and len(recovery(world)) == 1


def test_the_pass_carries_out_the_press(world):
    plan, outcome, rules, before = stuck(world)
    rules.write_text(plan.changes[0].before)
    world.bot.tap("Retry restore")
    pilot = itv_pilot.Pass.__new__(itv_pilot.Pass)
    pilot.registry, pilot.home, pilot.now = world.registry, world.home, world.clock
    pilot.command_run = None
    pilot.retry_restores()
    assert state(world, outcome) == workflow_change.RESTORED and tree(world.home) == before


def test_what_changed_elsewhere_since_the_failure_does_not_hold_the_restore_back(world):
    """Dan may tap days later: his other work in the guarded places is his own by then."""
    plan, outcome, rules, _ = stuck(world)
    settings = world.home / ".claude/settings.json"
    other = world.home / "agent-skills/skills/other/SKILL.md"
    other.parent.mkdir()
    settings.write_text('{"model": "a"}')
    other.write_text("Another skill.\n")
    rules.write_text(plan.changes[0].before)
    world.bot.tap("Retry restore")
    retry(world)
    assert state(world, outcome) == workflow_change.RESTORED
    assert settings.read_text() == '{"model": "a"}' and other.read_text() == "Another skill.\n"


def test_what_the_failed_change_left_elsewhere_still_holds_the_restore_back(world):
    """The apply died after its command wrote outside the scope."""
    plan = world.approve(world.rule())
    before = tree(world.home)
    settings = world.home / ".claude/settings.json"

    def dies(argv, root):
        settings.write_text('{"left": "behind"}')
        raise Crash

    with pytest.raises(Crash):
        world.apply(plan, run=dies)
    outcome = world.apply(plan)
    assert outcome.state == workflow_change.RECOVERY
    world.bot.run()
    assert ".claude/settings.json" in recovery(world)[-1]["text"]
    for count in (2, 3):                            # a press alone never waves it through
        world.bot.tap("Retry restore")
        retry(world)
        assert state(world, outcome) == workflow_change.RECOVERY
        assert len(recovery(world)) == count
    settings.write_text("{}")
    world.bot.tap("Retry restore")
    retry(world)
    assert state(world, outcome) == workflow_change.RESTORED and tree(world.home) == before


def test_a_recovery_notice_sent_without_a_button_gets_one(world, monkeypatch):
    def plain(ctx, record):
        workflow_change._notify(ctx.registry, record["effect_key"], record["state"], "a change",
                                record["reason"])

    with monkeypatch.context() as patch:
        patch.setattr(workflow_change, "_offer", plain)
        stuck(world)
    assert not recovery(world)[0]["buttons"]
    retry(world)
    retry(world)
    assert len(recovery(world)) == 2 and recovery(world)[-1]["buttons"]


# --- the second part of a long card ----------------------------------------------------------

def test_every_later_part_of_a_card_names_the_change(world):
    plan = world.skill(body="A line of the new skill.\n" * 300)
    parts = approval.render_card(plan, 1, "persistent_apply", "2026-12-30T10:00:00Z")
    assert len(parts) > 1
    for part in parts:
        assert part == parts[0] or plan.title in part.split("\n")[0]
        assert len(part.encode("utf-16-le")) // 2 <= approval.PART_LIMIT


# --- the count of sessions that did not compare ----------------------------------------------

@pytest.mark.parametrize("others,words", [(0, "0 were not"), (1, "1 was not"), (2, "2 were not")])
def test_the_not_comparable_count_is_correct_english(world, others, words):
    from test_passive_trial import Trials
    trials = Trials(world.registry.path.parent / "trial", world.home)
    try:
        trials.begin(sessions=1)
        for _ in range(others):
            trials.session(origin="subagent")
        trials.session()
        [card] = trials.checkins()
        assert f"{words} comparable" in card["text"]
    finally:
        trials.registry.close()


# --- the expected benefit --------------------------------------------------------------------

def _benefit(*quotes):
    return proposal._describe({"alternatives": [], "findings": {
        "verdict": {"citations": [{"quote": q} for q in quotes]},
        "identity": {}}})["benefit"]


def test_a_heading_is_not_a_benefit():
    assert _benefit("# cedar-decline").startswith("No benefit is stated")
    assert _benefit().startswith("No benefit is stated")
    assert _benefit("# cedar-decline", "It keeps notes next to the code.") == (
        "Upstream says: It keeps notes next to the code.")


def _cited(page, *quotes, name="cedar-decline"):
    found = audit._citations({"summary_quotes": list(quotes)}, {"display_name": name}, "",
                             [("https://example.invalid/README.md", page)], "2026-12-27T00:00:00Z")
    return [c["quote"] for c in found]


def test_the_first_real_sentence_of_the_page_is_cited_instead_of_a_heading():
    page = ("# cedar-decline\n\n[![build](badge.svg)](ci)\n\n```sh\ncedar-decline run it now\n```\n\n"
            "It keeps notes\nnext to the code. A second sentence follows.\n")
    assert _cited(page) == ["It keeps notes next to the code."]
    assert _cited(page, "# cedar-decline") == ["It keeps notes next to the code."]
    named = page + "\nUse cedar-decline to decline a change politely.\n"
    assert _cited(named) == ["Use cedar-decline to decline a change politely."]


def test_a_page_with_only_a_heading_is_still_cited():
    assert _cited("# cedar-decline\n") == ["# cedar-decline"]
    assert _cited("Nothing about it here at all.\n", name="cedar-decline") == []


@pytest.mark.parametrize("text", ["A fast CLI for git diffs.", "It does one thing well."])
def test_a_short_sentence_is_a_benefit(text):
    assert _benefit(text) == f"Upstream says: {text}"


def test_a_page_of_opened_code_blocks_is_read_in_linear_time():
    page = "```x\n" * (audit.MAX_PAGE_CHARS // 5)
    start = time.perf_counter()
    assert _cited(page) == []
    assert time.perf_counter() - start < 10
