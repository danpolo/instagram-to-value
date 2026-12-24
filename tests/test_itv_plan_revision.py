"""A "change the plan" note becomes a new plan version, or one message saying why not (PLAN rev 7
§ Approval: a note that alters scope creates a new immutable version needing fresh approval).

Offline: the pilot's doubles (test_itv_pilot) and the real Telegram consumer. Notes are invented.
    python3 -m pytest tests/test_itv_plan_revision.py -v"""
from contextlib import contextmanager

import pytest

from itv import approval, change_plan, proposal
from itv.registry import Registry
from itv.telegram_workflow import build_consumer
from test_approval import (APPLY, CHAT, EVAL, Bot, Clock, bot, clock, decisions,  # noqa: F401
                           entity_id, evaluation, refused, registry, rule_plan)
from test_approval import home as rules_home  # noqa: F401
from test_itv_pilot import (SAVED, SKILL_NAME, Pilot, add_report, no_network,  # noqa: F401
                            report)
from test_workflow_change import Crash, home  # noqa: F401

MANIFESTS = ("claude", "codex", "agy", "agents")


@contextmanager
def chat(pilot):
    """Dan's side of the pilot chat for one consumer life."""
    with pilot.registry() as registry:
        bot_ = Bot.__new__(Bot)
        bot_.api = pilot.api
        bot_.consumer = build_consumer(registry, chat_id=CHAT, clock=pilot.clock,
                                       callbacks=approval.callbacks())
        bot_.consumer.recover()
        bot_.run()
        yield bot_


@pytest.fixture
def pilot(tmp_path, home):
    """One pass done: the card for the tidy-notes skill is queued."""
    found = Pilot(tmp_path, home, secrets=False)
    add_report(found.drive, "saved", report("saved", SAVED[:1]))
    assert found.run() == 0
    return found


def send_note(pilot, text):
    """Dan notes the newest card and picks Revise. Returns that card's Approve button."""
    with chat(pilot) as bot_:
        approve = bot_.button("Approve")
        bot_.note(text)
        bot_.tap("Revise the plan")
    return approve


def versions(pilot):
    return [(r["version"], r["decision"]) for r in
            pilot.rows("SELECT version, decision FROM approval ORDER BY id")]


def latest_plan(pilot):
    [row] = pilot.rows("SELECT plan_json FROM approval ORDER BY id DESC LIMIT 1")
    return change_plan.ChangePlan.from_json(row["plan_json"])


def activates(plan):
    return {c.path.rsplit("/", 1)[1].removesuffix(".txt") for c in plan.changes
            if "/active-skills/" in c.path}


def manifest(pilot, name):
    return (pilot.home / "agent-skills/config/active-skills" / f"{name}.txt").read_text()


def pass_and_new_messages(pilot):
    before = len(pilot.messages())
    assert pilot.run() == 0
    return pilot.messages()[before:]


# --- 1. a new version that reflects the note --------------------------------------------------

def test_a_note_limiting_harnesses_makes_a_new_narrower_version(pilot):
    approve = send_note(pilot, "Only for Claude Code, not every harness.")
    original = latest_plan(pilot)
    calls = len(pilot.cloud.outbound)

    said = pass_and_new_messages(pilot)

    assert versions(pilot) == [(1, "notes"), (2, "pending")]
    plan = latest_plan(pilot)
    assert activates(plan) == {"claude"} and activates(original) == set(MANIFESTS)
    assert "only Claude Code" in plan.title and set(plan.write_scope) < set(original.write_scope)
    assert any("ITV approval" in m and plan.title in m for m in said)
    assert len(pilot.cloud.outbound) == calls               # no model and no fetch

    with chat(pilot) as bot_:
        bot_.api.tap(approve)                               # the old card
        bot_.run()
    assert versions(pilot) == [(1, "notes"), (2, "pending")]
    assert pilot.run() == 0
    assert not (pilot.home / "agent-skills/skills" / SKILL_NAME).exists()

    with chat(pilot) as bot_:
        bot_.tap("Approve", "part")
    assert pilot.run() == 0
    assert (pilot.home / "agent-skills/skills" / SKILL_NAME / "SKILL.md").is_file()
    assert SKILL_NAME in manifest(pilot, "claude")
    assert all(SKILL_NAME not in manifest(pilot, m) for m in ("codex", "agy", "agents"))


