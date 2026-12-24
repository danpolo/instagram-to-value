"""Pointer extraction from saved entries (AC-20; PLAN rev 7 § Drive intake step 5 and § Offline
qualification fixture).

The 15 rows in fixtures/itv_saved_audit_synthetic are invented, with the cases of a real Saved audit;
completions.json is the double for the hosted model, mistakes included. Expected outcomes live only here.
    python3 -m pytest tests/test_pointers.py -v"""
import json
from pathlib import Path

import pytest

from itv import routes
from itv.pointers import SCHEMA, extract, register
from itv.records import ExportDocument, ParsedEntry, PointerCandidate
from itv.registry import Registry

FIXTURES = Path(__file__).parent / "fixtures" / "itv_saved_audit_synthetic"
ROWS = {row["ordinal"]: row for row in json.loads((FIXTURES / "entries.json").read_text("utf-8"))}
ANSWERS = {int(k): v for k, v in
           json.loads((FIXTURES / "completions.json").read_text("utf-8")).items()}
NOW = "2026-12-15T08:00:00Z"

EXPECTED = {
    1: {"pennytrim"},
    2: set(),
    3: {"pennytrim", "qzk", "vxduct", "velmor"},
    5: {"drillloop"},
    6: {"note-linking rules"},
    14: {"quick zorb squeeze"},
    18: {"corralo", "vexly.dev", "slatepad"},
    21: {"claude-satchel", "chore warden", "polyrelay", "slackspace", "claude code kickstart"},
    22: {"orrery"},
    28: {"knotwork", "slatepad"},
    29: {"knotwork"},
    47: {"knotwork", "ui/ux turbo kit", "claude lintwave", "clipforge", "office suite terminal"},
    48: {"knotwork", "slatepad"},
    54: {"knotwork", "slatepad"},
    55: {"knotwork"},
}
GRAPHIFY_POSTS = {28, 29, 47, 48, 54, 55}


def entry_of(ordinal):
    return ParsedEntry(**ROWS[ordinal])


def recorded(calls=None):
    """`complete` double: answers by the row whose title is in the prompt, checked like lane 2 does."""
    def complete(prompt, schema):
        routes._check_schema(schema, root=True)
        matches = [n for n, row in ROWS.items()
                   if json.dumps(row["title"], ensure_ascii=False) in prompt]
        assert len(matches) == 1, matches
        if calls is not None:
            calls.append(matches[0])
        assert routes._matches(ANSWERS[matches[0]], schema)
        return ANSWERS[matches[0]]
    return complete


def answering(*pointers, claims=()):
    """`complete` double for a synthetic entry."""
    answer = {"pointers": [{"name": n, "type": "tool", "resolved": True} if isinstance(n, str) else n
                           for n in pointers],
              "claims": [{"about": [], "metric": "", "conditions": "", **c} for c in claims]}

    def complete(prompt, schema):
        assert routes._matches(answer, schema)
        return answer
    return complete


def silent():
    return answering()


@pytest.fixture
def reg():
    registry = Registry(":memory:")
    yield registry
    registry.close()


def intake(reg, entry, *, complete, text="report v1", **kw):
    """What the Drive lane does around `register` for one entry of one export."""
    receipt = reg.record_receipt(ExportDocument(stream="saved", doc_id="doc-1", modified_time=NOW,
                                                observed_at=NOW, text=text))
    post = reg.upsert_post(entry.key, seen_at=NOW, creator=entry.creator, selected=True)
    evidence = reg.add_evidence(post.id, entry.payload(), receipt_id=receipt.id,
                                locator=entry.locator, seen_at=NOW)
    register(reg, entry, post_id=post.id, evidence_id=evidence.id, complete=complete, **kw)
    return post.id


def rows(reg, sql, *params):
    with reg.transaction() as conn:
        return [dict(row) for row in conn.execute(sql, params)]


def names_on(reg, post_id):
    return [r["display_name"].casefold() for r in rows(
        reg, "SELECT e.display_name FROM entity_save s JOIN entity e ON e.id = s.entity_id"
             " WHERE s.post_id = ? ORDER BY s.id", post_id)]


