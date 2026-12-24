"""The one ITV Telegram consumer (PLAN rev 7 § Drive intake step 6, merge prompt, I9; AC-2, AC-17).

Offline: a fake Bot API adapter, a temporary registry and a fake clock. Meta.ai arrivals are
written straight into the registry, since no Drive text format is assumed here.
    python3 -m pytest tests/test_itv_telegram_workflow.py -v"""
import asyncio
import socket
from datetime import datetime, timedelta, timezone

import pytest

from itv.records import (ExportDocument, PointerCandidate, PostKey, parse_post_url, utc_iso)
from itv.registry import Registry
from itv.telegram_workflow import KIND, NotSent, build_consumer, queue_message

CHAT, USER = 1001, 1001
START = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def network_calls(monkeypatch):
    calls = []

    def refuse(*args, **kwargs):
        calls.append(args)
        raise AssertionError("network used")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    yield calls
    assert calls == []


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class Api:
    """The three Bot API calls the consumer makes. `failures` are raised by `send`, in order."""

    def __init__(self):
        self.updates, self.sent, self.answers, self.failures = [], [], [], []
        self.next_update = 1
        self.next_message = 500

    async def get_updates(self, offset, timeout):
        return [u for u in self.updates if u["update_id"] >= offset]

    async def send(self, text, buttons=(), force_reply=False):
        if self.failures:
            failure = self.failures.pop(0)
            if failure is not None:
                raise failure
        self.next_message += 1
        self.sent.append({"id": self.next_message, "text": text, "force_reply": force_reply,
                          "buttons": [list(map(tuple, row)) for row in buttons]})
        return self.next_message

    async def answer(self, callback_id, text):
        self.answers.append((callback_id, text))

    # --- incoming ---------------------------------------------------------------------------

    def message(self, text, *, chat=CHAT, user=USER, reply_to=None):
        update_id, self.next_update = self.next_update, self.next_update + 1
        message = {"message_id": 10 + update_id, "chat": {"id": chat}, "from": {"id": user},
                   "text": text}
        if reply_to is not None:
            message["reply_to_message"] = {"message_id": reply_to}
        self.updates.append({"update_id": update_id, "message": message})
        return update_id

    def tap(self, data, *, chat=CHAT, user=USER):
        update_id, self.next_update = self.next_update, self.next_update + 1
        self.updates.append({"update_id": update_id, "callback_query": {
            "id": f"cb{update_id}", "from": {"id": user}, "data": data,
            "message": {"message_id": 1, "chat": {"id": chat}}}})
        return update_id

    def texts(self, *needles):
        return [m["text"] for m in self.sent if all(n in m["text"] for n in needles)]

    def button(self, label, *needles):
        for message in reversed(self.sent):
            if all(n in message["text"] for n in needles):
                for row in message["buttons"]:
                    for text, data in row:
                        if label in text:
                            return data
        raise AssertionError(f"no button {label!r} in {self.sent}")


@pytest.fixture
def db(tmp_path):
    return tmp_path / "registry.sqlite"


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def reg(request, tmp_path):
    """On disk only for the tests that reopen it (`db`): the HDD makes every commit slow."""
    path = request.getfixturevalue("db") if "db" in request.fixturenames else ":memory:"
    with Registry(path) as registry:
        yield registry


@pytest.fixture
def api():
    return Api()


def consumer(reg, clock, **kwargs):
    return build_consumer(reg, chat_id=CHAT, user_id=USER, clock=clock, **kwargs)


def poll(bot, api, times=1):
    async def run():
        for _ in range(times):
            await bot.poll_once(api)

    asyncio.run(run())


def arrive(reg, url, doc="doc-1", at=START, selected=True):
    """A Saved report delivering this post, as the poller and parser will store it."""
    key = parse_post_url(url)
    receipt = reg.record_receipt(ExportDocument("saved", doc, utc_iso(at), utc_iso(at),
                                                text=f"{doc}:{url}"))
    post_id = reg.upsert_post(key, seen_at=at, selected=selected).id
    reg.add_evidence(post_id, {"url": key.canonical_url, "title": "t"}, receipt_id=receipt.id,
                     seen_at=at)
    return post_id


def post_id_of(reg, shortcode, platform="instagram"):
    return reg.find_post(PostKey(platform, shortcode))["id"]