def test_excluding_one_of_codex_and_agy_also_drops_the_shared_root(pilot):
    send_note(pilot, "not for agy")
    assert pilot.run() == 0

    assert activates(latest_plan(pilot)) == {"claude", "codex"}


def test_a_note_can_set_the_trial_length(pilot):
    send_note(pilot, "Please try it for 8 sessions")
    assert pilot.run() == 0

    plan = latest_plan(pilot)
    assert plan.trial.sessions == 8 and activates(plan) == set(MANIFESTS)
    assert versions(pilot) == [(1, "notes"), (2, "pending")]


def test_send_it_again_asks_about_the_same_plan_as_a_new_version(pilot):
    original = latest_plan(pilot)
    send_note(pilot, "Send it again.")
    assert pilot.run() == 0

    plan = latest_plan(pilot)
    assert versions(pilot) == [(1, "notes"), (2, "pending")]
    assert (plan.changes, plan.trial) == (original.changes, original.trial)


def test_a_manifest_edited_since_the_card_is_kept(pilot):
    path = pilot.home / "agent-skills/config/active-skills/claude.txt"
    path.write_text(path.read_text() + "added-meanwhile\n")
    send_note(pilot, "claude only")
    assert pilot.run() == 0

    [change] = [c for c in latest_plan(pilot).changes if c.path.endswith("claude.txt")]
    assert change.before == path.read_text() and "added-meanwhile" in change.after


@pytest.mark.parametrize("note, only, excluded, sessions", [
    ("Only for Claude Code, not every harness.", {"claude"}, set(), None),
    ("just codex and agy", {"codex", "agy"}, set(), None),
    ("Install it only for Claude.", {"claude"}, set(), None),
    ("Only install it in Claude Code", {"claude"}, set(), None),
    ("Make it Claude-only", {"claude"}, set(), None),
    ("Skip Codex; don't enable it for agy", None, {"codex", "agy"}, None),
    ("not for codex or antigravity", None, {"codex", "agy"}, None),
    ("claude only, but trial 12 sessions", {"claude"}, set(), 12),
    ("Make the trial 6 sessions.", None, set(), 6),
    ("8 sessions", None, set(), 8),
    ("keep it as is", None, set(), None),
])
def test_the_forms_a_note_can_take(note, only, excluded, sessions):
    found = proposal.read_note(note)

    assert (found.only, set(found.excluded), found.sessions) == (only, excluded, sessions)


# --- 3. anything else is refused whole --------------------------------------------------------

@pytest.mark.parametrize("note, why", [
    ("Also install the linter from the same author.", "linter"),
    ("Only for Claude, and drop the network step", "drop the network step"),
    ("Only for Cursor", "Cursor"),
    ("Don't only use it for Claude", "Don't"),
    ("Not every harness.", "every harness"),
    ("not 8 sessions", "not 8"),
    ("trial 80 sessions", "1 to 50"),
    ("trial 4 sessions, trial 9 sessions", "two trial lengths"),
    ("Only claude. Only codex.", "contradicts"),
    ("claude only, not for claude", "contradicts"),
    ("not for claude, codex, or agy", "nowhere"),
    ("claude only " * 200, "too long"),
    ("What does it cost?", "What does it cost"),
])
def test_an_unsupported_note_is_refused_in_one_message_and_nothing_is_applied(pilot, note, why):
    approve = send_note(pilot, note)

    said = pass_and_new_messages(pilot)

    [refusal] = said
    assert why in refusal and "Nothing was changed" in refusal
    assert versions(pilot) == [(1, "notes")]
    with chat(pilot) as bot_:
        bot_.api.tap(approve)
        bot_.run()
    assert versions(pilot) == [(1, "notes")] and pass_and_new_messages(pilot) == []
    assert not (pilot.home / "agent-skills/skills" / SKILL_NAME).exists()


