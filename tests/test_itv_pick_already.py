"""Dan picks a tool he already tried, adopted or rejected: he is asked first whether to check again.

All data is invented and offline."""
import asyncio
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402
from itv import audit  # noqa: E402
from itv.records import Lifecycle  # noqa: E402
from itv.telegram_workflow import build_consumer  # noqa: E402
from test_approval import CHAT, Api  # noqa: E402
from test_audit import (NOW, PROFILE, Web, post_of, reg, repo_pages,  # noqa: E402,F401
                        repo_search, rows)

README = "# oak-tool\noak-tool is a Claude Code plugin that keeps notes on Linux and macOS.\n"
ANSWER = {"summary_quotes": [README.splitlines()[1]], "claim_quotes": [], "risk_quotes": [],
          "overlaps": [], "alternatives": []}
USED = [Lifecycle.ADOPTED, Lifecycle.REJECTED, Lifecycle.TRIED]


def web():
    return Web(repo_pages("oak-tool", README), repo_search("oak-tool"), {"oak-tool": ANSWER})


class Chat:
    """Dan's chat: the consumer over a fake transport, and the pass's two pick steps."""

    def __init__(self, reg):
        self.reg, self.api, self.now = reg, Api(), NOW
        self.consumer = build_consumer(reg, chat_id=CHAT, clock=lambda: self.now)

    def poll(self):
        asyncio.run(self.consumer.poll_once(self.api, timeout=0))

    def tap(self, data):
        self.api.tap(data)
        self.poll()

    def pick(self, post_id, entity_id):
        self.tap(f"pick:{post_id}:{entity_id}")

    def offer(self, post_id, *entity_ids):
        self.reg.add_intent(f"picklist:{post_id}:x", "listicle_picklist",
                            {"post_id": post_id, "entity_ids": list(entity_ids)})
        self.poll()

    def texts(self):
        return [r["text"] for r in rows(self.reg, "SELECT json_extract(payload_json, '$.text')"
                " AS text FROM outbox WHERE kind = 'telegram_send' ORDER BY id")]

    def buttons(self):
        """{label: data} of the newest question."""
        for intent in reversed(self.reg.intents(kind="telegram_send")):
            found = dict(b for row in intent["payload"]["buttons"] for b in row)
            if "Check again" in found:
                return found

    def pass_(self, found=None, *, after=timedelta(hours=1)):
        """One hourly pass, as far as picks go. Returns (routes, outcomes)."""
        found = found or web()
        self.now += after
        outcomes = audit.run_requests(self.reg, routes=found, profile_text=PROFILE, now=self.now)
        run = itv_pilot.Pass(
            self.reg, Path("/nonexistent"), secrets=None, drive_run=None, routes=None,
            now=lambda: self.now, usage=None, home=None, command_run=None, isolation=None,
            probe=None, host=None)
        run.announce_picks()
        self.poll()
        return found, outcomes


def requests(reg):
    return reg.intents(kind="audit_request")


def audits(reg):
    return rows(reg, "SELECT id FROM audit")


@pytest.fixture
def chat(reg):
    return Chat(reg)


def tool(reg, chat, *, ordinal=901, name="oak-tool", checked=True, status=Lifecycle.REJECTED):
    """A tool offered on a pick list, then used. Returns (post id, entity id)."""
    post_id = post_of(reg, name, ordinal=ordinal)
    if checked:
        audit.audit_post(reg, post_id, routes=web(), profile_text=PROFILE, now=NOW)
    entity_id = reg.find_entity(name, "tool")["id"]
    chat.offer(post_id, entity_id)
    if status != Lifecycle.UNTRIED:
        reg.set_lifecycle(entity_id, status, actor="t", reason="test", at=NOW)
    return post_id, entity_id


@pytest.mark.parametrize("status", USED)
def test_picking_a_used_tool_asks_first(reg, chat, status):
    post_id, entity_id = tool(reg, chat, status=status)
    before = chat.texts()

    chat.pick(post_id, entity_id)

    [text] = chat.texts()[len(before):]
    assert text == (
        f"oak-tool: already {status.lower()} (15 Dec 2026).\n"
        "Last check 15 Dec 2026: shortlist. verified upstream, fits the current setup, no "
        "counter-claim\nCheck it again?")
    assert list(chat.buttons()) == ["Check again", "Leave it"]
    assert requests(reg) == []
    found, outcomes = chat.pass_()
    assert (found.calls, outcomes) == (0, [])


def test_a_tool_never_checked_says_so(reg, chat):
    post_id, entity_id = tool(reg, chat, checked=False)

    chat.pick(post_id, entity_id)

    assert "No earlier check on record." in chat.texts()[-1]


def test_check_again_does_a_new_check(reg, chat):
    post_id, entity_id = tool(reg, chat)
    chat.pick(post_id, entity_id)
    count = len(audits(reg))

    chat.tap(chat.buttons()["Check again"])
    assert chat.texts()[-1] == "Queued for a new check: oak-tool. It stays rejected."
    found, [outcome] = chat.pass_()          # an hour later: nothing is stale yet

    assert (outcome.status, outcome.trigger) == ("researched", "revisit")
    assert found.prompts and len(audits(reg)) == count + 1
    assert chat.texts()[-1].startswith("Researched your pick oak-tool: no action")
    assert reg.get_entity(entity_id)["lifecycle"] == Lifecycle.REJECTED
    assert rows(reg, "SELECT id FROM approval") == []


def test_check_again_on_a_tool_never_checked(reg, chat):
    post_id, entity_id = tool(reg, chat, checked=False)
    chat.pick(post_id, entity_id)
    chat.tap(chat.buttons()["Check again"])

    found, [outcome] = chat.pass_()

    assert outcome.status == "researched" and found.prompts