def ig(code, kind="p"):
    return f"https://www.instagram.com/{kind}/{code}/"


def initial_replies(api, code):
    """The one disposition-or-gap message of a post (acks and save requests are neither)."""
    return [t for t in api.texts(code) if t.startswith(("Result", "Gap"))]


# --- AC-2 ----------------------------------------------------------------------------------------

def test_selected_post_resolves_once(reg, db, clock, api):
    bot = consumer(reg, clock)
    api.message(f"look https://www.instagram.com/reel/BotFirst/?igsh=abc&utm_source=x")
    api.message(ig("BotFirst"))                       # the same selection again
    arrive(reg, ig("SavedFirst", "tv"))
    api.message(ig("SavedFirst", "reel"))
    api.message(ig("Missing"))
    poll(bot, api)
    assert reg.counts()["post"] == 3
    assert len(api.texts("Save it in Instagram", "BotFirst")) == 1
    assert len(api.texts("Save it in Instagram", "Missing")) == 1
    assert api.texts("Save it in Instagram", "SavedFirst") == []

    bot_first = arrive(reg, ig("BotFirst"), doc="doc-2")
    saved_first = post_id_of(reg, "SavedFirst")
    listicle = arrive(reg, ig("Listicle"), doc="doc-3")
    bait = arrive(reg, ig("Bait"), doc="doc-3")
    for name in ("Herdr", "Graphify"):
        entity = reg.upsert_entity(PointerCandidate(name)).id
        reg.link_save(entity, listicle)
    reg.set_lifecycle(reg.find_entity("Herdr", "tool")["id"], "Adopted", actor="seed",
                      reason="installed")
    with reg.transaction() as conn:
        conn.execute("INSERT INTO audit (audit_key, entity_id, at, disposition)"
                     " VALUES ('a1', ?, ?, 'shortlist')",
                     (reg.find_entity("Graphify", "tool")["id"], utc_iso(START)))
    reg.set_disposition(bot_first, "shortlist", "one strong candidate")
    reg.set_disposition(saved_first, "no_action", "already owned")
    reg.set_disposition(listicle, "shortlist", "two tools")
    reg.set_disposition(bait, "comment_bait", "no tool is named")
    poll(bot, api, times=2)
    clock.advance(hours=37)
    poll(bot, api, times=2)

    for code in ("BotFirst", "SavedFirst", "Listicle", "Bait", "Missing"):
        assert len(initial_replies(api, code)) == 1, code
    [listing] = initial_replies(api, "Listicle")
    assert "Herdr: Adopted" in listing and "Graphify: shortlist" in listing
    assert initial_replies(api, "Missing")[0].startswith("Gap")
    assert initial_replies(api, "Bait")[0].count("comment bait") == 1

    # Restart and have Telegram redeliver everything: nothing new, no row changes.
    before, sent = reg.counts(), len(api.sent)
    with Registry(db) as again:
        again.set_state("itv_bot", "offset", 0)
        restarted = consumer(again, clock)
        restarted.recover()
        poll(restarted, api, times=2)
    assert len(api.sent) == sent
    assert reg.counts() == before


# --- AC-17 ---------------------------------------------------------------------------------------

def test_sends_each_logical_reply_once(reg, db, clock, api):
    decided = []
    bot = consumer(reg, clock, callbacks={"apr": lambda rest, ctx: decided.append(rest)})
    posts = [arrive(reg, ig(f"Post{n}"), doc=f"d{n}") for n in range(4)]
    for post_id in posts:
        reg.set_disposition(post_id, "no_action", "nothing new")
    for plan in ("plan-a", "plan-b"):     # a digest: each proposal has its own authorization
        for _ in range(2):
            queue_message(reg, f"proposal:{plan}:v1", f"Proposal {plan}",
                          [[("Approve", f"apr:{plan}:1:ok"), ("Decline", f"apr:{plan}:1:no")]])
    poll(bot, api, times=3)
    with Registry(db) as other:           # a second dispatcher over the same outbox
        poll(consumer(other, clock), api)
    bot.recover()
    poll(bot, api, times=2)

    for n in range(4):
        assert len(api.texts(f"/p/Post{n}/")) == 1
    assert len(api.texts("Proposal plan-a")) == 1 and len(api.texts("Proposal plan-b")) == 1
    api.tap(api.button("Approve", "plan-a"))
    poll(bot, api)
    assert decided == ["plan-a:1:ok"]
    assert all(i["state"] == "done" for i in reg.intents(kind=KIND))