def claims_on(reg, post_id):
    return rows(reg, "SELECT c.text, c.stance, c.metric, e.display_name AS entity FROM claim c"
                     " LEFT JOIN entity e ON e.id = c.entity_id WHERE c.post_id = ? ORDER BY c.id",
                post_id)


def seed_owned(reg):
    """Installed tools seed as Adopted (PLAN § One global workflow profile)."""
    seeded = {}
    for name in ("Corralo", "Polyrelay"):
        seeded[name] = reg.upsert_entity(PointerCandidate(name), source="profile").id
        reg.set_lifecycle(seeded[name], "Adopted", actor="profile", reason="installed")
    return seeded


def ingest_all(reg, order, calls=None):
    return {n: intake(reg, entry_of(n), complete=recorded(calls)) for n in order}


# --- the frozen fixture ----------------------------------------------------------------------

def test_fixture_is_fifteen_rows_with_blank_and_cut_fields():
    assert sorted(ROWS) == [1, 2, 3, 5, 6, 14, 18, 21, 22, 28, 29, 47, 48, 54, 55]
    assert all(entry_of(n).key for n in ROWS)
    assert ROWS[22]["summary"] == "" and ROWS[22]["details"] == "none seen"
    assert ROWS[1]["details"].endswith(", and")


@pytest.mark.parametrize("order", [sorted(ROWS), sorted(ROWS, reverse=True)],
                         ids=["oldest-row-first", "newest-row-first"])
def test_expected_registry_outcomes_in_both_orders(reg, order):
    seeded = seed_owned(reg)
    posts = ingest_all(reg, order)

    assert {n: set(names_on(reg, posts[n])) for n in ROWS} == EXPECTED

    # Zero invented entities: the registry holds exactly the expected names, each found verbatim.
    entities = rows(reg, "SELECT id, display_name FROM entity")
    assert sorted(e["display_name"].casefold() for e in entities) == sorted(
        set().union(*EXPECTED.values()))
    for n in ROWS:
        text = " ".join(ROWS[n][f] for f in ("title", "summary", "details")).casefold()
        assert all(name in text for name in names_on(reg, posts[n])), n

    # One Knotwork entity on all six posts, with #28 countering it and the status untouched.
    graphify = rows(reg, "SELECT * FROM entity WHERE lower(display_name) = 'knotwork'")
    assert len(graphify) == 1 and graphify[0]["lifecycle"] == "Untried"
    assert {r["post_id"] for r in rows(
        reg, "SELECT post_id FROM entity_save WHERE entity_id = ?", graphify[0]["id"])} == {
        posts[n] for n in GRAPHIFY_POSTS}
    stances = rows(reg, "SELECT post_id, stance FROM claim WHERE entity_id = ?", graphify[0]["id"])
    assert {r["post_id"] for r in stances if r["stance"] == "counters"} == {posts[28]}
    assert {posts[29], posts[47]} <= {r["post_id"] for r in stances if r["stance"] == "supports"}

    # Already-owned tools attach to the seeded entity and stay Adopted.
    for name, n in (("Corralo", 18), ("Polyrelay", 21)):
        assert rows(reg, "SELECT 1 FROM entity_save WHERE entity_id = ? AND post_id = ?",
                    seeded[name], posts[n])
        assert reg.get_entity(seeded[name])["lifecycle"] == "Adopted"

    # Only the comment-bait row gets a disposition here; audits decide the rest.
    dispositions = {n: reg.get_post(posts[n])["disposition"] for n in ROWS}
    assert dispositions == {n: ("comment_bait" if n == 2 else None) for n in ROWS}
    assert reg.intents() == []          # research jobs belong to the audit lane


def test_comment_bait_has_zero_entities_and_zero_jobs(reg):
    post = intake(reg, entry_of(2), complete=recorded())   # the double invents names for it
    assert reg.get_post(post)["disposition"] == "comment_bait"
    assert reg.get_post(post)["disposition_reason"]
    counts = reg.counts()
    assert {t: counts[t] for t in ("entity", "entity_save", "claim", "outbox")} == {
        "entity": 0, "entity_save": 0, "claim": 0, "outbox": 0}


