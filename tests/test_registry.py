"""Registry and shared record tests (AC-9, AC-19; PLAN rev 7 § Tool/Idea Registry, I9).

Everything here is synthetic and offline: no Drive text format is assumed (Gate 0 has not fixed
it), so entries are built directly as records.
    python3 -m pytest tests/test_registry.py -v"""
import sqlite3
from itertools import permutations

import pytest

from itv.records import (Claim, ExportDocument, Gap, ParsedEntry, PointerCandidate, PostKey,
                         identity_key, normalize_name, parse_post_url, utc_iso)
from itv.registry import Registry

T1 = "2026-12-15T08:00:00Z"
T2 = "2026-12-15T09:00:00Z"
T3 = "2026-12-15T10:00:00Z"


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "data" / "registry.sqlite"


@pytest.fixture
def reg():
    registry = Registry(":memory:")   # restart tests use a file; the rest skip the disk
    yield registry
    registry.close()


def doc(text="report v1", *, doc_id="doc-1", observed=T1, stream="saved"):
    return ExportDocument(stream=stream, doc_id=doc_id, modified_time=T1, observed_at=observed,
                          text=text)


def entry(code, *, summary="", details="", ordinal=1, creator="@c", title="t"):
    return ParsedEntry(url=f"https://www.instagram.com/reel/{code}/", title=title, creator=creator,
                       summary=summary, details=details, tab="Tab 1", ordinal=ordinal)


def tool(name, **kw):
    return PointerCandidate(name=name, type=kw.pop("type", "tool"), **kw)


def ingest(reg, document, entries, pointers):
    """What a later lane does with one export: one transaction, safe to run again."""
    with reg.transaction():
        receipt = reg.record_receipt(document)
        for item in entries:
            post = reg.upsert_post(item.key, seen_at=document.observed_at, creator=item.creator,
                                   selected=True)
            evidence = reg.add_evidence(post.id, item.payload(), receipt_id=receipt.id,
                                        locator=item.locator, seen_at=document.observed_at)
            for candidate in pointers.get(item.key.external_id, []):
                entity = reg.upsert_entity(candidate, source=f"evidence:{evidence.id}")
                reg.link_save(entity.id, post.id, candidate.snippet, evidence_id=evidence.id)
                reg.add_claim(Claim(text=f"{candidate.name} saves tokens", stance="supports"),
                              entity_id=entity.id, post_id=post.id, evidence_id=evidence.id)
                reg.add_intent(f"audit:{entity.id}", "audit", {"entity_id": entity.id})
            reg.add_intent(f"reply:post:{post.id}", "reply", {"post_id": post.id})
        reg.record_gap(Gap(reason="unparseable_block", locator="Tab 1#9"), receipt_id=receipt.id)
        reg.set_receipt_state(receipt.id, "partial", "one block unparseable")
    return receipt


def rows(reg, sql, *params):
    with reg.transaction() as conn:
        return [dict(row) for row in conn.execute(sql, params)]


# --- records ---------------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "https://www.instagram.com/p/AbC_d-1/",
    "https://instagram.com/reel/AbC_d-1/?igsh=xyz#frag",
    "http://www.instagram.com/tv/AbC_d-1",
    "www.instagram.com/reel/AbC_d-1/",
    "https://www.instagram.com/reels/AbC_d-1/",
    "https://www.instagram.com/some.creator/reel/AbC_d-1/?igsh=xyz",
])
def test_instagram_urls_share_one_case_preserved_key(url):
    key = parse_post_url(url)
    assert key == PostKey("instagram", "AbC_d-1")
    assert key.canonical_url == "https://www.instagram.com/p/AbC_d-1/"


@pytest.mark.parametrize("url", [
    "https://instagram.com.evil.example/p/AbC/", "https://evil.example/p/AbC/",
    "https://user@www.instagram.com/p/AbC/", "https://www.instagram.com/someone/",
    "https://www.instagram.com/p/p/AbC/",
    "https://www.instagram.com/p//", "https://www.youtube.com/watch?v=short", "not a url", "",
    "https://www.youtube.com/playlist?list=PLinvented", "https://www.youtube.com/@invented",
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ%0A", "https://youtu.be.evil.example/dQw4w9WgXcQ",
    "https://www.youtube.com.evil.example/watch?v=dQw4w9WgXcQ",
    "https://evil.example/youtu.be/dQw4w9WgXcQ", "https://notyoutube.com/watch?v=dQw4w9WgXcQ",
    "https://youtube.com@evil.example/watch?v=dQw4w9WgXcQ",
])
def test_rejects_urls_that_are_not_posts(url):
    assert parse_post_url(url) is None


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3", "https://youtu.be/dQw4w9WgXcQ?si=abc",
    "https://youtube.com/shorts/dQw4w9WgXcQ", "https://www.youtube.com/live/dQw4w9WgXcQ?si=abc",
    "https://m.youtube.com/watch?v=dQw4w9WgXcQ&list=PLinvented&index=2",
])
def test_youtube_urls_keep_the_exact_video_id(url):
    assert parse_post_url(url) == PostKey("youtube", "dQw4w9WgXcQ")


