"""Stored posts from fetched reports (PLAN rev 7 § Drive intake; cutover §3.3, 3.4, 3.8; AC-2,
AC-9, AC-19).

All fixtures are synthetic. The opt-in test reads real exports from ITV_SHADOW_DOCS_DIR and only
ever asserts on and prints counts.
    python3 -m pytest tests/test_intake.py -v"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from itv import drive_intake as di
from itv import intake
from itv.records import PostKey, utc_iso
from itv.registry import Registry
from itv.telegram_workflow import KIND, build_consumer

POLLED = datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc)
CHAT = 1001


@pytest.fixture
def reg():
    with Registry(":memory:") as registry:
        yield registry


def entry(n, code, creator="@synthetic.one", summary=None, posted="2025-03-01 10:00:00"):
    return (f"{n}. Title {code}\n"
            f"Link: https://www.instagram.com/reel/{code}/\n"
            f"Creator: {creator}\n"
            "Media Type: Reel\nCategory: \nScope: \n"
            f"Summary: {summary or 'About ' + code}\n"
            "On-Screen Details: \n"
            f"Posted At: {posted}\n")


def report(stream="saved", *blocks, doc_id=None, day=10, header=(), name=None, revision=None,
           polled=POLLED):
    name = name or f"ITV {stream} 2026-01-{day:02d} 06:00"
    text = "\n".join([name, "Metadata header", "Source: synthetic", *header, "", *blocks])
    revision = revision or f"2026-01-{day:02d}T04:00:30.000000+00:00"
    return di.DriveDocument(stream=stream, doc_id=doc_id or f"{stream}-{day}",
                            modified_time=revision, observed_at=utc_iso(polled), text=text,
                            path=f"inbox/{stream}/{name}", name=name, revision=revision)


def seen(day):
    """The Doc name time 06:00 Israel (winter), in UTC."""
    return f"2026-01-{day:02d}T04:00:00Z"


def rows(reg, sql):
    with reg.transaction() as conn:
        return [dict(row) for row in conn.execute(sql)]


def post(reg, code):
    return reg.find_post(PostKey("instagram", code))


def messages(reg):
    return [i["payload"]["text"] for i in reg.intents(kind=KIND)]


# --- one transaction per Doc ---------------------------------------------------------------------

def test_stores_receipt_posts_evidence_and_checkpoint(reg):
    doc = report("saved", entry(1, "SynAaa"), entry(2, "SynBbb"))
    result = intake.ingest(reg, doc)
    counts = reg.counts()
    assert (counts["drive_receipt"], counts["post"], counts["post_evidence"], counts["gap"]) == (
        1, 2, 2, 0)
    assert result.post_ids == (post(reg, "SynAaa")["id"], post(reg, "SynBbb")["id"])
    assert not result.replayed and result.gaps == ()
    [receipt] = rows(reg, "SELECT * FROM drive_receipt")
    assert receipt["parse_state"] == "parsed"
    assert reg.get_state(di.NAMESPACE, f"doc:{doc.doc_id}") == {
        "revision": doc.revision, "sha256": doc.sha256}
    assert reg.current_evidence(post(reg, "SynAaa")["id"])["fields"]["summary"] == "About SynAaa"


@pytest.mark.parametrize("step", ["record_receipt", "upsert_post", "add_evidence", "record_gap",
                                  "add_intent", "set_receipt_state", "set_state"])
def test_a_crash_at_any_step_leaves_nothing_half_stored(reg, monkeypatch, step):
    doc = report("saved", entry(1, "SynAaa"), entry(2, "SynBbb"), header=["Gap: synthetic gap"])
    empty = reg.counts()
    real = getattr(reg, step)

    def crash(*args, **kwargs):
        real(*args, **kwargs)             # the step's own write must be undone too
        raise RuntimeError("crash")

    monkeypatch.setattr(reg, step, crash)
    with pytest.raises(RuntimeError):
        intake.ingest(reg, doc)
    assert reg.counts() == empty
    monkeypatch.undo()
    intake.ingest(reg, doc)
    assert reg.counts()["post"] == 2 and reg.counts()["gap"] == 1


def test_a_crash_in_the_parser_stores_nothing(reg, monkeypatch):
    empty = reg.counts()
    monkeypatch.setattr(intake.drive_parser, "parse", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        intake.ingest(reg, report("saved", entry(1, "SynAaa")))
    assert reg.counts() == empty


def test_replay_adds_nothing(reg):
    doc = report("saved", entry(1, "SynAaa"), header=["Gap: synthetic gap"])
    intake.ingest(reg, doc)
    before = reg.counts()
    result = intake.ingest(reg, doc)
    assert result.replayed and reg.counts() == before


def test_same_content_with_a_new_revision_is_only_checkpointed(reg):
    intake.ingest(reg, report("saved", entry(1, "SynAaa")))
    before = reg.counts()
    touched = report("saved", entry(1, "SynAaa"), revision="2026-01-11T09:00:00.000000+00:00")
    assert intake.ingest(reg, touched).replayed
    assert reg.counts() == before
    assert reg.get_state(di.NAMESPACE, "doc:saved-10")["revision"] == touched.revision


def test_a_corrected_doc_adds_a_revision_not_a_post(reg):
    intake.ingest(reg, report("saved", entry(1, "SynAaa")))
    intake.ingest(reg, report("saved", entry(1, "SynAaa", summary="Corrected"),
                              revision="2026-01-10T09:00:00.000000+00:00"))
    counts = reg.counts()
    assert (counts["post"], counts["drive_receipt"], counts["post_evidence"]) == (1, 2, 2)
    assert reg.current_evidence(post(reg, "SynAaa")["id"])["fields"]["summary"] == "Corrected"


# --- dedupe, selection, time ---------------------------------------------------------------------

def test_posts_are_deduped_by_case_preserved_shortcode_across_docs_and_streams(reg):
    intake.ingest(reg, report("saved", entry(1, "SynCase")))
    intake.ingest(reg, report("saved", entry(1, "SynCase"), entry(2, "syncase"), day=11))
    other = entry(1, "SynCase").replace("/reel/SynCase/", "/p/SynCase/?igsh=x")
    intake.ingest(reg, report("watchlist", other, day=12))
    intake.ingest(reg, report("backfill", entry(1, "SynCase"), day=13))
    assert reg.counts()["post"] == 2
    assert post(reg, "SynCase")["last_seen_at"] == seen(13)


@pytest.mark.parametrize("stream,selected", [("saved", 1), ("backfill", 1), ("watchlist", 0)])
def test_saved_and_backfill_select_and_watchlist_does_not(reg, stream, selected):
    intake.ingest(reg, report(stream, entry(1, "SynSel")))
    assert post(reg, "SynSel")["selected"] == selected


def test_a_watched_post_that_is_later_saved_becomes_selected_at_the_saved_time(reg):
    intake.ingest(reg, report("watchlist", entry(1, "SynSel"), day=10))
    intake.ingest(reg, report("saved", entry(1, "SynSel"), day=12))
    intake.ingest(reg, report("watchlist", entry(1, "SynSel"), day=13))
    found = post(reg, "SynSel")
    assert (found["selected"], found["first_seen_at"], found["selected_at"]) == (
        1, seen(10), seen(12))


def test_seen_at_is_the_doc_name_time_never_posted_at(reg):
    intake.ingest(reg, report("saved", entry(1, "SynTime", posted="2024-06-01 01:02:03")))
    found = post(reg, "SynTime")
    assert found["first_seen_at"] == found["last_seen_at"] == found["selected_at"] == seen(10)
    [evidence] = rows(reg, "SELECT first_seen_at FROM post_evidence")
    assert evidence["first_seen_at"] == seen(10)


def test_a_doc_name_without_a_time_uses_the_drive_time_not_now(reg):
    doc = report("saved", entry(1, "SynTime"), name="ITV saved untimed")
    result = intake.ingest(reg, doc)
    assert post(reg, "SynTime")["first_seen_at"] == "2026-01-10T04:00:30Z"
    assert [g.locator for g in result.gaps] == ["name"]


# --- gaps ----------------------------------------------------------------------------------------

def test_every_gap_line_is_recorded_and_sent_once(reg):
    doc = report("saved", entry(1, "SynAaa"),
                 header=["Gap: first unchecked period", "Gap: second unchecked period"])
    intake.ingest(reg, doc)
    intake.ingest(reg, doc)
    corrected = report("saved", entry(1, "SynAaa", summary="Corrected"),
                       header=["Gap: first unchecked period", "Gap: second unchecked period"],
                       revision="2026-01-10T09:00:00.000000+00:00")
    intake.ingest(reg, corrected)
    assert {r["reason"] for r in rows(reg, "SELECT reason FROM gap")} == {
        "first unchecked period", "second unchecked period"}
    for text in ("first unchecked period", "second unchecked period"):
        [message] = [m for m in messages(reg) if text in m]
        assert message.startswith("Gap") and doc.name in message
    assert len(messages(reg)) == 2


def test_the_same_gap_line_in_another_doc_is_another_period(reg):
    for day in (10, 11):
        intake.ingest(reg, report("saved", day=day,
                                  header=["Gap: cap reached", "No new saved posts."]))
    assert reg.counts()["gap"] == 2 and len(messages(reg)) == 2


def test_parser_gaps_are_recorded_and_reported_together(reg):
    broken = [entry(n, f"SynBad{n}").replace("https://www.instagram.com", "https://example.com")
              for n in (2, 3)]
    doc = report("saved", entry(1, "SynAaa"), *broken)
    result = intake.ingest(reg, doc)
    assert reg.counts()["post"] == 1
    assert [g.locator for g in result.gaps] == ["#2", "#3"]
    assert {r["receipt_id"] for r in rows(reg, "SELECT receipt_id FROM gap")} == {result.receipt_id}
    [message] = messages(reg)
    assert "#2" in message and "#3" in message
    [receipt] = rows(reg, "SELECT parse_state, gap_reason FROM drive_receipt")
    assert receipt["parse_state"] == "partial" and receipt["gap_reason"]


def test_an_empty_run_is_a_heartbeat(reg):
    result = intake.ingest(reg, report("saved", header=["No new saved posts."]))
    assert result.post_ids == () and result.gaps == () and messages(reg) == []
    assert rows(reg, "SELECT parse_state FROM drive_receipt") == [{"parse_state": "parsed"}]


def test_an_empty_run_with_a_gap_line_was_read_and_is_not_failed(reg):
    intake.ingest(reg, report("saved", header=["Gap: cap reached", "No new saved posts."]))
    assert rows(reg, "SELECT parse_state FROM drive_receipt") == [{"parse_state": "partial"}]
    assert len(messages(reg)) == 1


def test_an_unreadable_doc_is_marked_failed_and_reported(reg):
    result = intake.ingest(reg, report("saved", "nothing useful here"))
    assert [g.locator for g in result.gaps] == ["doc"]
    assert rows(reg, "SELECT parse_state FROM drive_receipt") == [{"parse_state": "failed"}]
    assert len(messages(reg)) == 1


# --- first-seen creators -------------------------------------------------------------------------

def test_first_seen_creators_are_saved_creators_minus_watched_ones(reg):
    intake.ingest(reg, report("saved", entry(1, "SynB1", "@Syn.New"),
                              entry(2, "SynW1", "@syn.watched"), entry(3, "SynN1", ""), day=11))
    intake.ingest(reg, report("saved", entry(1, "SynB0", "@syn.new"), day=10))
    intake.ingest(reg, report("backfill", entry(1, "SynK1", "@syn.backfill"), day=12))
    assert [c["creator"] for c in intake.first_seen_creators(reg)] == ["@syn.new", "@syn.watched"]
    intake.ingest(reg, report("watchlist", entry(1, "SynW2", "@Syn.Watched"), day=13))
    [candidate] = intake.first_seen_creators(reg)
    assert candidate == {"creator": "@syn.new", "first_seen_at": seen(10),
                         "post_url": "https://www.instagram.com/p/SynB0/"}
    assert reg.intents(kind=KIND) == []


def test_a_creator_line_that_is_not_a_handle_is_no_candidate(reg):
    intake.ingest(reg, report("saved", entry(1, "SynAaa", "not a handle!")))
    assert intake.first_seen_creators(reg) == []
    assert reg.counts()["post"] == 1


# --- with the Telegram consumer ------------------------------------------------------------------

class Api:
    def __init__(self):
        self.updates, self.sent = [], []

    async def get_updates(self, offset, timeout):
        return [u for u in self.updates if u["update_id"] >= offset]

    async def send(self, text, buttons=(), force_reply=False):
        self.sent.append(text)
        return len(self.sent)

    async def answer(self, callback_id, text):
        pass

    def submit(self, url):
        number = len(self.updates) + 1
        self.updates.append({"update_id": number, "message": {
            "message_id": number, "chat": {"id": CHAT}, "from": {"id": CHAT}, "text": url}})


def test_a_submitted_link_arriving_in_a_doc_is_matched_with_no_second_reply(reg):
    now = [datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)]
    bot = build_consumer(reg, chat_id=CHAT, clock=lambda: now[0])
    api = Api()
    api.submit("https://www.instagram.com/reel/SynManual/")
    asyncio.run(bot.poll_once(api))
    now[0] += timedelta(hours=18)
    doc = report("saved", entry(1, "SynManual"))
    intake.ingest(reg, doc)
    post_id = post(reg, "SynManual")["id"]
    assert reg.current_evidence(post_id)["receipt_id"]
    reg.set_disposition(post_id, "no_action", "synthetic")
    now[0] += timedelta(days=3)
    for _ in range(2):
        asyncio.run(bot.poll_once(api))
        intake.ingest(reg, doc)
    assert [t.split()[0] for t in api.sent] == ["Noted", "Result"]


def test_backlog_post_seen_again_in_a_later_doc_sends_nothing(reg):
    bot = build_consumer(reg, chat_id=CHAT, clock=lambda: POLLED,
                         backlog_until=seen(10))
    api = Api()
    first = report("saved", entry(1, "SynOld"), day=10)
    later = report("saved", entry(1, "SynOld", summary="Seen again"), entry(2, "SynFresh"), day=11)
    for doc in (first, later, first, later):
        intake.ingest(reg, doc)
    for code in ("SynOld", "SynFresh"):
        reg.set_disposition(post(reg, code)["id"], "no_action", "synthetic")
    asyncio.run(bot.poll_once(api))
    asyncio.run(bot.poll_once(api))
    assert len(api.sent) == 1 and "SynFresh" in api.sent[0]
    assert reg.counts()["post"] == 2


# --- real exports (opt in) -----------------------------------------------------------------------

def test_real_exports_ingest_twice_with_the_same_counts(reg):
    root = os.environ.get("ITV_SHADOW_DOCS_DIR")
    if not root:
        pytest.skip("ITV_SHADOW_DOCS_DIR is not set")
    documents = []
    for path in sorted(Path(root, "inbox").glob("*/*.txt")):
        stream, name = path.parent.name, path.stem
        revision = "2026-12-22T12:00:00.000000+00:00"
        documents.append(di.DriveDocument(
            stream=stream, doc_id=f"real-{len(documents)}", modified_time=revision,
            observed_at=revision, text=path.read_bytes().decode("utf-8-sig"), name=name,
            path=f"inbox/{stream}/{name}", revision=revision))
    assert documents, "no exports found"
    for document in documents:
        intake.ingest(reg, document)
    first = reg.counts()
    for document in documents:
        assert intake.ingest(reg, document).replayed
    assert reg.counts() == first
    selected = rows(reg, "SELECT sum(selected) AS n FROM post")[0]["n"]
    print(f"\ndocs={len(documents)} " + " ".join(f"{k}={v}" for k, v in first.items() if v)
          + f" selected={selected} candidates={len(intake.first_seen_creators(reg))}")