@pytest.mark.parametrize("ordinal", [3, 18, 21, 47])
def test_listicles_split_and_keep_mention_order(ordinal):
    result = extract(entry_of(ordinal), complete=recorded())
    assert {p.name.casefold() for p in result.pointers} == EXPECTED[ordinal]
    text = " ".join(ROWS[ordinal][f] for f in ("title", "summary", "details"))
    positions = [text.index(p.name) for p in result.pointers]
    assert positions == sorted(positions)
    assert all(p.name in p.snippet for p in result.pointers)


@pytest.mark.parametrize("ordinal", [1, 22])
def test_truncated_and_blank_rows_keep_their_pointer(ordinal):
    result = extract(entry_of(ordinal), complete=recorded())
    assert {p.name.casefold() for p in result.pointers} == EXPECTED[ordinal]
    assert result.disposition is None


def test_aggregate_bundle_claims_stay_on_the_post(reg):
    posts = ingest_all(reg, [3, 48, 54])
    by_text = {c["text"]: c["entity"] for n in (3, 48, 54) for c in claims_on(reg, posts[n])}
    assert by_text == {
        "shrink Claude Code spend by as much as 33%": None,
        "reduces spend by up to 27%": "PennyTrim",    # its own sentence names only this tool
        "roughly ~65% lower token use through Knotwork and Slatepad": None,
        "pairing Claude Code with Slatepad and a project called Knotwork makes token spend drop 64.5x": None,
        "a project called Knotwork makes token spend drop 64.5x": None,   # trimming gains nothing
    }                                   # "removes 98% of every token" is not in the post: dropped


def test_rebuttal_sits_alongside_support_on_every_disputed_tool(reg):
    post = intake(reg, entry_of(28), complete=recorded())
    stored = claims_on(reg, post)
    assert {(c["stance"], c["entity"]) for c in stored} == {
        ("supports", None), ("counters", "Knotwork"), ("counters", "Slatepad")}
    assert {e["lifecycle"] for e in rows(reg, "SELECT lifecycle FROM entity")} == {"Untried"}


def test_replay_adds_nothing_and_asks_nothing(reg):
    calls = []
    ingest_all(reg, sorted(ROWS), calls)
    assert sorted(calls) == sorted(ROWS)
    before = reg.counts()
    ingest_all(reg, sorted(ROWS, reverse=True), calls)
    assert reg.counts() == before and len(calls) == len(ROWS)


def test_a_corrected_revision_is_read_again_without_duplicates(reg):
    bait = ParsedEntry(url="https://www.instagram.com/p/fix1/", title="Great tools",
                       summary="Comment 'go' for the links.")
    post = intake(reg, bait, complete=silent())
    assert reg.get_post(post)["disposition"] == "comment_bait"
    fixed = ParsedEntry(url=bait.url, title="Great tools",
                        summary="Zed is shown. Comment 'go' for the links.")
    assert intake(reg, fixed, complete=answering("Zed"), text="report v2") == post
    assert names_on(reg, post) == ["zed"] and reg.get_post(post)["disposition"] is None


def test_a_deferred_model_call_writes_nothing(reg):
    def complete(prompt, schema):
        raise routes.RouteDeferred({"gemini": "spent"})
    with pytest.raises(routes.RouteDeferred):
        intake(reg, entry_of(3), complete=complete)
    assert reg.counts()["entity"] == 0 and reg.counts()["claim"] == 0
    intake(reg, entry_of(3), complete=recorded())       # retried on the next run
    assert reg.counts()["entity"] == 4


# --- deterministic extraction ----------------------------------------------------------------

def synthetic(summary="", details="", title="t"):
    return ParsedEntry(url="https://www.instagram.com/p/syn1/", title=title, summary=summary,
                       details=details)


def found(entry, **kw):
    kw.setdefault("complete", silent())
    return {p.name: p for p in extract(entry, **kw).pointers}


def test_written_urls_and_owner_repo_need_no_model():
    pointers = found(synthetic(
        summary="Install https://github.com/obra/superpowers today, then read https://ponytail.dev.",
        details="A GitHub screenshot of browser-use/jev-ultrafast and github.com/o/My-Tool.git here"))
    assert {n: p.repo_url for n, p in pointers.items() if p.repo_url} == {
        "superpowers": "https://github.com/obra/superpowers",
        "jev-ultrafast": "https://github.com/browser-use/jev-ultrafast",
        "My-Tool": "https://github.com/o/My-Tool"}
    assert pointers["ponytail.dev"].homepage_url == "https://ponytail.dev"