def test_identity_keys_are_exact_canonical_repos_and_urls():
    same = {identity_key(u) for u in (
        "https://github.com/Owner/Repo", "github.com/owner/repo.git",
        "https://www.github.com/OWNER/REPO/tree/main/sub?utm_source=x#readme")}
    assert same == {"github.com/owner/repo"}
    assert identity_key("https://gitlab.com/g/sub/proj/-/tree/main") == "gitlab.com/g/sub/proj"
    assert identity_key("https://Tool.Example/Docs/?utm_medium=a&id=2") == "tool.example/Docs?id=2"
    # Not identities: a code host without a repo, a social post, junk.
    for url in ("https://github.com", "https://github.com/owner",
                "https://www.instagram.com/p/AbC/", "nonsense", ""):
        assert identity_key(url) is None, url


def test_names_normalize_exactly_and_timestamps_are_utc():
    assert normalize_name("  “Graphify” ") == normalize_name("graphify")
    assert normalize_name("Token   Optimizer.") == "token optimizer"
    assert normalize_name("C++") != normalize_name("C#")
    assert utc_iso("2026-12-15T10:00:00+02:00") == T1
    with pytest.raises(ValueError):
        utc_iso("2026-12-15T10:00:00")


def test_entry_payload_ignores_position_but_not_content():
    base = entry("AbC", summary="s")
    assert base.payload() == entry("AbC", summary="s", ordinal=7).payload()
    assert base.payload() != entry("AbC", summary="s2").payload()
    assert base.locator == "Tab 1#1"


# --- receipts, posts, evidence ---------------------------------------------------------------

def test_receipt_is_unique_by_document_and_digest(reg):
    first = reg.record_receipt(doc())
    again = reg.record_receipt(doc())
    changed = reg.record_receipt(doc("report v2"))
    other = reg.record_receipt(doc(doc_id="doc-2"))
    assert first.created and not again.created and again.id == first.id
    assert changed.created and other.created
    assert reg.counts()["drive_receipt"] == 3
    with pytest.raises(sqlite3.IntegrityError):
        with reg.transaction() as conn:
            conn.execute("INSERT INTO drive_receipt (stream, doc_id, modified_time, content_digest,"
                         " first_observed_at, last_observed_at) SELECT stream, doc_id,"
                         " modified_time, content_digest, first_observed_at, last_observed_at"
                         " FROM drive_receipt LIMIT 1")


def test_receipt_needs_processing_until_it_is_settled(reg):
    receipt = reg.record_receipt(doc())
    assert receipt.needs_processing and reg.record_receipt(doc()).needs_processing
    reg.set_receipt_state(receipt.id, "parsed")
    assert not reg.record_receipt(doc()).needs_processing


def test_repeat_heartbeat_records_the_newer_observation(reg):
    heartbeat = "No new posts since the last scan."
    reg.record_receipt(doc(heartbeat, observed=T1))
    reg.record_receipt(doc(heartbeat, observed=T3))
    reg.record_receipt(doc(heartbeat, observed=T2))  # a late, older observation
    [row] = rows(reg, "SELECT first_observed_at, last_observed_at FROM drive_receipt")
    assert row == {"first_observed_at": T1, "last_observed_at": T3}


def test_post_key_is_case_preserved_and_merges_sightings(reg):
    lower = reg.upsert_post(PostKey("instagram", "abc"), seen_at=T2, creator="@a")
    upper = reg.upsert_post(PostKey("instagram", "ABC"), seen_at=T2)
    again = reg.upsert_post(PostKey("instagram", "abc"), seen_at=T1, selected=True)
    later = reg.upsert_post(PostKey("instagram", "abc"), seen_at=T3)
    assert lower.id != upper.id and lower.created and upper.created
    assert again.id == later.id == lower.id and not again.created
    post = reg.get_post(lower.id)
    assert (post["external_id"], post["creator"], post["selected"]) == ("abc", "@a", 1)
    assert (post["first_seen_at"], post["last_seen_at"], post["selected_at"]) == (T1, T3, T1)
    assert reg.find_post(PostKey("instagram", "ABC"))["id"] == upper.id
    assert reg.find_post(PostKey("youtube", "abc")) is None


