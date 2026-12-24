"""An approval request Dan did not answer in time can be asked for again with one tap (ITV-EXPIRED-
REASK). A tap records a request and grants nothing; the next pass sends a new version or says why.

Offline: the pilot's doubles (test_itv_pilot) and the real Telegram consumer. All text is invented.
    python3 -m pytest tests/test_itv_expired_reask.py -v"""
import json

import pytest

from itv import approval, proposal
from test_approval import (APPLY, CHAT, EVAL, bot, clock, decisions, entity_id,  # noqa: F401
                           evaluation, registry, rule_plan)
from test_approval import home as rules_home  # noqa: F401
from test_itv_pilot import (SAVED, SKILL_NAME, Pilot, add_report, no_network,  # noqa: F401
                            report)
from test_itv_plan_revision import (activates, chat, latest_plan, manifest,  # noqa: F401
                                    pass_and_new_messages, send_note, versions)
from test_workflow_change import home  # noqa: F401

AGAIN = "Ask again"


@pytest.fixture
def pilot(tmp_path, home):
    """One pass done: the card for the tidy-notes skill is queued."""
    found = Pilot(tmp_path, home, secrets=False)
    add_report(found.drive, "saved", report("saved", SAVED[:1]))
    assert found.run() == 0
    return found


def lapse(pilot):
    """Dan sees the card, does not answer, and the next pass reports it expired."""
    with chat(pilot) as bot_:
        card = bot_.button("Approve")
    pilot.clock.advance(days=8)
    pilot.run()
    with chat(pilot) as bot_:
        data = bot_.button(AGAIN)
    return card, data


def tap(pilot, data, **kwargs):
    with chat(pilot) as bot_:
        bot_.api.tap(data, **kwargs)
        bot_.run()


def requests(pilot):
    with pilot.registry() as reg:
        return reg.intents(kind=approval.AGAIN_KIND)


def installed(pilot):
    return (pilot.home / "agent-skills/skills" / SKILL_NAME).exists()


def notices(pilot):
    return [m for m in pilot.messages() if "expired without an answer" in m]


# --- 1. one tap brings it back ----------------------------------------------------------------

def test_the_expiry_message_has_the_button_and_a_tap_grants_nothing(pilot):
    card, data = lapse(pilot)
    assert len(notices(pilot)) == 1

    tap(pilot, data)

    assert versions(pilot) == [(1, "pending")] and not installed(pilot)
    assert len(requests(pilot)) == 1
    assert "Nothing is granted" in pilot.api.sent[-1]["text"]


def test_the_next_pass_sends_a_new_version_with_its_own_card(pilot):
    card, data = lapse(pilot)
    original = latest_plan(pilot)
    tap(pilot, data)
    calls = len(pilot.cloud.outbound)

    said = pass_and_new_messages(pilot)

    assert versions(pilot) == [(1, "pending"), (2, "pending")]
    plan = latest_plan(pilot)
    assert plan.changes == original.changes and plan.trial == original.trial
    assert "asked again" in plan.title
    assert any("ITV approval" in m and plan.title in m for m in said)
    assert len(pilot.cloud.outbound) == calls               # no model and no fetch
    assert requests(pilot)[0]["state"] == "done" and not installed(pilot)

    tap(pilot, card)                                        # the old card
    assert not installed(pilot) and versions(pilot)[-1] == (2, "pending")
    with chat(pilot) as bot_:
        bot_.tap("Approve", "part")
    assert pilot.run() == 0
    assert installed(pilot)


def test_it_can_lapse_and_be_brought_back_again(pilot):
    tap(pilot, lapse(pilot)[1])
    pilot.run()
    _, data = lapse(pilot)
    assert len(notices(pilot)) == 2
    tap(pilot, data)
    pilot.run()

    assert [v for v, _ in versions(pilot)] == [1, 2, 3]
    assert latest_plan(pilot).title.count("asked again") == 1


def test_a_narrowed_plan_comes_back_as_narrow(pilot):
    send_note(pilot, "claude only")
    pilot.run()
    _, data = lapse(pilot)
    tap(pilot, data)
    pilot.run()

    assert [v for v, _ in versions(pilot)] == [1, 2, 3]
    assert activates(latest_plan(pilot)) == {"claude"}


def test_a_manifest_edited_meanwhile_is_kept(pilot):
    _, data = lapse(pilot)
    path = pilot.home / "agent-skills/config/active-skills/claude.txt"
    path.write_text(path.read_text() + "added-meanwhile\n")
    tap(pilot, data)
    pilot.run()

    [change] = [c for c in latest_plan(pilot).changes if c.path.endswith("claude.txt")]
    assert change.before == manifest(pilot, "claude") and "added-meanwhile" in change.after


# --- 1. or says why it cannot -----------------------------------------------------------------