def test_leave_it_ends_the_pick(reg, chat):
    post_id, entity_id = tool(reg, chat)
    chat.pick(post_id, entity_id)
    count = len(audits(reg))

    chat.tap(chat.buttons()["Leave it"])

    assert chat.texts()[-1] == "Left it: oak-tool stays rejected. Nothing was checked."
    said = chat.texts()
    for _ in range(2):
        found, outcomes = chat.pass_()
        assert (found.calls, outcomes) == (0, [])
    assert (chat.texts(), len(audits(reg)), requests(reg)) == (said, count, [])
    assert reg.get_entity(entity_id)["lifecycle"] == Lifecycle.REJECTED


def test_an_open_question_is_not_repeated_and_blocks_nothing(reg, chat):
    post_id, entity_id = tool(reg, chat)
    chat.pick(post_id, entity_id)
    other, other_id = tool(reg, chat, ordinal=902, name="elm-tool", checked=False,
                           status=Lifecycle.UNTRIED)
    chat.pick(post_id, entity_id)                       # the same list again
    said = chat.texts()

    chat.pick(other, other_id)
    chat.pass_(Web())

    assert said.count(said[-1]) == 1
    assert [i["payload"]["entity_id"] for i in requests(reg)] == [other_id]
    assert sum("Check it again?" in t for t in chat.texts()) == 1


def test_a_second_post_does_not_ask_twice(reg, chat):
    post_id, entity_id = tool(reg, chat)
    later = post_of(reg, "oak-tool", ordinal=902)
    chat.offer(later, entity_id)
    chat.pick(post_id, entity_id)

    chat.pick(later, entity_id)

    assert sum("Check it again?" in t for t in chat.texts()) == 1


@pytest.mark.parametrize("first", ["Check again", "Leave it"])
def test_a_second_tap_changes_nothing(reg, chat, first):
    post_id, entity_id = tool(reg, chat)
    chat.pick(post_id, entity_id)
    buttons = chat.buttons()
    chat.tap(buttons[first])
    said, queued = chat.texts(), requests(reg)

    for data in buttons.values():
        chat.tap(data)

    assert (chat.texts(), requests(reg)) == (said, queued)
    chat.pass_()
    for data in buttons.values():                       # and after the check ran
        chat.tap(data)
    assert len(requests(reg)) == len(queued)


def test_two_questions_queue_one_check(reg, chat):
    post_id, entity_id = tool(reg, chat)
    later = post_of(reg, "oak-tool", ordinal=902)
    chat.offer(later, entity_id)
    chat.pick(post_id, entity_id)
    old = chat.buttons()
    chat.tap(old["Check again"])

    chat.pick(later, entity_id)
    chat.tap(old["Check again"])

    assert len(requests(reg)) == 1
    assert sum("Check it again?" in t for t in chat.texts()) == 1


def test_an_old_message_after_a_lifecycle_change_does_nothing(reg, chat):
    post_id, entity_id = tool(reg, chat)
    chat.pick(post_id, entity_id)
    old = chat.buttons()
    reg.set_lifecycle(entity_id, Lifecycle.ADOPTED, actor="t", reason="test", at=NOW)

    chat.tap(old["Check again"])

    assert requests(reg) == []
    chat.pick(post_id, entity_id)                       # picking again asks about today's state
    assert "already adopted" in chat.texts()[-1]
    chat.tap(old["Check again"])
    assert requests(reg) == []
    chat.tap(chat.buttons()["Check again"])
    assert len(requests(reg)) == 1


def test_an_expired_question_does_nothing(reg, chat):
    post_id, entity_id = tool(reg, chat)
    chat.pick(post_id, entity_id)
    chat.now += timedelta(days=15)

    chat.tap(chat.buttons()["Check again"])

    assert requests(reg) == []


@pytest.mark.parametrize("data", ["used:", "used:x:y:z:yes", "used:1:1:1:maybe",
                                  "used:999:1:1:yes"])
def test_a_broken_button_does_nothing(reg, chat, data):
    post_id, entity_id = tool(reg, chat)
    chat.pick(post_id, entity_id)
    said = chat.texts()

    chat.tap(data)

    assert (chat.texts(), requests(reg)) == (said, [])


def test_a_pick_queued_before_it_was_used_asks_in_the_pass(reg, chat):
    post_id, entity_id = tool(reg, chat, status=Lifecycle.UNTRIED)
    chat.pick(post_id, entity_id)
    reg.set_lifecycle(entity_id, Lifecycle.TRIED, actor="t", reason="test", at=NOW)

    found, outcomes = chat.pass_()

    assert (found.calls, outcomes) == (0, [])
    assert "already tried" in chat.texts()[-1] and list(chat.buttons()) == [
        "Check again", "Leave it"]
    said = chat.texts()
    chat.tap(chat.buttons()["Leave it"])
    reg.set_lifecycle(entity_id, Lifecycle.ADOPTED, actor="t", reason="test", at=NOW)
    chat.pass_()
    assert chat.texts() == said + ["Left it: oak-tool stays tried. Nothing was checked."]


def test_an_untried_tool_on_the_same_list_goes_on_as_before(reg, chat):
    post_id = post_of(reg, "oak-tool", "elm-tool", ordinal=901)
    used, untried = (reg.find_entity(n, "tool")["id"] for n in ("oak-tool", "elm-tool"))
    chat.offer(post_id, used, untried)
    reg.set_lifecycle(used, Lifecycle.REJECTED, actor="t", reason="test", at=NOW)

    chat.pick(post_id, used)
    chat.pick(post_id, untried)

    assert chat.texts()[-1] == "Queued for research: elm-tool"
    assert [i["key"] for i in requests(reg)] == [f"audit_request:{post_id}:{untried}"]