# --- selection, gap and follow-up ----------------------------------------------------------------

def test_gap_after_36h_then_late_match_sends_keyed_followup(reg, clock, api):
    bot = consumer(reg, clock)
    api.message(ig("Late"))
    poll(bot, api)
    clock.advance(hours=25)
    poll(bot, api)
    assert api.texts("Gap") == []                            # one report a day: not late yet
    clock.advance(hours=10, minutes=59)
    poll(bot, api)
    assert api.texts("Gap") == []
    clock.advance(minutes=2)
    poll(bot, api, times=3)
    assert len(api.texts("Gap", "Late")) == 1
    post_id = post_id_of(reg, "Late")
    assert reg.get_post(post_id)["disposition"] is None      # the selection stays open
    assert reg.counts()["gap"] == 1

    arrive(reg, ig("Late"), at=clock.now)
    poll(bot, api, times=2)
    reg.set_disposition(post_id, "shortlist", "worth a look")
    poll(bot, api, times=2)
    assert len(api.texts("Follow-up", "arrived", "Late")) == 1
    assert len(api.texts("Result", "shortlist", "Late")) == 1
    assert {f"tg:post:{post_id}:followup", f"tg:post:{post_id}:result"} <= {
        i["key"] for i in reg.intents(kind=KIND)}


def test_match_within_36h_sends_no_gap_and_no_followup(reg, clock, api):
    bot = consumer(reg, clock)
    api.message(ig("Quick"))
    poll(bot, api)
    reg.set_disposition(arrive(reg, ig("Quick")), "no_action", "owned")
    clock.advance(days=3)
    poll(bot, api, times=2)
    assert api.texts("Gap") == [] and api.texts("Follow-up") == []
    assert len(api.texts("Result", "Quick")) == 1


def test_unsent_gap_notice_is_dropped_when_the_match_arrives_first(reg, clock, api):
    bot = consumer(reg, clock)
    api.message(ig("Raced"))
    poll(bot, api)
    clock.advance(hours=37)
    bot.refresh()                       # the notice is queued but not yet sent
    arrive(reg, ig("Raced"), at=clock.now)
    poll(bot, api, times=2)
    assert api.texts("Gap") == [] and api.texts("Follow-up") == []


def test_manual_link_gap_hours_is_configurable(reg, clock, api):
    bot = consumer(reg, clock, manual_link_gap_hours=2)
    api.message(ig("Soon"))
    poll(bot, api)
    clock.advance(hours=1, minutes=59)
    poll(bot, api)
    assert api.texts("Gap") == []
    clock.advance(minutes=2)
    poll(bot, api, times=2)
    assert len(api.texts("Gap", "Soon", "after 2 h")) == 1
    assert len(api.texts("Save it in Instagram", "within 2 h")) == 1


@pytest.mark.parametrize("hours", [0, -1, None, "36"])
def test_manual_link_gap_hours_must_be_a_positive_number(reg, clock, hours):
    with pytest.raises(ValueError):
        consumer(reg, clock, manual_link_gap_hours=hours)


def test_no_message_names_meta_ai(reg, clock, api):
    bot = consumer(reg, clock)
    api.message(ig("Named"))
    api.message(ig("Named"))
    poll(bot, api)
    clock.advance(hours=37)
    poll(bot, api)
    arrive(reg, ig("Named"), at=clock.now)
    poll(bot, api)
    assert len(api.sent) == 4
    assert api.texts("Meta") == []
    assert len(api.texts("after 36 h", "Named")) == 1


# --- backlog (Dan 2026-12-22) --------------------------------------------------------------------

@pytest.mark.parametrize("minutes,replies", [(-1, 0), (0, 0), (1, 1)])
def test_backlog_posts_get_no_reply_of_their_own(reg, clock, api, minutes, replies):
    bot = consumer(reg, clock, backlog_until=START)
    post_id = arrive(reg, ig("Old"), at=START + timedelta(minutes=minutes))
    reg.set_disposition(post_id, "no_action", "owned")
    poll(bot, api, times=3)
    assert len(api.texts("Old")) == replies