def _install_meanwhile(pilot):
    folder = pilot.home / "agent-skills/skills" / SKILL_NAME
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("mine\n")


def _drop_from_shortlist(pilot):
    with pilot.registry() as reg, reg.transaction() as conn:
        conn.execute("UPDATE audit SET disposition = 'no_action'")


def _decide_the_entry(pilot):
    [row] = pilot.rows("SELECT entity_id FROM approval")
    with pilot.registry() as reg:
        reg.set_lifecycle(row["entity_id"], "Rejected", actor="test", reason="decided meanwhile")


def _move_the_source(pilot, repo_url="https://github.com/acme/elsewhere"):
    with pilot.registry() as reg, reg.transaction() as conn:
        for row in conn.execute("SELECT id, findings_json FROM audit").fetchall():
            findings = json.loads(row["findings_json"])
            findings["identity"]["repo_url"] = repo_url
            conn.execute("UPDATE audit SET findings_json = ? WHERE id = ?",
                         (json.dumps(findings), row["id"]))


def _move_off_github(pilot):
    _move_the_source(pilot, "https://gitlab.com/acme/elsewhere")


def _lose_the_repository(pilot):
    _move_the_source(pilot, None)


@pytest.mark.parametrize("change, why", [
    (_install_meanwhile, "already exists"),
    (_drop_from_shortlist, "shortlist"),
    (_decide_the_entry, "tried or decided"),
    (_move_the_source, "different repository"),
    (_move_off_github, "different repository"),
    (_lose_the_repository, "different repository"),
])
def test_a_request_that_cannot_be_made_says_why_once(pilot, change, why):
    _, data = lapse(pilot)
    tap(pilot, data)
    change(pilot)

    said = pass_and_new_messages(pilot)

    [refusal] = [m for m in said if "Not asked again" in m]
    assert why in refusal and "Nothing was changed" in refusal
    assert versions(pilot) == [(1, "pending")] and requests(pilot)[0]["state"] == "done"
    tap(pilot, data)                                        # and tapping again changes nothing
    assert pass_and_new_messages(pilot) == []


def test_a_failure_leaves_the_request_waiting(pilot, monkeypatch):
    _, data = lapse(pilot)
    tap(pilot, data)
    real = proposal.revise_plan
    monkeypatch.setattr(proposal, "revise_plan", lambda *a, **k: 1 / 0)

    assert pilot.run() == 1
    assert versions(pilot) == [(1, "pending")] and requests(pilot)[0]["state"] == "pending"

    monkeypatch.setattr(proposal, "revise_plan", real)
    pilot.run()
    assert [v for v, _ in versions(pilot)] == [1, 2]


# --- 2. nothing is asked without a tap, and a stale tap does nothing --------------------------

def test_nothing_is_asked_again_without_a_tap(pilot):
    lapse(pilot)
    for _ in range(3):
        pilot.run()

    assert versions(pilot) == [(1, "pending")] and requests(pilot) == []
    assert len(notices(pilot)) == 1


def test_a_declined_request_gets_no_button(pilot):
    with chat(pilot) as bot_:
        bot_.tap("Decline")
    pilot.clock.advance(days=8)
    pilot.run()

    assert notices(pilot) == []


def test_a_second_tap_changes_nothing(pilot):
    _, data = lapse(pilot)
    tap(pilot, data)
    sent = len(pilot.api.sent)
    tap(pilot, data)
    assert len(requests(pilot)) == 1 and len(pilot.api.sent) == sent

    pilot.run()
    tap(pilot, data)                                        # now a newer version exists
    pilot.run()

    assert [v for v, _ in versions(pilot)] == [1, 2] and len(requests(pilot)) == 1


def test_a_tap_on_an_old_version_changes_nothing(pilot):
    _, old = lapse(pilot)
    tap(pilot, old)
    pilot.run()
    _, new = lapse(pilot)

    tap(pilot, old)
    pilot.run()

    assert [v for v, _ in versions(pilot)] == [1, 2] and len(requests(pilot)) == 1
    assert new != old


def test_only_dan_may_ask_again(pilot):
    _, data = lapse(pilot)

    tap(pilot, data, user=CHAT + 1)

    assert requests(pilot) == []


@pytest.mark.parametrize("forge", [
    lambda data: data.replace(":again", "0:again"),                     # wrong hash
    lambda data: "apr:999:" + data.split(":", 2)[2],                    # unknown request
])
def test_a_forged_button_records_nothing(pilot, forge):
    _, data = lapse(pilot)

    tap(pilot, forge(data))

    assert requests(pilot) == []


def test_a_request_still_open_cannot_be_asked_again(pilot):
    with chat(pilot) as bot_:
        prefix = bot_.button("Approve").removesuffix(":yes")

    tap(pilot, f"{prefix}:again")

    assert requests(pilot) == []