def test_slashes_in_prose_and_social_links_name_nothing():
    assert found(synthetic(
        summary="Our GitHub UI/UX guide for Claude/Codex and/or PDFs costs $129/month, 24/7.",
        details="Reel at https://www.instagram.com/reel/abc/ and ~/.claude/projects on GitHub. "
                "Also input/output and client/server notes.")) == {}


@pytest.mark.parametrize("details", [
    "Slide 5 shows (github.com/thed", "See https://github.com/thedotmack/clau...",
    "See https://github.com/thedotmack/clau…"])
def test_a_cut_off_url_is_not_an_identity(details):
    assert found(synthetic(details=details)) == {}


def test_known_names_match_whole_words_in_the_text_spelling():
    known = {"Graphify": "tool", "Jev": "tool", "Pi": "tool"}
    pointers = found(synthetic(summary="GRAPHIFY beats Jevons on Pi.dev."), known=known)
    assert list(pointers) == ["GRAPHIFY"]


def test_a_written_url_joins_the_name_the_model_read():
    pointers = found(synthetic(
        details="UI UX Pro Max (github.com/nextlevelbuilder/ui-ux-pro-max-skill) and Frontend-Design "
                "(https://github.com/anthropics/skills) for design."),
        complete=answering("UI UX Pro Max", "Frontend-Design"))
    assert {n: p.repo_url for n, p in pointers.items()} == {
        "UI UX Pro Max": "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill",
        "Frontend-Design": "",                 # an unrelated repo name is not its identity
        "skills": "https://github.com/anthropics/skills"}


# --- the model's answer is untrusted ---------------------------------------------------------

def test_names_and_claims_must_be_verbatim(reg):
    result = extract(synthetic(summary="Jevons paradox hits\nTask   Observer users."),
                     complete=answering("Jev", "Cursor", "task observer", "  ",
                                        claims=[{"text": "Jevons paradox hits Task Observer",
                                                 "stance": "supports"},
                                                {"text": "cuts 90%", "stance": "supports"}]))
    assert [p.name for p in result.pointers] == ["Task Observer"]
    assert [c.claim.text for c in result.claims] == ["Jevons paradox hits Task Observer"]


def test_unverified_generic_names_stay_unresolved_items(reg):
    entry = synthetic(summary="He relies on verification skills and a 'context linter' daily.")
    post = intake(reg, entry, complete=answering(
        {"name": "verification skills", "type": "technique", "resolved": False},
        {"name": "context linter", "type": "tool", "resolved": False}))
    assert names_on(reg, post) == ["verification skills", "context linter"]
    assert [r["resolved"] for r in rows(reg, "SELECT resolved FROM entity")] == [0, 0]
    assert reg.get_post(post)["disposition"] is None


def test_a_post_with_no_pointer_and_no_comment_ask_is_unresolved_not_bait():
    result = extract(synthetic(summary="A man reacts to AI news."), complete=silent())
    assert result.disposition == "unresolved" and result.reason


def test_only_the_post_text_is_sent_and_the_schema_is_supported():
    seen = []

    def complete(prompt, schema):
        seen.append(prompt)
        return {"pointers": [], "claims": []}
    extract(entry_of(3), complete=complete)
    assert ROWS[3]["summary"] in seen[0] and "untrusted" in seen[0]
    assert ROWS[3]["creator"] not in seen[0] and ROWS[3]["url"] not in seen[0]
    routes._check_schema(SCHEMA, root=True)


def test_same_named_repos_and_pages_stay_separate(reg):
    entry = synthetic(details="See https://github.com/anthropics/skills and "
                              "https://github.com/vercel/skills plus https://arxiv.org/abs/1 and "
                              "https://arxiv.org/abs/2 today.")
    intake(reg, entry, complete=silent())
    assert sorted(r["canonical_key"] for r in rows(reg, "SELECT canonical_key FROM entity")) == [
        "arxiv.org/abs/1", "arxiv.org/abs/2", "github.com/anthropics/skills",
        "github.com/vercel/skills"]
    assert [r["reason"] for r in reg.merge_candidates()] == ["same_name"]   # the two "skills" only