def test_without_backlog_until_every_selected_post_gets_one_reply(reg, clock, api):
    bot = consumer(reg, clock)
    for n, days in enumerate((-400, 0, 1)):
        reg.set_disposition(arrive(reg, ig(f"Any{n}"), doc=f"d{n}", at=START + timedelta(days=days)),
                            "no_action", "owned")
    poll(bot, api, times=3)
    assert [len(api.texts(f"Any{n}")) for n in range(3)] == [1, 1, 1]


def test_a_link_dan_submits_himself_is_answered_even_if_it_is_backlog(reg, clock, api):
    bot = consumer(reg, clock, backlog_until=START)
    post_id = arrive(reg, ig("Asked"), at=START - timedelta(days=1))
    api.message(ig("Asked"))
    poll(bot, api)
    reg.set_disposition(post_id, "no_action", "owned")
    poll(bot, api, times=2)
    assert len(api.texts("Result", "Asked")) == 1


def test_a_watched_post_saved_after_the_backlog_time_is_answered(reg, clock, api):
    bot = consumer(reg, clock, backlog_until=START)
    arrive(reg, ig("Watched"), at=START - timedelta(days=1), selected=False)
    post_id = arrive(reg, ig("Watched"), doc="doc-2", at=START + timedelta(days=1))
    reg.set_disposition(post_id, "no_action", "owned")
    poll(bot, api, times=2)
    assert len(api.texts("Result", "Watched")) == 1


def test_message_with_several_links_and_non_links(reg, clock, api):
    bot = consumer(reg, clock)
    api.message(f"both: {ig('One')}, {ig('Two')}.")
    api.message("hello there")
    api.message("https://www.instagram.com/someprofile/")
    api.message("/start")
    poll(bot, api)
    assert reg.counts()["post"] == 2
    assert len(api.texts("Send an Instagram")) == 3


# --- authentication ------------------------------------------------------------------------------

@pytest.mark.parametrize("who", [{"chat": 666}, {"user": 666}, {"chat": -1001, "user": 666}])
def test_unauthorized_messages_and_callbacks_change_nothing(reg, clock, api, who):
    called = []
    bot = consumer(reg, clock, callbacks={"apr": lambda rest, ctx: called.append(rest)})
    api.message(ig("Intruder"), **who)
    api.tap("apr:plan:1:ok", **who)
    api.tap("merge:1:yes", **who)
    poll(bot, api)
    assert called == [] and api.sent == [] and api.answers == []
    assert reg.counts()["post"] == 0 and reg.counts()["outbox"] == 0
    assert reg.get_state("itv_bot", "offset") == api.next_update      # not redelivered forever


# --- pick list and merge confirmation ------------------------------------------------------------

def picklist(reg, post_id, names):
    ids = []
    for name in names:
        ids.append(reg.upsert_entity(PointerCandidate(name)).id)
        reg.link_save(ids[-1], post_id)
    reg.add_intent(f"picklist:{post_id}", "listicle_picklist",
                   {"post_id": post_id, "entity_ids": ids})
    return ids


def test_picklist_queues_one_audit_request_per_pick(reg, clock, api):
    bot = consumer(reg, clock)
    post_id = arrive(reg, ig("Carousel"))
    ids = picklist(reg, post_id, ["Alpha", "Beta", "Gamma"])
    poll(bot, api, times=2)
    assert len(api.texts("Pick", "Carousel")) == 1
    beta = api.button("Beta", "Pick")
    api.tap(beta)
    api.tap(beta)                                   # a second tap
    api.tap(f"pick:{post_id}:999999")               # not offered
    api.tap("pick:999999:1")
    api.tap("pick:nonsense")
    poll(bot, api, times=2)
    [request] = reg.intents(kind="audit_request")
    assert request["payload"] == {"post_id": post_id, "entity_id": ids[1]}
    assert request["state"] == "pending"            # the research pipeline consumes it
    assert len(api.texts("Queued", "Beta")) == 1
    assert "already" in api.answers[1][1].lower()
    assert len(api.answers) == 5