def test_evidence_from_a_bot_update_needs_exactly_one_source(reg):
    post = reg.upsert_post(PostKey("instagram", "abc"))
    assert reg.add_evidence(post.id, {"url": "u"}, bot_update_id="77").created
    assert not reg.add_evidence(post.id, {"url": "u"}, bot_update_id="77").created
    with pytest.raises(sqlite3.IntegrityError):
        reg.add_evidence(post.id, {"url": "other"})
    for bad_id in ("", "   "):
        with pytest.raises(sqlite3.IntegrityError):
            reg.add_evidence(post.id, {"url": f"bad:{bad_id!r}"}, bot_update_id=bad_id)


def test_bot_evidence_does_not_shadow_identical_report_evidence(reg):
    post = reg.upsert_post(PostKey("instagram", "abc")).id
    receipt = reg.record_receipt(doc()).id
    fields = {"url": "https://www.instagram.com/p/abc/"}
    bot_ev = reg.add_evidence(post, fields, bot_update_id="77", seen_at=T1)
    rep_ev = reg.add_evidence(post, fields, receipt_id=receipt, seen_at=T2)
    assert bot_ev.created and rep_ev.created and rep_ev.id != bot_ev.id
    current = reg.current_evidence(post)
    assert current["id"] == rep_ev.id and current["receipt_id"] == receipt
    assert not reg.add_evidence(post, fields, bot_update_id="77", seen_at=T3).created
    assert not reg.add_evidence(post, fields, receipt_id=receipt, seen_at=T3).created
    assert reg.counts()["post_evidence"] == 2


def test_preserves_drive_corrections(reg):
    """AC-19: truncated detail, failed read, overlap and a same-document correction."""
    pointers = {"AbC": [tool("Graphify")]}
    truncated = entry("AbC", summary="Graphify maps code", details="He opens by")

    with pytest.raises(RuntimeError):  # the read fails half way: nothing is checkpointed
        with reg.transaction():
            reg.record_receipt(doc("v1"))
            reg.upsert_post(truncated.key)
            raise RuntimeError("export truncated")
    assert reg.counts()["drive_receipt"] == 0 and reg.counts()["post"] == 0

    ingest(reg, doc("v1", observed=T1), [truncated], pointers)
    ingest(reg, doc("overlap", doc_id="doc-2", observed=T1), [truncated], pointers)
    intents_before = reg.counts()["outbox"]

    corrected = entry("AbC", summary="Graphify maps code", details="He opens by showing a graph.")
    ingest(reg, doc("v2", observed=T2), [corrected], pointers)
    post_id = reg.find_post(truncated.key)["id"]
    history = rows(reg, "SELECT revision, receipt_id, fields_json FROM post_evidence"
                        " WHERE post_id = ? ORDER BY revision", post_id)
    assert [h["revision"] for h in history] == [1, 2]
    assert history[0]["receipt_id"] != history[1]["receipt_id"]  # each version stays attributable
    assert "showing a graph" not in history[0]["fields_json"]
    assert reg.current_evidence(post_id)["fields"]["details"] == "He opens by showing a graph."
    assert reg.counts()["outbox"] == intents_before  # the repeat job coalesced
    assert reg.counts()["entity"] == 1 and reg.counts()["entity_save"] == 1

    before = reg.counts()
    ingest(reg, doc("v1", observed=T1), [truncated], pointers)
    ingest(reg, doc("v2", observed=T2), [corrected], pointers)
    assert reg.counts() == before
    assert reg.current_evidence(post_id)["revision"] == 2


def test_replays_without_duplicate_intents(db_path):
    """AC-9: repeated Saved/bot IDs, duplicate batches, interrupted jobs and restarts."""
    batch = [entry("AAA", ordinal=1), entry("BBB", ordinal=2)]
    pointers = {"AAA": [tool("Graphify")], "BBB": [tool("graphify"), tool("Herdr")]}

    def run(registry, observed):
        ingest(registry, doc(observed=observed), batch, pointers)
        bot = registry.upsert_post(batch[0].key, seen_at=observed, selected=True)
        registry.add_evidence(bot.id, {"url": batch[0].url}, bot_update_id="5001")
        registry.add_intent(f"reply:post:{bot.id}", "reply", {"post_id": bot.id})
        registry.add_intent("backfill:@c", "backfill", {"creator": "@c", "post": batch[0].url})

    reg = Registry(db_path)
    run(reg, T1)
    baseline = reg.counts()
    assert baseline["outbox"] == 5  # 2 audits, 2 replies, 1 backfill
    assert reg.claim_intent("reply:post:1") and not reg.claim_intent("reply:post:1")
    reg.close()  # the process dies with the send in flight

    reg = Registry(db_path)
    assert [i["key"] for i in reg.recover_intents()] == ["reply:post:1"]
    run(reg, T2)
    assert reg.counts() == baseline
    [uncertain] = reg.intents(state="uncertain")
    assert uncertain["key"] == "reply:post:1" and not reg.claim_intent("reply:post:1")
    reg.settle_intent("reply:post:1", "done", {"message_id": 9})  # reconciled
    run(reg, T3)
    [done] = reg.intents(state="done")
    assert done["result"] == {"message_id": 9} and reg.counts() == baseline
    reg.close()


