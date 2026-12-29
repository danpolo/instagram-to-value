"""A tool Dan has tried, adopted or rejected gets no new verdict when a post names it again.

All data is invented and offline."""
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402
from itv import audit  # noqa: E402
from itv.records import Lifecycle, PointerCandidate  # noqa: E402
from itv.telegram_workflow import build_consumer  # noqa: E402
from test_approval import CHAT  # noqa: E402
from test_audit import (NOW, PROFILE, Web, post_of, reg, repo_pages,  # noqa: E402,F401
                        repo_search, rows)

README = "# oak-tool\noak-tool is a Claude Code plugin that keeps notes on Linux and macOS.\n"
ANSWER = {"summary_quotes": [README.splitlines()[1]], "claim_quotes": [], "risk_quotes": [],
          "overlaps": [], "alternatives": []}
USED = [Lifecycle.ADOPTED, Lifecycle.REJECTED, Lifecycle.TRIED]
AGES = {"fresh": timedelta(days=1), "stale": audit.STALE_AFTER + timedelta(days=1)}


def web():
    return Web(repo_pages("oak-tool", README), repo_search("oak-tool"), {"oak-tool": ANSWER})


def run(reg, post_id, found, *, after=timedelta(), profile=PROFILE):
    return audit.audit_post(reg, post_id, routes=found, profile_text=profile, now=NOW + after)


def shortlisted(reg):
    """A first post, researched and shortlisted: (post id, entity id)."""
    post_id = post_of(reg, "oak-tool", ordinal=901)
    assert run(reg, post_id, web()).disposition == "shortlist"
    return post_id, reg.find_entity("oak-tool", "tool")["id"]


def use(reg, entity_id, status):
    reg.set_lifecycle(entity_id, status, actor="t", reason="test")


def audits(reg):
    return rows(reg, "SELECT id FROM audit")


def proposed(reg):
    return [e["id"] for e, _ in itv_pilot._to_propose(reg)]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize("status", USED)
def test_a_used_tool_is_not_shortlisted_again(reg, status, age):
    first, entity_id = shortlisted(reg)
    stored = reg.get_post(first)
    use(reg, entity_id, status)
    found = web()

    post_id = post_of(reg, "oak-tool", ordinal=902)
    result = run(reg, post_id, found, after=AGES[age])

    post = reg.get_post(post_id)
    assert (result.disposition, post["disposition_reason"]) == (
        "no_action", f"oak-tool: already {status.lower()}")
    assert found.calls == 0
    assert reg.get_post(first) == stored
    text = build_consumer(reg, chat_id=CHAT)._result_text(post)
    assert "shortlist" not in text and f"• oak-tool: {status}" in text

    count = len(audits(reg))
    for later in (903, 904):
        again = run(reg, post_of(reg, "oak-tool", ordinal=later), found, after=AGES[age])
        assert again.disposition == "no_action"
    assert (len(audits(reg)), found.calls) == (count, 0)


def test_the_reason_follows_a_later_lifecycle_change(reg):
    _, entity_id = shortlisted(reg)
    for ordinal, status in ((902, Lifecycle.TRIED), (903, Lifecycle.REJECTED)):
        use(reg, entity_id, status)
        post_id = post_of(reg, "oak-tool", ordinal=ordinal)
        run(reg, post_id, web(), after=timedelta(minutes=ordinal - 900))
        assert reg.get_post(post_id)["disposition_reason"] == f"oak-tool: already {status.lower()}"


@pytest.mark.parametrize("age, researched", [("fresh", False), ("stale", True)])
def test_an_untried_tool_is_reused_and_refreshed(reg, age, researched):
    shortlisted(reg)
    found = web()

    result = run(reg, post_of(reg, "oak-tool", ordinal=902), found, after=AGES[age])

    assert result.outcomes[0].status == ("researched" if researched else "reused")
    assert (bool(found.searched or found.fetched), bool(found.prompts)) == (researched, researched)


def test_an_installed_tool_is_judged_as_before(reg):
    shortlisted(reg)
    row = "| OmniRoute | - | 1.2.0 | active |"
    assert row in PROFILE
    profile = PROFILE.replace(
        row, f"| oak-tool | - | 1.0 | active | notes | probe | 2026-12-15 |\n{row}")
    found = web()

    post_id = post_of(reg, "oak-tool", ordinal=902)
    result = run(reg, post_id, found, after=AGES["fresh"], profile=profile)

    assert result.outcomes[0].status == "researched" and result.outcomes[0].trigger == (
        "profile_change")
    assert "already installed" in reg.get_post(post_id)["disposition_reason"]


def test_a_revisit_still_researches_a_used_tool(reg):
    _, entity_id = shortlisted(reg)
    use(reg, entity_id, Lifecycle.REJECTED)
    run(reg, post_of(reg, "oak-tool", ordinal=902), web())
    found = web()

    outcome = audit.audit_entity(reg, entity_id, routes=found, profile_text=PROFILE,
                                 now=NOW + AGES["fresh"], revisit="again")

    assert (outcome.status, outcome.trigger) == ("researched", "revisit")
    assert found.prompts


def test_a_requested_new_check_researches_a_used_tool(reg):
    _, entity_id = shortlisted(reg)
    use(reg, entity_id, Lifecycle.REJECTED)
    reg.add_intent(f"audit_request:1:{entity_id}", "audit_request",
                   {"post_id": 1, "entity_id": entity_id, "revisit": "again"})
    found = web()

    [outcome] = audit.run_requests(reg, routes=found, profile_text=PROFILE,
                                   now=NOW + AGES["stale"])

    assert (outcome.status, outcome.disposition) == ("researched", "compare")   # stale setup
    assert found.prompts


def test_a_merge_or_a_new_judgement_keeps_the_answer(reg):
    _, entity_id = shortlisted(reg)
    use(reg, entity_id, Lifecycle.REJECTED)
    run(reg, post_of(reg, "oak-tool", ordinal=902), web())
    other = reg.upsert_entity(PointerCandidate("OakTool")).id
    assert reg.confirm_merge(entity_id, other, actor="t", reason="same tool") == entity_id

    audit.rejudge_setup(reg, profile_text=PROFILE, now=NOW + AGES["fresh"])
    post_id = post_of(reg, "oak-tool", ordinal=903)
    result = run(reg, post_id, web(), after=AGES["fresh"])

    assert result.disposition == "no_action"
    assert audit.latest_audit(reg, entity_id)["disposition"] == "no_action"
    assert proposed(reg) == []