def test_a_backlog_listicle_offers_no_pick_list_until_dan_submits_the_link(reg, clock, api):
    bot = consumer(reg, clock, backlog_until=START)
    old = arrive(reg, ig("OldList"))
    picklist(reg, old, ["Alpha"])
    fresh = arrive(reg, ig("NewList"), doc="doc-2", at=START + timedelta(minutes=1))
    picklist(reg, fresh, ["Beta"])
    poll(bot, api, times=2)
    assert api.texts("OldList") == [] and len(api.texts("Pick what", "NewList")) == 1
    api.message(ig("OldList"))
    poll(bot, api, times=2)
    assert len(api.texts("Pick what", "OldList")) == 1


def test_expired_and_unrelated_callbacks_change_nothing(reg, clock, api):
    bot = consumer(reg, clock)
    post_id = arrive(reg, ig("Carousel"))
    picklist(reg, post_id, ["Alpha"])
    reg.upsert_entity(PointerCandidate("Graph Tool"))
    reg.upsert_entity(PointerCandidate("GraphTool"))
    poll(bot, api, times=2)
    pick, merge = api.button("Alpha", "Pick"), api.button("Same", "Graph")
    clock.advance(days=15)
    before = reg.counts()
    api.tap(pick)
    api.tap(merge)
    api.tap("act_ok:abc:1")                         # a legacy-bot button
    api.tap("")
    poll(bot, api)
    after = reg.counts()
    assert after["entity"] == before["entity"]
    assert reg.intents(kind="audit_request") == []
    assert len(reg.merge_candidates()) == 1
    assert ["expired" in text.lower() for _, text in api.answers[:2]] == [True, True]
    assert len(api.answers) == 4


@pytest.mark.parametrize("label, entities, rejected", [("Same", 1, 0), ("Different", 2, 1)])
def test_ambiguous_pair_asks_once_and_applies_the_answer(reg, clock, api, label, entities,
                                                         rejected):
    bot = consumer(reg, clock)
    first = reg.upsert_entity(PointerCandidate("Graph Tool")).id
    reg.upsert_entity(PointerCandidate("GraphTool"))
    poll(bot, api, times=3)
    assert len(api.texts("Graph Tool", "GraphTool")) == 1
    data = api.button(label, "Graph Tool")
    api.tap(data)
    api.tap(data)
    poll(bot, api, times=2)
    assert reg.counts()["entity"] == entities
    assert reg.get_entity(first) is not None
    assert reg.merge_candidates() == []
    assert len(reg.merge_candidates(status="rejected")) == rejected
    assert "already" in api.answers[-1][1].lower()


# --- delivery certainty --------------------------------------------------------------------------

def one_result(reg):
    reg.set_disposition(arrive(reg, ig("Once")), "no_action", "owned")


def test_ambiguous_send_is_uncertain_and_not_retried_on_its_own(reg, clock, api):
    bot = consumer(reg, clock)
    one_result(reg)
    api.failures = [TimeoutError("may have arrived")]
    poll(bot, api, times=4)
    assert [t for t in api.texts("Once") if t.startswith("Result")] == []   # no blind retry
    notices = api.texts("may not have reached you")
    assert len(notices) == 1 and "Once" in notices[0]
    api.tap(api.button("Resend", "may not have reached you"))
    poll(bot, api, times=3)
    assert len([t for t in api.texts("Once") if t.startswith("Result")]) == 1
    assert all(i["state"] == "done" for i in reg.intents(kind=KIND))


def test_dan_confirming_receipt_closes_the_uncertain_send(reg, clock, api):
    bot = consumer(reg, clock)
    one_result(reg)
    api.failures = [TimeoutError()]
    poll(bot, api, times=2)
    api.tap(api.button("got it", "may not have reached you"))
    poll(bot, api, times=3)
    assert [t for t in api.texts("Once") if t.startswith("Result")] == []
    assert all(i["state"] == "done" for i in reg.intents(kind=KIND))


def test_interrupted_send_is_reconciled_before_any_retry(reg, db, clock, api):
    bot = consumer(reg, clock)
    one_result(reg)
    api.failures = [KeyboardInterrupt()]            # the process dies mid-send
    with pytest.raises(KeyboardInterrupt):
        poll(bot, api)
    with Registry(db) as again:
        restarted = consumer(again, clock)
        restarted.recover()
        [intent] = again.intents(state="uncertain", kind=KIND)
        restarted.reconcile(lambda key, payload: None)          # unknown: stays put
        assert again.intents(state="uncertain", kind=KIND)
        restarted.reconcile(lambda key, payload: False)         # proven not sent: retry
        poll(restarted, api, times=2)
    assert len([t for t in api.texts("Once") if t.startswith("Result")]) == 1