def test_outbox_transitions_are_guarded(reg):
    assert reg.add_intent("k", "send", {"n": 1})
    assert not reg.add_intent("k", "send", {"n": 2})
    [intent] = reg.intents(kind="send")
    assert intent["payload"] == {"n": 1} and intent["state"] == "pending"
    with pytest.raises(ValueError):
        reg.settle_intent("k", "done")  # never claimed
    assert reg.claim_intent("k")
    reg.settle_intent("k", "failed", {"error": "429"})
    reg.settle_intent("k", "pending")  # retry after a definite failure
    assert reg.claim_intent("k") and reg.intents()[0]["attempts"] == 2
    reg.settle_intent("k", "done")
    with pytest.raises(ValueError):
        reg.settle_intent("k", "pending")  # done is final
    assert not reg.claim_intent("missing")


def test_recover_intents_can_be_limited_to_one_kind(reg):
    for key, kind in (("a", "send"), ("b", "apply")):
        reg.add_intent(key, kind)
        reg.claim_intent(key)
    assert [i["key"] for i in reg.recover_intents(kind="send")] == ["a"]
    assert [i["key"] for i in reg.intents(state="in_flight")] == ["b"]


# --- transactions and restart ----------------------------------------------------------------

def test_half_done_transaction_rolls_back(reg):
    with pytest.raises(RuntimeError):
        with reg.transaction():
            post = reg.upsert_post(PostKey("instagram", "abc"))
            entity = reg.upsert_entity(tool("Graphify"))
            reg.link_save(entity.id, post.id)
            reg.add_intent("audit:1", "audit")
            raise RuntimeError("crash")
    assert set(reg.counts().values()) == {0}


def test_nested_failure_undoes_only_the_inner_step(reg):
    with reg.transaction():
        reg.add_intent("outer", "send")
        with pytest.raises(RuntimeError):
            with reg.transaction():
                reg.add_intent("inner", "send")
                raise RuntimeError("inner")
    assert [i["key"] for i in reg.intents()] == ["outer"]


def test_restart_replay_changes_no_row_counts(db_path):
    entries = [entry("AAA", ordinal=1), entry("BBB", ordinal=2)]
    pointers = {"AAA": [tool("Graphify", repo_url="https://github.com/a/graphify")],
                "BBB": [tool("Graphify", repo_url="https://github.com/b/graphify"),
                        tool("Graphify"), tool("Token Optimizer"), tool("token-optimizer")]}
    reg = Registry(db_path)
    ingest(reg, doc(), entries, pointers)
    first = reg.counts()
    reg.close()
    reg = Registry(db_path)
    ingest(reg, doc(), entries, pointers)
    assert reg.counts() == first
    reg.close()


def test_refuses_a_newer_schema(db_path):
    Registry(db_path).close()
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA user_version = 99")
    conn.close()
    with pytest.raises(RuntimeError):
        Registry(db_path)


def test_foreign_keys_are_enforced(reg):
    with pytest.raises(sqlite3.IntegrityError):
        reg.link_save(123, 456)


# --- entities and merging --------------------------------------------------------------------

def test_exact_name_merges_and_keeps_original_spellings(reg):
    first = reg.upsert_entity(tool("Graphify"), source="post:1")
    again = reg.upsert_entity(tool("  GRAPHIFY "), source="post:2")
    assert first.created and not again.created and again.id == first.id
    assert reg.get_entity(first.id)["canonical_key"] == "tool:graphify"
    assert reg.find_entity("graphify", "tool")["id"] == first.id
    assert reg.counts()["merge_candidate"] == 0


def test_exact_repo_merges_across_names(reg):
    first = reg.upsert_entity(tool("RTK", repo_url="https://github.com/rtk-ai/rtk"))
    same = reg.upsert_entity(tool("Rust Token Killer",
                                  homepage_url="https://github.com/RTK-AI/RTK.git"))
    assert same.id == first.id and not same.created
    assert reg.upsert_entity(tool("rust token killer")).id == first.id
    assert reg.get_entity(first.id)["canonical_key"] == "github.com/rtk-ai/rtk"


def test_name_only_entity_takes_the_repo_when_it_appears(reg):
    first = reg.upsert_entity(tool("Graphify", resolved=False))
    assert reg.get_entity(first.id)["resolved"] == 0
    linked = reg.upsert_entity(tool("Graphify", repo_url="https://github.com/a/graphify"))
    assert linked.id == first.id
    entity = reg.get_entity(first.id)
    assert entity["canonical_key"] == "github.com/a/graphify" and entity["resolved"] == 1
    assert entity["repo_url"] == "https://github.com/a/graphify"