# --- 3. reported as expired before this change ------------------------------------------------

def test_a_request_reported_before_this_change_still_gets_the_button(pilot):
    with chat(pilot):
        pass
    pilot.clock.advance(days=8)
    [row] = pilot.rows("SELECT id, plan_id, version FROM approval")
    with pilot.registry() as reg:           # what the earlier code queued, under its own key
        reg.add_intent(f"tg:pilot:expired:{row['id']}", "telegram_send",
                       {"text": "The request expired without an answer.", "buttons": []})
    pilot.run()
    pilot.run()

    with chat(pilot) as bot_:
        data = bot_.button(AGAIN)
    assert sum(label == AGAIN for m in pilot.api.sent for r in m["buttons"] for label, _ in r) == 1
    tap(pilot, data)
    pilot.run()
    assert [v for v, _ in versions(pilot)] == [1, 2]


# --- 4. one card at a time --------------------------------------------------------------------

def test_the_request_waits_while_another_card_is_open(pilot):
    _, data = lapse(pilot)
    with pilot.registry() as reg:
        [row] = approval.latest(reg, latest_plan(pilot).plan_id)
        other = rule_plan(pilot.home, row["entity_id"])
        approval.propose(reg, other, now=pilot.clock())
    tap(pilot, data)
    assert "already open" in pilot.api.sent[-1]["text"]

    pilot.run()
    assert len(versions(pilot)) == 2 and requests(pilot)[0]["state"] == "pending"

    with chat(pilot) as bot_:
        bot_.tap("Decline", other.title)
    pilot.run()
    assert len(versions(pilot)) == 3 and requests(pilot)[0]["state"] == "done"


# --- other plan kinds and scopes --------------------------------------------------------------

def _expired_taps(registry, clock, bot, plan):
    approval.propose(registry, plan, now=clock())
    bot.run()
    clock.advance(days=8)


def test_a_rule_that_no_longer_applies_is_refused(rules_home, registry, clock, bot, entity_id):
    plan = rule_plan(rules_home, entity_id)
    approval.propose(registry, plan, now=clock())
    path = rules_home / "agent-skills/global-rules/SHARED.md"
    path.write_text(path.read_text() + "- Changed meanwhile.\n")
    clock.advance(days=8)
    registry.add_intent("approval_again:x", approval.AGAIN_KIND,
                        {"plan_id": plan.plan_id, "version": 1, "scope": APPLY})

    outcome = proposal.ask_anew(registry, registry.intents(kind=approval.AGAIN_KIND)[0],
                                home=rules_home, now=clock())

    assert outcome == "refused" and decisions(registry) == [(1, APPLY, "pending")]
    assert "SHARED.md" in registry.intents(kind="telegram_send")[-1]["payload"]["text"]


def test_a_plugin_whose_marketplace_is_now_configured_is_refused(rules_home, registry, clock,
                                                                 entity_id):
    from itv import change_plan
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
    (rules_home / ".claude/plugins/known_marketplaces.json").write_text('{"acme-market": {}}')
    registry.add_intent("approval_again:x", approval.AGAIN_KIND,
                        {"plan_id": plan.plan_id, "version": 1, "scope": APPLY})

    outcome = proposal.ask_anew(registry, registry.intents(kind=approval.AGAIN_KIND)[0],
                                home=rules_home, now=clock())

    assert outcome == "refused"
    assert "already configured" in registry.intents(kind="telegram_send")[-1]["payload"]["text"]


def test_both_expired_scopes_make_one_request(rules_home, registry, clock, bot, entity_id):
    plan = rule_plan(rules_home, entity_id, evaluation=evaluation())
    _expired_taps(registry, clock, bot, plan)
    for row in approval.latest(registry, plan.plan_id):
        [[(label, data)]] = approval.again_buttons(registry, row)
        bot.api.tap(data)
        bot.run()

    assert len(registry.intents(kind=approval.AGAIN_KIND)) == 1
    assert [d for _, _, d in decisions(registry)] == ["pending", "pending"]


def test_a_declined_scope_withholds_the_button_from_the_other(rules_home, registry, clock, bot,
                                                              entity_id):
    plan = rule_plan(rules_home, entity_id, evaluation=evaluation())
    approval.propose(registry, plan, now=clock())
    bot.run()
    bot.tap("Decline", "PERSISTENT APPLY")
    clock.advance(days=8)
    eval_row = next(r for r in approval.latest(registry, plan.plan_id) if r["scope"] == EVAL)

    assert approval.again_buttons(registry, eval_row) == ()
    bot.api.tap(f"apr:{eval_row['id']}:{eval_row['plan_hash'][:8]}:again")
    bot.run()
    assert registry.intents(kind=approval.AGAIN_KIND) == []