def test_reconcile_marks_a_proven_delivery_done(reg, clock, api):
    bot = consumer(reg, clock)
    one_result(reg)
    api.failures = [TimeoutError()]
    poll(bot, api)
    bot.reconcile(lambda key, payload: True)
    poll(bot, api, times=2)
    assert api.sent == []
    assert [i["state"] for i in reg.intents(kind=KIND)] == ["done"]


def test_definite_failures_are_retried_and_rate_limits_pause(reg, clock, api):
    bot = consumer(reg, clock)
    for n in range(2):
        reg.set_disposition(arrive(reg, ig(f"Rate{n}"), doc=f"r{n}"), "no_action", "owned")
    api.failures = [NotSent("flood", retry_after=30)]
    poll(bot, api)
    assert api.sent == []
    poll(bot, api)                                   # still inside the pause
    assert api.sent == []
    clock.advance(seconds=31)
    api.failures = [NotSent("connect failed")]
    poll(bot, api, times=3)
    assert len(api.texts("Result")) == 2
    assert all(i["state"] == "done" for i in reg.intents(kind=KIND))


def test_permanent_failure_stops_retrying_and_is_reported(reg, clock, api):
    bot = consumer(reg, clock)
    one_result(reg)
    api.failures = [NotSent("bad request", retryable=False)]
    poll(bot, api, times=4)
    assert [t for t in api.texts("Once") if t.startswith("Result")] == []
    assert len(api.texts("could not be delivered")) == 1


def test_overlong_replies_are_cut_to_the_telegram_limit(reg, clock, api):
    bot = consumer(reg, clock)
    reg.set_disposition(arrive(reg, ig("Long")), "no_action", "x" * 9000)
    poll(bot, api)
    assert len(api.sent[0]["text"]) <= 4096
    with pytest.raises(ValueError):
        queue_message(reg, "k", "text", [[("b", "p:" + "x" * 70)]])


# --- registered callbacks ------------------------------------------------------------------------

def test_register_callback_refuses_duplicates_and_reserved_prefixes(reg, clock):
    bot = consumer(reg, clock)
    bot.register_callback("apr", lambda rest, ctx: None)
    for prefix in ("apr", "pick", "merge", "resend", "a:b", ""):
        with pytest.raises(ValueError):
            bot.register_callback(prefix, lambda rest, ctx: None)


def test_failing_callback_rolls_back_and_can_be_tapped_again(reg, clock, api):
    attempts = []

    def handler(rest, ctx):
        ctx.registry.set_state("lane7", "decided", rest)
        attempts.append(ctx.update_id)
        if len(attempts) == 1:
            raise RuntimeError("boom")
        return "Recorded"

    bot = consumer(reg, clock, callbacks={"apr": handler})
    api.tap("apr:v1")
    poll(bot, api)
    assert reg.get_state("lane7", "decided") is None
    assert len(api.texts("tap it again")) == 1
    second = api.tap("apr:v1")
    poll(bot, api)
    assert reg.get_state("lane7", "decided") == "v1"
    assert api.answers[-1] == (f"cb{second}", "Recorded")


def test_approval_notes_arrive_only_as_a_reply_to_the_question(reg, clock, api):
    notes = []

    def on_tap(rest, ctx):
        ctx.ask_text(f"notes:{rest}", f"Notes for {rest}?", rest)

    def on_text(text, data, ctx):
        notes.append((data, text, ctx.user_id))

    bot = consumer(reg, clock)
    bot.register_callback("apr", on_tap, on_text=on_text)
    api.tap("apr:plan-a")
    poll(bot, api, times=2)
    [question] = [m for m in api.sent if m["force_reply"]]
    api.message("do it but only the rule")                  # not a reply: never guessed
    api.message("do it but only the rule", reply_to=424242)
    api.message("from someone else", reply_to=question["id"], user=666)
    poll(bot, api)
    assert notes == []
    api.message("only the rule", reply_to=question["id"])
    poll(bot, api)
    assert notes == [("plan-a", "only the rule", USER)]


# --- YouTube -------------------------------------------------------------------------------------