def test_replying_to_a_refusal_tries_another_note(pilot):
    send_note(pilot, "Only for Cursor")
    assert pilot.run() == 0
    with chat(pilot) as bot_:
        question = bot_.api.sent[-1]
        assert question["force_reply"]
        bot_.api.message("only Claude Code", reply_to=question["id"])
        bot_.run()
    assert versions(pilot) == [(1, "notes")]                # the reply grants nothing

    assert pilot.run() == 0

    assert versions(pilot) == [(1, "notes"), (2, "pending")]
    assert activates(latest_plan(pilot)) == {"claude"}
    with chat(pilot) as bot_:
        bot_.api.message("only codex", reply_to=question["id"])     # a late second reply
        bot_.run()
    assert "Version 2 replaced" in pilot.api.sent[-1]["text"]
    assert pass_and_new_messages(pilot) == []


def test_a_note_never_widens_an_earlier_revision(pilot):
    send_note(pilot, "only Claude Code")
    assert pilot.run() == 0
    send_note(pilot, "only for codex")

    [refusal] = pass_and_new_messages(pilot)

    assert "cannot add" in refusal and "Codex" in refusal
    assert versions(pilot) == [(1, "notes"), (2, "notes")]


def test_a_harness_that_already_lists_the_skill_cannot_be_excluded(pilot):
    path = pilot.home / "agent-skills/config/active-skills/codex.txt"
    path.write_text(path.read_text() + f"{SKILL_NAME}\n")
    send_note(pilot, "claude only")

    [refusal] = pass_and_new_messages(pilot)

    assert "already" in refusal and versions(pilot) == [(1, "notes")]


def test_an_entry_no_longer_shortlisted_is_refused(pilot):
    send_note(pilot, "claude only")
    with pilot.registry() as reg, reg.transaction() as conn:
        conn.execute("UPDATE audit SET disposition = 'no_action'")

    [refusal] = pass_and_new_messages(pilot)

    assert "shortlist" in refusal and versions(pilot) == [(1, "notes")]


def test_a_skill_installed_meanwhile_is_refused(pilot):
    send_note(pilot, "claude only")
    folder = pilot.home / "agent-skills/skills" / SKILL_NAME
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("mine\n")

    [refusal] = pass_and_new_messages(pilot)

    assert "already exists" in refusal and (folder / "SKILL.md").read_text() == "mine\n"


# --- 4. replay --------------------------------------------------------------------------------

@pytest.mark.parametrize("note", ["claude only", "Only for Cursor"])
def test_an_interrupted_revision_is_done_once(pilot, monkeypatch, note):
    send_note(pilot, note)
    real = Registry.settle_intent

    def dies(self, key, state, result=None):
        if key.startswith(approval.REVISION_KIND):
            raise Crash()
        return real(self, key, state, result)

    before = pilot.messages()
    monkeypatch.setattr(Registry, "settle_intent", dies)
    with pytest.raises(Crash):
        pilot.run()
    assert pilot.messages() == before and versions(pilot) == [(1, "notes")]
    monkeypatch.setattr(Registry, "settle_intent", real)

    for _ in range(3):
        assert pilot.run() == 0
    with chat(pilot):
        pass
    sent = len(pilot.api.sent)
    assert pilot.run() == 0
    with chat(pilot):
        pass

    assert len(pilot.api.sent) == sent
    assert len(versions(pilot)) == (2 if note == "claude only" else 1)
    [done] = _intents(pilot, approval.REVISION_KIND)
    assert done["state"] == "done"


def _intents(pilot, kind):
    with pilot.registry() as reg:
        return reg.intents(kind=kind)


