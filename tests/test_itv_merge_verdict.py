"""After two entries are merged, the current verdict is the one for the surviving entry's address.

All data is invented and offline."""
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402
from itv import audit, proposal  # noqa: E402
from itv.records import PointerCandidate  # noqa: E402
from itv.telegram_workflow import build_consumer  # noqa: E402
from test_approval import CHAT  # noqa: E402
from test_audit import NOW, PROFILE, Web, post_of, reg, repo_pages  # noqa: E402,F401
from test_proposal import SKILL_REPO, home, no_network  # noqa: E402,F401
from test_proposal import Web as Repository  # noqa: E402

REPO_URL = "https://github.com/acme/tidy-notes"
KEY = "github.com/acme/tidy-notes"
OTHER_URL = "https://github.com/other/tidy-notes"
README = "# tidy-notes\ntidy-notes is a Claude Code plugin that keeps notes on Linux and macOS.\n"
ANSWER = {"summary_quotes": [README.splitlines()[1]], "claim_quotes": [], "risk_quotes": [],
          "overlaps": [], "alternatives": []}


def entry(reg, name="tidy-notes", url=""):
    return reg.upsert_entity(PointerCandidate(name, repo_url=url)).id


def store(reg, entity_id, disposition, address, day):
    """An audit as research stores it, without the research."""
    findings = {"researched": True, "basis": {"identity": address, "revisits": []},
                "identity": {"repo_url": address and f"https://{address}"},
                "verdict": {"disposition": disposition, "reasons": [disposition]}}
    audit._store(reg, entity_id, now=NOW + timedelta(days=day), trigger="new",
                 disposition=disposition, findings=findings, facts=[])


def merge(reg, keep, drop):
    assert reg.confirm_merge(keep, drop, actor="telegram:1", reason="same tool") == keep


def proposed(reg):
    return [e["id"] for e, _ in itv_pilot._to_propose(reg)]


def reported(reg, entity_id):
    """The entry's line in the result of a post that names it."""
    post_id = post_of(reg, reg.get_entity(entity_id)["display_name"])
    reg.set_disposition(post_id, "defer", "")
    consumer = build_consumer(reg, chat_id=CHAT)
    return [line for line in consumer._result_text(reg.get_post(post_id)).splitlines()
            if line.startswith("• ")]


def current(reg, entity_id, **kwargs):
    found = audit.latest_audit(reg, entity_id, **kwargs)
    return found and found["disposition"]


@pytest.mark.parametrize("bare_judged_last", [True, False])
@pytest.mark.parametrize("addressed_survives", [True, False])
def test_the_verified_shortlist_survives_a_merge(reg, home, addressed_survives, bare_judged_last):
    web = Web(repo_pages("tidy-notes", README), {}, {"tidy-notes": ANSWER})
    addressed = entry(reg, url=REPO_URL)
    bare = entry(reg, "TidyNotes")
    order = [addressed, bare] if bare_judged_last else [bare, addressed]
    for day, entity_id in enumerate(order):
        audit.audit_entity(reg, entity_id, routes=web, profile_text=PROFILE,
                           now=NOW + timedelta(days=day))
    assert (current(reg, addressed), current(reg, bare)) == ("shortlist", "defer")

    keep, drop = (addressed, bare) if addressed_survives else (bare, addressed)
    merge(reg, keep, drop)

    assert current(reg, keep) == "shortlist"
    assert current(reg, keep, researched=True) == "shortlist"
    assert proposed(reg) == [keep]
    assert [line.endswith(": shortlist") for line in reported(reg, keep)] == [True]
    outcome = proposal.propose_change(reg, keep, routes=Repository(SKILL_REPO), home=home,
                                      now=NOW + timedelta(days=2))
    assert outcome.status == "proposed", outcome.reason


@pytest.mark.parametrize("older, newer", [("shortlist", "defer"), ("defer", "shortlist")])
@pytest.mark.parametrize("survivor_is_older", [True, False])
def test_the_newer_verdict_for_the_same_address_wins(reg, older, newer, survivor_is_older):
    first, second = entry(reg, url=REPO_URL), entry(reg, "TidyNotes")
    store(reg, first, older, KEY, 0)
    store(reg, second, newer, KEY, 1)

    keep, drop = (first, second) if survivor_is_older else (second, first)
    if keep == second:          # the survivor has no address yet: it takes the dropped one
        assert not reg.get_entity(keep)["repo_url"]
    merge(reg, keep, drop)

    assert current(reg, keep) == newer
    assert proposed(reg) == ([keep] if newer == "shortlist" else [])
    assert reported(reg, keep)[0].endswith(f": {newer}")


@pytest.mark.parametrize("survivor, dropped", [("defer", "shortlist"), ("shortlist", "defer")])
@pytest.mark.parametrize("survivor_is_older", [True, False])
def test_another_repositorys_verdict_does_not_replace_the_survivors(reg, survivor, dropped,
                                                                    survivor_is_older):
    keep, drop = entry(reg, url=REPO_URL), entry(reg, url=OTHER_URL)
    assert keep != drop
    verdicts = [(keep, survivor, KEY), (drop, dropped, "github.com/other/tidy-notes")]
    for day, found in enumerate(verdicts if survivor_is_older else verdicts[::-1]):
        store(reg, *found, day)

    merge(reg, keep, drop)

    assert current(reg, keep) == survivor
    assert proposed(reg) == ([keep] if survivor == "shortlist" else [])
    assert reported(reg, keep)[0].endswith(f": {survivor}")


def test_another_repositorys_verdict_alone_is_not_current(reg):
    keep, drop = entry(reg, url=REPO_URL), entry(reg, url=OTHER_URL)
    store(reg, drop, "shortlist", "github.com/other/tidy-notes", 0)

    merge(reg, keep, drop)

    assert current(reg, keep) is None
    assert current(reg, keep, researched=True) is None
    assert proposed(reg) == []
    assert reported(reg, keep)[0].endswith(": not researched yet")
    with pytest.raises(proposal.NotShortlisted):
        proposal.build_plan(reg, keep, routes=Repository(SKILL_REPO))
    with reg.transaction() as conn:         # nothing is deleted
        assert conn.execute("SELECT count(*) FROM audit").fetchone()[0] == 1


def test_an_exact_address_merge_keeps_the_shortlist(reg):
    web = Web(repo_pages("tidy-notes", README), {}, {"tidy-notes": ANSWER})
    keep, drop = entry(reg, url=REPO_URL), entry(reg, "TidyNotes")
    for day, entity_id in enumerate((keep, drop)):
        audit.audit_entity(reg, entity_id, routes=web, profile_text=PROFILE,
                           now=NOW + timedelta(days=day))

    assert reg.set_identity(drop, repo_url=REPO_URL, source="audit") == keep

    assert current(reg, keep) == "shortlist"
    assert proposed(reg) == [keep]