def saved_by(reg, candidate, code):
    """`candidate` as named by the post `code`: (entity id, post id)."""
    post = reg.upsert_post(entry(code).key, seen_at=T1, selected=True).id
    entity = reg.upsert_entity(candidate, post_id=post).id
    reg.link_save(entity, post)
    return entity, post


@pytest.mark.parametrize("known, later", [
    (tool("Graphify"), tool("Graphify", repo_url="https://github.com/a/graphify")),
    (tool("Graphify"), tool("Graphify", homepage_url="https://graphify.example")),
    (tool("Graphify", homepage_url="https://graphify.example"),
     tool("Graphify", repo_url="https://github.com/a/graphify")),
    (tool("Graphify", homepage_url="https://graphify.example"),
     tool("Graphify", homepage_url="https://graphify.example",
          repo_url="https://github.com/a/graphify")),
])
def test_an_address_from_another_post_is_asked_about_not_taken(reg, known, later):
    first, _ = saved_by(reg, known, "AAA")
    before = reg.get_entity(first)
    second, _ = saved_by(reg, later, "BBB")

    assert second != first and reg.get_entity(first) == before
    assert [(c["low_id"], c["high_id"]) for c in reg.merge_candidates()] == [(first, second)]
    assert saved_by(reg, tool("Graphify"), "CCC")[0] == first        # bare mentions stay put


def test_the_same_post_may_add_an_address_to_its_own_tool(reg):
    first, post = saved_by(reg, tool("Graphify"), "AAA")
    again = reg.upsert_entity(tool("Graphify", repo_url="https://github.com/a/graphify"),
                              post_id=post)
    assert again.id == first and not reg.merge_candidates()


def test_same_name_with_different_repos_stays_separate(reg):
    a = reg.upsert_entity(tool("Graphify", repo_url="https://github.com/a/graphify"))
    b = reg.upsert_entity(tool("Graphify", repo_url="https://github.com/b/graphify"))
    assert a.id != b.id and b.created
    [candidate] = reg.merge_candidates()
    assert {candidate["low_id"], candidate["high_id"]} == {a.id, b.id}
    assert candidate["reason"] == "same_name"
    # A bare mention cannot pick between them: it gets its own entity, once.
    bare = reg.upsert_entity(tool("graphify"))
    assert bare.id not in (a.id, b.id)
    assert reg.upsert_entity(tool("Graphify")).id == bare.id
    assert reg.counts()["entity"] == 3 and len(reg.merge_candidates()) == 3
    # A third repo does not swallow the ambiguous bare mentions.
    c = reg.upsert_entity(tool("Graphify", repo_url="https://github.com/c/graphify"))
    assert c.created and c.id != bare.id


A = "https://github.com/a/graphify"
B = "https://github.com/b/graphify"
MENTIONS = (tool("Graphify"), tool("Graphify", repo_url=A), tool("Graphify", repo_url=B),
            tool("graphify", homepage_url="https://graphify.example"),
            tool("Graphify", type="technique"))


@pytest.mark.parametrize("order", permutations(range(len(MENTIONS))),
                         ids=lambda order: "".join(map(str, order)))
def test_repeated_mentions_land_where_they_first_did(order):
    """Overlapping reports repeat mentions after other same-named entities have appeared."""
    with Registry(":memory:") as reg:
        first = [reg.upsert_entity(MENTIONS[i]).id for i in order]
        counts = reg.counts()
        assert [reg.upsert_entity(MENTIONS[i]).id for i in order] == first
        assert reg.counts() == counts


def test_bare_mention_binding_survives_a_merge(reg):
    a = reg.upsert_entity(tool("Graphify", repo_url=A)).id
    assert reg.upsert_entity(tool("Graphify")).id == a
    other = reg.upsert_entity(tool("Graph tool", repo_url=B)).id
    reg.upsert_entity(tool("Graphify", repo_url=B))   # B now carries the name too
    reg.confirm_merge(other, a, actor="dan", reason="same")
    assert reg.upsert_entity(tool("Graphify")).id == other
    assert reg.find_entity("Graphify", "tool")["id"] == other
    assert reg.counts()["entity"] == 1


def test_code_host_listing_pages_identify_nothing():
    for url in ("https://github.com/topics/ai-agents", "https://github.com/marketplace/actions",
                "https://github.com/sponsors/someone"):
        assert identity_key(url) is None, url


def test_current_evidence_is_the_report_not_the_bot_submission(reg):
    post = reg.upsert_post(PostKey("instagram", "abc")).id
    receipt = reg.record_receipt(doc()).id
    reg.add_evidence(post, {"summary": "from Meta"}, receipt_id=receipt, seen_at=T1)
    reg.add_evidence(post, {"url": "u"}, bot_update_id="7", seen_at=T2)
    assert reg.current_evidence(post)["fields"] == {"summary": "from Meta"}


