"""A tool Dan saves again after deciding an older post about it gets a card, or one plain message
saying why there is none.

All data is invented and offline."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402
from itv import audit, decisions, proposal  # noqa: E402
from itv.records import Lifecycle, ParsedEntry, parse_post_url  # noqa: E402
from test_approval import no_network  # noqa: E402,F401
from test_audit import NOW, PROFILE, Web, post_of, reg, repo_pages, repo_search  # noqa: E402,F401
from test_proposal import home, messages  # noqa: E402,F401

BACKLOG = "2026-12-10T00:00:00Z"
README = "# oak-tool\noak-tool is a Claude Code plugin that keeps notes on Linux and macOS.\n"
ANSWER = {"summary_quotes": [README.splitlines()[1]], "claim_quotes": [], "risk_quotes": [],
          "overlaps": [], "alternatives": []}


def saved(reg, ordinal, on):
    """A post naming oak-tool, saved on December `on`."""
    post_id = post_of(reg, "oak-tool", ordinal=ordinal)
    with reg.transaction() as conn:
        conn.execute("UPDATE post SET selected = 1, selected_at = ? WHERE id = ?",
                     (f"2026-12-{on:02d}T08:00:00Z", post_id))
    return post_id


def research(reg, post_id):
    web = Web(repo_pages("oak-tool", README), repo_search("oak-tool"), {"oak-tool": ANSWER})
    audit.audit_post(reg, post_id, routes=web, profile_text=PROFILE, now=NOW)
    return reg.find_entity("oak-tool", "tool")["id"]


def decide(reg, post_id, choice="save"):
    url = reg.get_post(post_id)["canonical_url"]
    decisions.record(reg, [(parse_post_url(url), choice)], now=NOW)


def proposed(reg):
    return [e["id"] for e, _ in itv_pilot._to_propose(reg, BACKLOG)]


def test_a_save_after_a_decided_one_is_proposed(reg):
    old, new = saved(reg, 901, 5), saved(reg, 902, 20)
    decide(reg, old)
    entity_id = research(reg, new)

    assert proposed(reg) == [entity_id]


def test_an_undecided_backlog_post_does_not_wake_a_decided_tool(reg):
    old, other = saved(reg, 901, 5), saved(reg, 902, 8)
    decide(reg, old)
    research(reg, other)

    assert proposed(reg) == []


def test_a_post_saved_before_the_decided_one_does_not_count(reg):
    older, decided = saved(reg, 901, 15), saved(reg, 902, 18)
    decide(reg, decided, "skip")
    research(reg, older)

    assert proposed(reg) == []


def test_his_decision_on_the_tool_still_holds(reg):
    old, new = saved(reg, 901, 5), saved(reg, 902, 20)
    decide(reg, old)
    entity_id = research(reg, new)
    reg.set_lifecycle(entity_id, Lifecycle.REJECTED, actor="t", reason="test", at=NOW)

    assert proposed(reg) == []


class Empty:
    """A repository with a README and nothing else."""

    def fetch(self, url, *, exact=False):
        data = ([{"sha": "a" * 40}] if url.endswith("per_page=1") else
                {"truncated": False, "tree": [
                    {"path": "README.md", "type": "blob", "mode": "100644", "size": 4}]})
        return {"route": "direct", "url": url, "content_type": "text/plain",
                "text": json.dumps(data)}


def refused_recipe(reg, home, *, quiet=False):
    """The shortlisted tool's repository holds nothing that can be installed."""
    entity_id = reg.find_entity("oak-tool", "tool")["id"]
    url = reg.get_entity(entity_id)["repo_url"]
    for _ in range(2):
        outcome = proposal.propose_change(reg, entity_id, routes=Empty(), home=home, now=NOW,
                                          quiet=quiet)
        assert outcome.status == "no_recipe"
    return url


def test_no_card_is_told_once_in_plain_words_with_the_link(reg, home):
    research(reg, saved(reg, 901, 20))

    url = refused_recipe(reg, home)

    [message] = messages(reg)
    assert message == (
        "oak-tool looked worth trying, but I have no install card for it: I found no skill or "
        "plugin in it that I can install (no SKILL.md or plugin marketplace in the repository)."
        f"\n{url}\nYou can open the link and install it by hand, or ignore this. "
        "Nothing was changed.")


def test_a_backlog_tool_stays_silent_until_he_saves_it_again(reg, home):
    research(reg, saved(reg, 901, 5))
    entity_id = reg.find_entity("oak-tool", "tool")["id"]
    assert itv_pilot._backlog_only(reg, entity_id, BACKLOG)
    refused_recipe(reg, home, quiet=True)
    assert messages(reg) == [] and proposed(reg) == []

    saved_again = saved(reg, 902, 20)
    research(reg, saved_again)

    assert not itv_pilot._backlog_only(reg, entity_id, BACKLOG)
    assert proposed(reg) == [entity_id]