VIDEO = "dQw4w9WgXcQ"


def test_youtube_without_a_caption_path_reports_the_gap(reg, clock, api):
    bot = consumer(reg, clock)
    api.message(f"https://youtu.be/{VIDEO}")
    api.message(f"https://www.youtube.com/watch?v={VIDEO}")
    poll(bot, api, times=2)
    clock.advance(hours=25)
    poll(bot, api)
    assert len(api.texts("Gap", VIDEO)) == 1
    assert api.texts("Save it in Instagram") == []
    assert reg.counts()["post"] == 1 and reg.counts()["gap"] == 1


def test_youtube_uses_the_exact_video_id(reg, clock, api):
    asked = []

    def acquire(video_id):
        asked.append(video_id)
        return {"video_id": video_id, "text": "captions"}

    bot = consumer(reg, clock, youtube_acquire=acquire)
    api.message(f"https://www.youtube.com/shorts/{VIDEO}")
    api.message(f"https://youtu.be/{VIDEO}?si=x")
    poll(bot, api)
    assert asked == [VIDEO]
    [job] = reg.intents(kind="youtube_evidence")
    assert job["payload"] == {"post_id": post_id_of(reg, VIDEO, "youtube"), "video_id": VIDEO,
                              "text": "captions"}
    assert api.texts("Gap") == []


@pytest.mark.parametrize("outcome", [None, {"video_id": "AAAAAAAAAAA", "text": "wrong video"},
                                     {"video_id": VIDEO, "text": " "}, RuntimeError("no captions")])
def test_youtube_substitution_or_failure_is_a_gap(reg, clock, api, outcome):
    def acquire(video_id):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    bot = consumer(reg, clock, youtube_acquire=acquire)
    api.message(f"https://youtu.be/{VIDEO}")
    poll(bot, api)
    assert reg.intents(kind="youtube_evidence") == []
    assert len(api.texts("Gap", VIDEO)) == 1


# --- the script's Bot adapter --------------------------------------------------------------------

def test_adapter_separates_unsent_from_uncertain(tmp_path):
    import httpx
    from telegram import error

    import itv_bot

    def chained(exc, cause):
        exc.__cause__ = cause
        return exc

    class Bot:
        failure = None

        async def send_message(self, **kwargs):
            raise self.failure

    api = itv_bot.TelegramApi(Bot(), CHAT)

    def outcome(failure):
        api.bot.failure = failure
        with pytest.raises(Exception) as raised:
            asyncio.run(api.send("hi"))
        return raised.value

    assert outcome(error.RetryAfter(7)).retry_after == 7
    assert outcome(error.BadRequest("nope")).retryable is False
    assert outcome(error.Forbidden("blocked")).retryable is False
    assert outcome(chained(error.NetworkError("x"), httpx.ConnectError("x"))).retryable is True
    assert not isinstance(outcome(error.TimedOut()), NotSent)
    assert not isinstance(outcome(chained(error.NetworkError("x"), httpx.ReadError("x"))), NotSent)


def test_adapter_updates_have_the_bot_api_shape(reg, clock):
    from telegram import Update

    import itv_bot

    raw = {"update_id": 5, "message": {
        "message_id": 9, "date": 1765785600, "text": ig("Shape"),
        "chat": {"id": CHAT, "type": "private"},
        "from": {"id": USER, "is_bot": False, "first_name": "D"}}}

    class Bot:
        async def get_updates(self, **kwargs):
            assert kwargs["offset"] == 0 and set(kwargs["allowed_updates"]) == {"message",
                                                                               "callback_query"}
            return [Update.de_json(raw, None)]

        async def send_message(self, **kwargs):
            return type("M", (), {"message_id": 1})()

    api = itv_bot.TelegramApi(Bot(), CHAT)
    asyncio.run(consumer(reg, clock).poll_once(api))
    assert reg.find_post(PostKey("instagram", "Shape"))["selected"] == 1


def test_only_one_consumer_process_per_registry(tmp_path):
    import itv_bot

    first = itv_bot.acquire_lock(tmp_path / "registry.sqlite")
    with pytest.raises(SystemExit):
        itv_bot.acquire_lock(tmp_path / "registry.sqlite")
    first.close()
    itv_bot.acquire_lock(tmp_path / "registry.sqlite").close()