@pytest.mark.parametrize("kept, dropped", [("Rejected", "Adopted"), ("Adopted", None),
                                           (None, "Tried")])
def test_merge_keeps_the_survivors_decision_and_its_reason(reg, kept, dropped):
    keep = reg.upsert_entity(tool("Keep")).id
    drop = reg.upsert_entity(tool("Drop")).id
    for entity, status in ((keep, kept), (drop, dropped)):
        if status:
            reg.set_lifecycle(entity, status, actor="dan", reason=f"{status} it")
    events = reg.counts()["entity_event"]
    reg.confirm_merge(keep, drop, actor="dan", reason="same")
    [view] = reg.lifecycle_view()
    assert view["lifecycle"] == (kept or dropped)
    assert reg.get_entity(keep)["lifecycle"] == (kept or dropped)
    if not dropped:   # nothing to restate: the original decision keeps its own reason
        assert view["reason"] == f"{kept} it" and reg.counts()["entity_event"] == events


def test_shared_homepage_with_different_repos_stays_separate(reg):
    a = reg.upsert_entity(tool("Alpha", repo_url="https://github.com/v/alpha",
                               homepage_url="https://vendor.example"))
    b = reg.upsert_entity(tool("Beta", repo_url="https://github.com/v/beta",
                               homepage_url="https://vendor.example/"))
    assert a.id != b.id
    assert [c["reason"] for c in reg.merge_candidates()] == ["same_url"]
    assert reg.upsert_entity(tool("Beta", repo_url="https://github.com/v/beta")).id == b.id


@pytest.mark.parametrize("other", [tool("token-optimizer"), tool("TokenOptimizer"),
                                   tool("Token Optimizer", type="technique")])
def test_ambiguous_pairs_are_recorded_not_merged(reg, other):
    first = reg.upsert_entity(tool("Token Optimizer"))
    second = reg.upsert_entity(other)
    assert first.id != second.id
    assert len(reg.merge_candidates()) == 1
    reg.upsert_entity(other)
    assert reg.counts()["entity"] == 2 and reg.counts()["merge_candidate"] == 1


def test_unrelated_names_are_not_fuzzy_matched(reg):
    reg.upsert_entity(tool("Graphify"))
    reg.upsert_entity(tool("Graphiti"))
    reg.upsert_entity(tool("Graphify Pro"))
    assert reg.counts()["entity"] == 3 and reg.merge_candidates() == []


def test_entity_save_is_unique_per_post(reg):
    entity = reg.upsert_entity(tool("Herdr"))
    one = reg.upsert_post(PostKey("instagram", "one"))
    two = reg.upsert_post(PostKey("instagram", "two"))
    assert reg.link_save(entity.id, one.id, "first").created
    assert not reg.link_save(entity.id, one.id, "again").created
    assert reg.link_save(entity.id, two.id).created
    assert reg.counts()["entity_save"] == 2


def test_confirm_merge_moves_everything_with_attribution(reg):
    keep = reg.upsert_entity(tool("Token Optimizer")).id
    drop = reg.upsert_entity(tool("token-optimizer", type="technique",
                                  repo_url="https://github.com/o/token-optimizer")).id
    shared = reg.upsert_post(PostKey("instagram", "shared")).id
    only = reg.upsert_post(PostKey("instagram", "only")).id
    reg.link_save(keep, shared, "kept snippet")
    reg.link_save(drop, shared, "duplicate snippet")
    reg.link_save(drop, only, "moved snippet")
    reg.add_claim(Claim(text="costs less", stance="supports"), entity_id=keep, post_id=shared)
    reg.add_claim(Claim(text="costs less", stance="supports"), entity_id=drop, post_id=shared)
    reg.add_claim(Claim(text="does not", stance="counters"), entity_id=drop, post_id=only)
    reg.set_lifecycle(drop, "Adopted", actor="dan", reason="installed already")

    assert reg.confirm_merge(keep, drop, actor="dan", reason="same tool") == keep
    assert reg.get_entity(drop) is None and reg.counts()["entity"] == 1
    merged = reg.get_entity(keep)
    assert merged["lifecycle"] == "Adopted"
    assert merged["canonical_key"] == "github.com/o/token-optimizer"
    saves = rows(reg, "SELECT post_id, snippet FROM entity_save ORDER BY post_id")
    assert [s["snippet"] for s in saves] == ["kept snippet", "moved snippet"]
    assert reg.counts()["claim"] == 2 and reg.merge_candidates() == []
    [log] = rows(reg, "SELECT * FROM entity_merge")
    assert (log["kept_id"], log["dropped_id"], log["actor"], log["reason"]) == (
        keep, drop, "dan", "same tool")

    before = reg.counts()
    assert reg.confirm_merge(keep, drop, actor="dan", reason="same tool") == keep  # replay
    # Later mentions of the dropped spelling, type or repo resolve to the survivor.
    assert reg.upsert_entity(tool("token-optimizer", type="technique")).id == keep
    assert reg.upsert_entity(tool("x", repo_url="github.com/o/token-optimizer")).id == keep
    assert reg.counts()["entity"] == before["entity"]
    assert reg.counts()["merge_candidate"] == 0