def test_a_failing_revision_is_told_once_and_retried(pilot, monkeypatch):
    send_note(pilot, "claude only")
    real = proposal.revise_plan
    monkeypatch.setattr(proposal, "revise_plan", lambda *a, **k: 1 / 0)

    assert pilot.run() == 1
    assert pilot.run() == 1
    assert sum("revision" in m and "ZeroDivisionError" in m for m in pilot.messages()) == 1

    monkeypatch.setattr(proposal, "revise_plan", real)
    assert pilot.run() == 0
    assert versions(pilot) == [(1, "notes"), (2, "pending")]


# --- other plan kinds and scopes --------------------------------------------------------------

def test_a_note_closes_both_scopes_and_both_are_asked_again(rules_home, registry, clock, bot,
                                                            entity_id):
    plan = rule_plan(rules_home, entity_id, evaluation=evaluation())
    approval.propose(registry, plan, now=clock())
    bot.run()
    other = bot.button("Approve", "PERSISTENT APPLY")
    bot.note("trial 6 sessions", "PRIVILEGED EVALUATION")
    bot.tap("Revise the plan")
    assert decisions(registry) == [(1, EVAL, "notes"), (1, APPLY, "notes")]
    bot.api.tap(other)
    bot.run()
    refused(registry, clock, plan, APPLY)

    outcome = proposal.revise(registry, registry.intents(kind=approval.REVISION_KIND),
                              home=rules_home, now=clock())

    assert outcome == "revised"
    assert decisions(registry)[2:] == [(2, EVAL, "pending"), (2, APPLY, "pending")]


def test_a_rule_plan_has_no_harness_choice(rules_home, registry, clock, bot, entity_id):
    plan = rule_plan(rules_home, entity_id)
    approval.propose(registry, plan, now=clock())
    bot.run()
    bot.note("claude only")
    bot.tap("Revise the plan")

    outcome = proposal.revise(registry, registry.intents(kind=approval.REVISION_KIND),
                              home=rules_home, now=clock())

    assert outcome == "refused" and decisions(registry) == [(1, APPLY, "notes")]


def test_a_note_on_a_version_already_replaced_says_so(rules_home, registry, clock, bot,
                                                      entity_id):
    plan = rule_plan(rules_home, entity_id)
    approval.propose(registry, plan, now=clock())
    bot.run()
    bot.note("trial 6 sessions")
    bot.tap("Revise the plan")
    approval.propose(registry, plan, now=clock())           # v2 from elsewhere

    outcome = proposal.revise(registry, registry.intents(kind=approval.REVISION_KIND),
                              home=rules_home, now=clock())

    assert outcome == "replaced" and decisions(registry)[-1] == (2, APPLY, "pending")
    assert "Version 2" in registry.intents(kind="telegram_send")[-1]["payload"]["text"]


@pytest.mark.parametrize("note, outcome", [("claude only", "revised"),
                                           ("not for claude", "refused")])
def test_a_plugin_reaches_only_claude(rules_home, registry, clock, bot, entity_id, note, outcome):
    market = '{"name": "acme-market", "plugins": [{"name": "tidy", "source": "./plugin"}]}'
    commit = "b2" * 20
    url = f"https://raw.githubusercontent.com/acme/tidy/{commit}/.claude-plugin/marketplace.json"
    plan = change_plan.plugin_install(
        plan_id="proposal:1", entity_id=entity_id, title="Install the tidy plugin",
        benefit="Tidier.", alternatives=("Keep the current setup",),
        trial=change_plan.Trial(4, ("It works",)), plugin="tidy", repo="acme/tidy",
        commit=commit, home=rules_home,
        marketplace=change_plan.Verified(market, change_plan.digest(market), url, "2026-12-15"))
    approval.propose(registry, plan, now=clock())
    bot.run()
    bot.note(note)
    bot.tap("Revise the plan")

    assert proposal.revise(registry, registry.intents(kind=approval.REVISION_KIND),
                           home=rules_home, now=clock()) == outcome