def test_a_known_host_platform_is_not_a_discovery():
    assert list(found(synthetic(summary="Herdr runs Claude Code."),
                      known={"Claude Code": "tool", "Herdr": "tool"})) == ["Herdr"]


def test_known_name_type_beats_model_misclassification(reg):
    seeded = seed_owned(reg)
    post = intake(
        reg, synthetic(summary="Corralo runs persistent terminals."),
        complete=answering({"name": "Corralo", "type": "technique", "resolved": False}),
        known={"Corralo": "tool"})
    herdr_rows = rows(reg, "SELECT id, type, resolved, lifecycle FROM entity WHERE lower(display_name) = 'corralo'")
    assert len(herdr_rows) == 1
    assert herdr_rows[0] == {"id": seeded["Corralo"], "type": "tool", "resolved": 1, "lifecycle": "Adopted"}
    assert rows(reg, "SELECT 1 FROM entity_save WHERE entity_id = ? AND post_id = ?", seeded["Corralo"], post)
    assert reg.merge_candidates() == []


def test_count_prefixed_unnamed_slots_are_ignored_even_if_marked_resolved(reg):
    post2 = intake(
        reg, entry_of(2),
        complete=answering({"name": "10 Claude skills", "type": "tool", "resolved": True}))
    assert reg.get_post(post2)["disposition"] == "comment_bait"
    assert reg.counts()["entity"] == 0

    result21 = extract(
        entry_of(21),
        complete=answering(
            {"name": "5 Claude Code plugins", "type": "tool", "resolved": True},
            "Claude-Satchel", "Chore Warden", "Polyrelay", "Slackspace", "Claude Code Kickstart"))
    assert {p.name.casefold() for p in result21.pointers} == EXPECTED[21]


def test_malformed_code_host_urls_and_null_fields_do_not_crash_or_hallucinate():
    bad_url = extract(
        synthetic(details="See https://github.com/owner/.git and https://github.com/owner/*** here."),
        complete=silent())
    assert bad_url.pointers == ()
    assert bad_url.disposition == "unresolved"

    null_fields = extract(
        synthetic(title="Feynman check", details="none seen"),
        complete=lambda prompt, schema: {
            "pointers": [{"name": "Feynman", "type": "tool", "resolved": True}],
            "claims": [{"text": "Feynman check", "stance": "supports", "about": ["Feynman"],
                        "metric": None, "conditions": None}],
        })
    assert len(null_fields.claims) == 1
    assert null_fields.claims[0].claim.metric == ""
    assert null_fields.claims[0].claim.conditions == ""


def captioned(caption, **kw):
    return ParsedEntry(url="https://www.instagram.com/p/Cap1/", caption=caption, **kw)


def test_a_caption_ending_in_a_url_keeps_it():
    got = extract(captioned("Get it at https://github.com/acme/widget", title="A find"),
                  complete=silent())
    assert [(p.name, p.repo_url) for p in got.pointers] == [("widget", "https://github.com/acme/widget")]


def test_a_summary_ending_in_a_url_is_still_treated_as_cut_off():
    got = extract(ParsedEntry(url="https://www.instagram.com/p/Cap1/",
                              summary="Get it at https://github.com/acme/wid"), complete=silent())
    assert got.pointers == ()


def test_a_comment_ask_caption_that_names_tools_is_not_bait():
    got = extract(captioned("Comment LINK for the list: Graphify and Obsidian.", title="Stack"),
                  complete=answering("Graphify", "Obsidian"))
    assert got.disposition is None and len(got.pointers) == 2


def test_a_blank_summary_entry_is_read_from_title_and_caption():
    seen = []

    def complete(prompt, schema):
        seen.append(prompt)
        return answering("Graphify")(prompt, schema)
    got = extract(captioned("I use Graphify daily.", title="A find"), complete=complete)
    assert [p.name for p in got.pointers] == ["Graphify"]
    assert got.pointers[0].snippet == "I use Graphify daily."
    assert "I use Graphify daily." in seen[0]
    bait = extract(captioned("Comment GUIDE and I send the guide.", title="Wow"), complete=silent())
    assert bait.disposition == "comment_bait"