def test_confirm_merge_leaves_no_chain(reg):
    a, b, c = (reg.upsert_entity(tool(n)).id for n in ("A tool", "B tool", "C tool"))
    reg.confirm_merge(b, c, actor="dan", reason="same")
    reg.confirm_merge(a, b, actor="dan", reason="same")
    assert {r["kept_id"] for r in rows(reg, "SELECT kept_id FROM entity_merge")} == {a}
    assert reg.confirm_merge(b, c, actor="dan", reason="same") == a
    with pytest.raises(ValueError):
        reg.confirm_merge(a, a, actor="dan", reason="self")
    with pytest.raises(ValueError):
        reg.confirm_merge(a, 999, actor="dan", reason="unknown")
    with pytest.raises(ValueError):
        reg.confirm_merge(a, c, actor="", reason="unattributed")


def test_rejected_candidate_is_not_asked_again(reg):
    reg.upsert_entity(tool("Token Optimizer"))
    reg.upsert_entity(tool("token-optimizer"))
    [candidate] = reg.merge_candidates()
    reg.reject_merge(candidate["id"], actor="dan")
    reg.upsert_entity(tool("token-optimizer"))
    assert reg.merge_candidates() == []
    low, high = candidate["low_id"], candidate["high_id"]
    assert not reg.add_merge_candidate(low, high, "asked again")
    assert reg.merge_candidates(status="rejected")[0]["decided_by"] == "dan"


def test_resolved_identity_merges_only_on_an_exact_url(reg):
    known = reg.upsert_entity(tool("RTK", repo_url="https://github.com/rtk-ai/rtk")).id
    bare = reg.upsert_entity(tool("Rust Token Killer")).id
    fresh = reg.upsert_entity(tool("Herdr")).id
    assert reg.set_identity(fresh, homepage_url="https://herdr.example") == fresh
    assert reg.get_entity(fresh)["canonical_key"] == "herdr.example"
    assert reg.set_identity(bare, repo_url="https://github.com/RTK-AI/rtk") == known
    assert reg.get_entity(bare) is None
    [log] = rows(reg, "SELECT actor FROM entity_merge")
    assert log["actor"] == "auto:exact-url"


def test_resolved_identity_with_a_conflicting_repo_only_asks(reg):
    a = reg.upsert_entity(tool("Alpha", repo_url="https://github.com/v/alpha",
                               homepage_url="https://vendor.example")).id
    b = reg.upsert_entity(tool("Beta", repo_url="https://github.com/v/beta")).id
    assert reg.set_identity(b, homepage_url="https://vendor.example") == b
    assert reg.get_entity(a) and [c["reason"] for c in reg.merge_candidates()] == ["same_url"]


# --- lifecycle and claims --------------------------------------------------------------------

def test_lifecycle_changes_only_through_attributed_events(reg):
    entity = reg.upsert_entity(tool("Graphify")).id
    assert reg.get_entity(entity)["lifecycle"] == "Untried"
    for actor, reason in (("", "r"), ("dan", " ")):
        with pytest.raises(ValueError):
            reg.set_lifecycle(entity, "Tried", actor=actor, reason=reason)
    with pytest.raises(sqlite3.IntegrityError):
        with reg.transaction() as conn:
            conn.execute("UPDATE entity SET lifecycle = 'Adopted' WHERE id = ?", (entity,))
    assert reg.set_lifecycle(entity, "Tried", actor="dan", reason="ran it", at=T1)
    assert not reg.set_lifecycle(entity, "Tried", actor="dan", reason="replay", at=T2)
    assert reg.set_lifecycle(entity, "Rejected", actor="dan", reason="too slow", at=T3)
    assert reg.counts()["entity_event"] == 2
    [view] = reg.lifecycle_view()
    assert (view["display_name"], view["lifecycle"], view["actor"], view["reason"], view["at"],
            view["scope"]) == ("Graphify", "Rejected", "dan", "too slow", T3, "global")


