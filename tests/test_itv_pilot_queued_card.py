"""A shortlisted tool does not go quiet while another tool's card waits for an answer.

Offline and synthetic, with the doubles of the proposal tests.
    python3 -m pytest tests/test_itv_pilot_queued_card.py -v"""
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402

from itv import proposal  # noqa: E402
from itv.records import parse_post_url  # noqa: E402
from test_proposal import (NOW, SKILL_REPO, Web, approvals, audited, home,  # noqa: E402,F401
                           messages, no_network, registry, rechecked)

LINE = ("Second Tool looked worth trying. Its install card comes after the one for Tidy Notes "
        "is answered or expires. Nothing was changed.")


def propose(registry, home, web=None, *, now=NOW, backlog_until=None):
    """The proposals step of one pass, as a fresh process would run it."""
    run = itv_pilot.Pass(registry, None, secrets=None, drive_run=None,
                         routes=web or Web(SKILL_REPO), now=lambda: now, usage=None, home=home,
                         command_run=None, isolation=None, probe=None, host=None)
    run.backlog_until = backlog_until
    run.propose()
    assert run.failed == 0
    return run


def card_open(registry, home):
    """Tidy Notes has the one open card; returns the messages that are its card."""
    saved(registry, ordinal=1)
    propose(registry, home)
    assert len(approvals(registry)) == 1
    return messages(registry)


def saved(registry, *, ordinal, **kwargs):
    """A shortlisted tool that a post he saved names."""
    entity = audited(registry, **kwargs)
    key = parse_post_url(f"https://www.instagram.com/reel/CODE{ordinal:07d}/")
    post = registry.upsert_post(key, seen_at=NOW, selected=True).id
    registry.link_save(entity, post)
    return entity


def new_messages(registry, before):
    return messages(registry)[len(before):]


def test_a_tool_that_would_get_a_card_is_told_it_waits_once(registry, home):
    before = card_open(registry, home)
    held = approvals(registry)
    saved(registry, ordinal=2, name="Second Tool")

    for hours in (1, 2, 30):
        propose(registry, home, now=NOW + timedelta(hours=hours))

    assert new_messages(registry, before) == [LINE]
    assert approvals(registry) == held


def test_the_queued_tool_is_not_fetched_again_while_it_waits(registry, home):
    card_open(registry, home)
    saved(registry, ordinal=2, name="Second Tool")
    propose(registry, home)
    web = Web(SKILL_REPO)

    propose(registry, home, web)

    assert web.fetched == []


def test_a_tool_with_no_possible_card_is_explained_at_once(registry, home):
    before = card_open(registry, home)
    held = approvals(registry)
    saved(registry, ordinal=2, name="Second Tool", repo=None)

    propose(registry, home)
    propose(registry, home)

    [message] = new_messages(registry, before)
    assert "Second Tool looked worth trying, but I have no install card" in message
    assert approvals(registry) == held


def test_a_card_too_long_to_show_is_explained_not_queued(registry, home, monkeypatch):
    before = card_open(registry, home)
    saved(registry, ordinal=2, name="Second Tool")
    monkeypatch.setattr(proposal.approval, "MAX_PARTS", 0)

    propose(registry, home)

    [message] = new_messages(registry, before)
    assert "I will not offer to install it" in message


def test_a_backlog_only_tool_is_not_mentioned_or_fetched(registry, home, monkeypatch):
    before = card_open(registry, home)
    saved(registry, ordinal=2, name="Second Tool")
    monkeypatch.setattr(itv_pilot, "_backlog_only", lambda *args: True)
    web = Web(SKILL_REPO)

    propose(registry, home, web)

    assert new_messages(registry, before) == [] and web.fetched == []
    assert len(approvals(registry)) == 1


def test_the_queued_tool_gets_its_card_after_the_open_one_ends(registry, home):
    card_open(registry, home)
    second = saved(registry, ordinal=2, name="Second Tool")
    propose(registry, home)
    with registry.transaction() as conn:
        conn.execute("UPDATE approval SET decision = 'declined'")

    propose(registry, home)

    assert [r["entity_id"] for r in approvals(registry)][1:] == [second]
    assert messages(registry).count(LINE) == 1


def test_it_gets_its_card_after_the_open_one_expires(registry, home):
    card_open(registry, home)
    second = saved(registry, ordinal=2, name="Second Tool")
    propose(registry, home)

    propose(registry, home, now=NOW + timedelta(days=8))

    assert [r["entity_id"] for r in approvals(registry)][1:] == [second]


def test_a_changed_open_card_does_not_repeat_the_line(registry, home):
    before = card_open(registry, home)
    saved(registry, ordinal=2, name="Second Tool")
    third = saved(registry, ordinal=3, name="Third Tool")
    propose(registry, home)
    with registry.transaction() as conn:       # the open card is now another tool's
        conn.execute("UPDATE approval SET entity_id = ?", (third,))

    propose(registry, home)

    assert new_messages(registry, before).count(LINE) == 1


def test_queued_tools_do_not_use_up_the_attempts_of_later_ones(registry, home):
    before = card_open(registry, home)
    for n in range(itv_pilot.PROPOSAL_ATTEMPTS):
        saved(registry, ordinal=10 + n, name=f"Waiting {n}")
    saved(registry, ordinal=2, name="Second Tool")

    propose(registry, home)
    propose(registry, home)

    assert LINE in new_messages(registry, before)


def test_an_open_card_of_the_same_tool_gets_no_line(registry, home):
    before = card_open(registry, home)
    held = approvals(registry)
    rechecked(registry, held[0]["entity_id"])

    propose(registry, home)

    assert new_messages(registry, before) == [] and approvals(registry) == held