def test_advisory_findings_do_not_change_lifecycle(reg):
    entity = reg.upsert_entity(tool("Graphify")).id
    post = reg.upsert_post(PostKey("instagram", "abc")).id
    reg.set_lifecycle(entity, "Adopted", actor="seed", reason="installed")
    reg.set_disposition(post, "no_action", "already owned")
    reg.add_claim(Claim(text="71x fewer tokens", stance="supports"), entity_id=entity, post_id=post)
    reg.add_claim(Claim(text="it did not reproduce", stance="counters"), entity_id=entity,
                  post_id=post)
    with reg.transaction() as conn:
        conn.execute("INSERT INTO audit (audit_key, entity_id, at, disposition)"
                     " VALUES ('a1', ?, ?, 'no_action')", (entity, T1))
    assert reg.get_entity(entity)["lifecycle"] == "Adopted"
    assert reg.counts()["claim"] == 2
    assert reg.get_post(post)["disposition"] == "no_action"


def test_bundle_claim_stays_on_the_post_and_replay_keeps_verification(reg):
    post = reg.upsert_post(PostKey("instagram", "abc")).id
    bundle = Claim(text="31% cheaper with all three", stance="supports", metric="31%")
    first = reg.add_claim(bundle, post_id=post)
    with reg.transaction() as conn:
        conn.execute("UPDATE claim SET verification = 'verified' WHERE id = ?", (first.id,))
    assert not reg.add_claim(bundle, post_id=post).created
    [row] = rows(reg, "SELECT entity_id, post_id, verification, metric FROM claim")
    assert row == {"entity_id": None, "post_id": post, "verification": "verified", "metric": "31%"}
    with pytest.raises(sqlite3.IntegrityError):
        reg.add_claim(bundle)  # attached to nothing


def test_invalid_enumerations_are_refused():
    for bad in (lambda: tool("x", type="app"), lambda: tool("  "),
                lambda: Claim(text="c", stance="likes"), lambda: doc(stream="reels"),
                lambda: PostKey("tiktok", "1")):
        with pytest.raises(ValueError):
            bad()


# --- approval, trial and state tables that later lanes write ---------------------------------

def _approval(conn, version=1, scope="persistent_apply", effect="apply:p1:1"):
    return conn.execute(
        "INSERT INTO approval (plan_id, version, scope, plan_hash, plan_json, effect_key,"
        " created_at, expires_at) VALUES ('p1', ?, ?, 'h', '{}', ?, ?, ?)",
        (version, scope, effect, T1, T3)).lastrowid


def test_approval_plan_is_immutable_and_decided_once(reg):
    with reg.transaction() as conn:
        first = _approval(conn)
        _approval(conn, scope="privileged_eval", effect="eval:p1:1")
    for sql in ("UPDATE approval SET plan_json = '{\"x\":1}' WHERE id = ?",
                "UPDATE approval SET scope = 'privileged_eval' WHERE id = ?",
                "UPDATE approval SET expires_at = '2030-01-01T00:00:00Z' WHERE id = ?",
                "DELETE FROM approval WHERE id = ?"):
        with pytest.raises(sqlite3.IntegrityError):
            with reg.transaction() as conn:
                conn.execute(sql, (first,))
    with reg.transaction() as conn:
        conn.execute("UPDATE approval SET decision = 'approved', decided_by = 'dan',"
                     " decided_at = ?, bot_update_id = '1' WHERE id = ?", (T2, first))
    with pytest.raises(sqlite3.IntegrityError):
        with reg.transaction() as conn:
            conn.execute("UPDATE approval SET decision = 'declined' WHERE id = ?", (first,))
    with pytest.raises(sqlite3.IntegrityError):
        with reg.transaction() as conn:
            _approval(conn, effect="apply:p1:other")  # same plan, version and scope


def test_trial_counts_each_session_once_and_follows_a_merge(reg):
    keep = reg.upsert_entity(tool("Keep")).id
    drop = reg.upsert_entity(tool("Drop")).id
    with reg.transaction() as conn:
        approval = _approval(conn)
        conn.execute("UPDATE approval SET entity_id = ? WHERE id = ?", (drop, approval))
        trial = conn.execute("INSERT INTO trial (approval_id, entity_id, target_sessions,"
                             " started_at) VALUES (?, ?, 3, ?)", (approval, drop, T1)).lastrowid
        for _ in range(2):
            conn.execute("INSERT OR IGNORE INTO trial_session (trial_id, session_id, observed_at)"
                         " VALUES (?, 's1', ?)", (trial, T2))
    assert reg.counts()["trial_session"] == 1
    reg.confirm_merge(keep, drop, actor="dan", reason="same")
    assert rows(reg, "SELECT entity_id FROM trial") == [{"entity_id": keep}]
    assert rows(reg, "SELECT entity_id FROM approval") == [{"entity_id": keep}]


def test_lane_state_round_trips(reg):
    assert reg.get_state("bot", "offset", 0) == 0
    reg.set_state("bot", "offset", 41)
    reg.set_state("bot", "offset", 42)
    reg.set_state("watch", "offset", {"a": 1})
    assert reg.get_state("bot", "offset") == 42 and reg.get_state("watch", "offset") == {"a": 1}
