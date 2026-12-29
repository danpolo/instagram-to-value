"""Selections, replies and button taps for the one ITV Telegram consumer (PLAN rev 7 § Drive
intake step 6, merge prompt, I9).

    consumer = build_consumer(registry, chat_id=..., user_id=..., callbacks={"apr": on_approval})
    consumer.recover()                      # once, on startup
    await consumer.poll_once(api)           # forever

`api` is the transport (scripts/itv_bot.py): `get_updates(offset, timeout)` returning Bot API
update dicts, `send(text, buttons, force_reply)` returning the message id, and
`answer(callback_id, text)`. `send` raises NotSent only when nothing left the host or Telegram
refused it; any other exception leaves the delivery `uncertain`, never retried until reconciled.

Every message is an `outbox` intent (`queue_message`), so each logical key is sent once and any
lane can queue one. Only Dan's chat and user are heard. Nothing is ever fetched from Instagram.

Intents this consumer reads or writes besides its own messages:
  listicle_picklist  in   {"post_id", "entity_ids"}            -> one button per entity
  audit_request      out  {"post_id", "entity_id"}             when Dan picks one
                          plus "revisit" when he asks for a new check of a used tool

A pick of a tool Dan has tried, adopted or rejected queues no research: `ask_used` asks first.
The pipeline says a post is resolved by calling `registry.set_disposition`. A submitted YouTube
link is read by the pass (`itv.references`), never here.

`manual_link_gap_hours` is how long a submitted link may wait for a report before Dan is told.
`backlog_until` (optional) marks the backlog: a post first selected at or before it gets no result
or pick list of its own, unless Dan submitted the link himself. Keep it set, or they become due.
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from itv import references
from itv.audit import latest_audit
from itv.records import Gap, Lifecycle, digest, parse_post_url, utc_iso

KIND = "telegram_send"
NAMESPACE = "itv_bot"
MANUAL_LINK_GAP_HOURS = 36          # one report a day, so a new save can take a day to arrive
PROMPT_TTL = timedelta(days=14)     # pick-list and merge buttons; other lanes bound their own
MESSAGE_LIMIT = 4000                # Telegram refuses more than 4096
CALLBACK_LIMIT = 64                 # bytes
MAX_ATTEMPTS = 5
PICKS_PER_MESSAGE = 20
_RESERVED = frozenset({"pick", "used", "merge", "resend"})
_USAGE = "Send an Instagram post/reel link or a YouTube video link."
_META_GAP = "meta_evidence_missing"
# Recorded by a revision that read links in the bot; the pass reads them since.
_OLD_YOUTUBE_GAP = "youtube_evidence_unavailable"

logger = logging.getLogger("itv.telegram")


class NotSent(Exception):
    """The message certainly did not reach Telegram, or Telegram refused it."""

    def __init__(self, reason, *, retryable=True, retry_after=None):
        super().__init__(reason)
        self.retryable = retryable
        self.retry_after = retry_after


def queue_message(registry, key, text, buttons=(), *, unless_matched=None, reply_to=None):
    """Queue one logical message; a repeated `key` is ignored. True if newly queued.

    `buttons` is a list of rows of (label, callback_data); data is "<prefix>:<rest>".
    """
    buttons = [[[label, data] for label, data in row] for row in buttons]
    for row in buttons:
        for _, data in row:
            if len(data.encode()) > CALLBACK_LIMIT:
                raise ValueError(f"callback data over {CALLBACK_LIMIT} bytes: {data!r}")
    if len(text) > MESSAGE_LIMIT:
        text = text[:MESSAGE_LIMIT - 1] + "…"
    payload = {"text": text, "buttons": buttons}
    if unless_matched is not None:
        payload["unless_matched"] = unless_matched
    if reply_to is not None:
        payload["reply_prefix"], payload["reply_data"] = reply_to
    return registry.add_intent(f"tg:{key}", KIND, payload)


def _day(stamp):
    found = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return f"{found.astimezone(ZoneInfo('Asia/Jerusalem')):%d %b %Y}"


def _last_event(registry, entity_id):
    """The lifecycle event that put the entity where it is."""
    with registry.transaction() as conn:
        return conn.execute("SELECT id, at FROM entity_event WHERE entity_id = ?"
                            " ORDER BY id DESC LIMIT 1", (entity_id,)).fetchone()


def _recheck_queued(registry, entity_id):
    def is_it(queued):              # it may have been merged into this one since
        return queued == entity_id or (registry.survivor(queued) or {}).get("id") == entity_id

    return any(i["payload"].get("revisit") and is_it(i["payload"]["entity_id"])
               for state in ("pending", "in_flight", "uncertain")
               for i in registry.intents(state=state, kind="audit_request"))


def ask_used(registry, post_id, entity, *, now):
    """Ask whether a used tool Dan picked should be checked again. One open question per tool;
    once it is answered, expired or overtaken, the next pick asks a new one. Each question has
    its own number, so an earlier one's buttons do nothing. Returns what to tell him."""
    entity_id, name = entity["id"], entity["display_name"]
    with registry.transaction():
        if _recheck_queued(registry, entity_id):
            return f"{name} is already queued."
        event = _last_event(registry, entity_id)
        state_key = f"prompt:used:{entity_id}"
        asked = registry.get_state(NAMESPACE, state_key)
        if (asked and asked["event"] == event["id"] and not asked["answer"]
                and utc_iso(now) < asked["expires_at"]):
            return f"Already asked about {name}. Use the buttons under that message."
        status = entity["lifecycle"].lower()
        last = latest_audit(registry, entity_id, researched=True)
        checked = "No earlier check on record."
        if last:
            reasons = "; ".join(last["findings"]["verdict"]["reasons"])
            checked = (f"Last check {_day(last['at'])}: "
                       f"{last['disposition'].replace('_', ' ')}. {reasons}")[:600]
        number = asked["number"] + 1 if asked else 1
        data = f"used:{entity_id}:{post_id}:{event['id']}:{number}"
        queue_message(
            registry, f"used:{post_id}:{entity_id}:{event['id']}:{number}",
            f"{name}: already {status} ({_day(event['at'])}).\n{checked}\nCheck it again?",
            [[("Check again", f"{data}:yes"), ("Leave it", f"{data}:no")]])
        registry.set_state(NAMESPACE, state_key, {
            "post_id": post_id, "event": event["id"], "number": number, "answer": "",
            "expires_at": utc_iso(now + PROMPT_TTL)})
    return f"{name}: already {status}"


@dataclass
class Context:
    """What a registered handler gets. It runs inside one registry transaction: record decisions
    and queue work here, and leave external effects to whoever consumes the intents."""
    registry: object
    prefix: str
    update_id: int
    chat_id: int
    user_id: int
    now: datetime
    callback_id: str = ""

    def send(self, key, text, buttons=()):
        return queue_message(self.registry, key, text, buttons)

    def ask_text(self, key, text, data):
        """Ask Dan to reply in words; only a reply to this message reaches `on_text`."""
        return queue_message(self.registry, key, text, reply_to=(self.prefix, data))


class Consumer:
    def __init__(self, registry, *, chat_id, user_id, clock=None,
                 manual_link_gap_hours=MANUAL_LINK_GAP_HOURS, backlog_until=None):
        if type(manual_link_gap_hours) not in (int, float) or not manual_link_gap_hours > 0:
            raise ValueError("manual_link_gap_hours must be a positive number")
        self.gap_hours = manual_link_gap_hours
        self.backlog_until = None if backlog_until is None else utc_iso(backlog_until)
        self.registry = registry
        self.chat_id, self.user_id = str(chat_id), str(user_id)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._handlers = {}
        self._paused_until = None

    def register_callback(self, prefix, handler, *, on_text=None):
        """`handler(rest, ctx)` gets taps on "<prefix>:<rest>" and may return the toast text.
        `on_text(text, data, ctx)` gets replies to its `ctx.ask_text` questions."""
        if not prefix or ":" in prefix or prefix in _RESERVED or prefix in self._handlers:
            raise ValueError(f"callback prefix not available: {prefix!r}")
        self._handlers[prefix] = (handler, on_text)

    async def poll_once(self, api, *, timeout=25):
        """One round: take updates, then send whatever is due. The offset moves only after an
        update is committed, so a crash redelivers it and the replay is recognised."""
        offset = self.registry.get_state(NAMESPACE, "offset", 0)
        for update in await api.get_updates(offset, timeout):
            answer = self.handle_update(update)
            self.registry.set_state(NAMESPACE, "offset", update["update_id"] + 1)
            if answer:
                try:
                    await api.answer(*answer)
                except Exception as exc:       # a toast; the decision is already stored
                    logger.warning("could not answer a callback: %s", type(exc).__name__)
        self.refresh()
        await self.dispatch(api)

    # --- incoming ----------------------------------------------------------------------------

    def handle_update(self, update):
        """Apply one Bot API update. Returns (callback_id, toast) for a tap, else None."""
        update_id = update["update_id"]
        tap = update.get("callback_query")
        message = (tap if tap is not None else update).get("message")
        if not message:
            return None
        sender = (tap or message).get("from") or {}
        chat_id, user_id = message["chat"]["id"], sender.get("id")
        if str(chat_id) != self.chat_id or str(user_id) != self.user_id:
            logger.warning("ignored an update from chat=%s user=%s", chat_id, user_id)
            return None
        ids = {"update_id": update_id, "chat_id": chat_id, "user_id": user_id}
        try:
            with self.registry.transaction():
                if self.registry.get_state(NAMESPACE, f"update:{update_id}"):
                    return None
                self.registry.set_state(NAMESPACE, f"update:{update_id}", True)
                if tap:
                    toast = self._on_tap(tap.get("data") or "", ids, tap["id"])
                    return tap["id"], toast or "OK"
                self._on_message(message, ids)
                return None
        except Exception:
            logger.exception("update %s failed and was rolled back", update_id)
            queue_message(self.registry, f"update:{update_id}:error",
                          "Something failed and nothing was recorded. Send it or tap it again.")
            return (tap["id"], "Failed") if tap else None

    def _context(self, prefix, ids, callback_id=""):
        return Context(self.registry, prefix, now=self.clock(), callback_id=callback_id, **ids)

    def _on_message(self, message, ids):
        text = (message.get("text") or message.get("caption") or "").strip()
        replied = (message.get("reply_to_message") or {}).get("message_id")
        question = replied and self.registry.get_state(NAMESPACE, f"msg:{replied}")
        if question:
            on_text = self._handlers.get(question["prefix"], (None, None))[1]
            if on_text:
                on_text(text, question["data"], self._context(question["prefix"], ids))
                return
        keys = {}
        for token in text.split():
            key = parse_post_url(token.strip("<>()[]{}\"'.,;!"))
            if key:
                keys[key] = None
        update_id = ids["update_id"]
        if not keys:
            queue_message(self.registry, f"update:{update_id}:usage", _USAGE)
        for n, key in enumerate(keys):
            self._select(key, update_id, f"update:{update_id}:ack:{n}")

    def _select(self, key, update_id, ack_key):
        found = self.registry.find_post(key)
        already = bool(found and found["selected"])
        now = self.clock()
        post_id = self.registry.upsert_post(key, seen_at=now, selected=True).id
        self.registry.add_evidence(post_id, {"url": key.canonical_url},
                                   bot_update_id=str(update_id), seen_at=now)
        url = key.canonical_url
        if key.platform == "instagram" and not self.registry.current_evidence(post_id):
            if not already:
                queue_message(
                    self.registry, f"post:{post_id}:ask",
                    f"Noted {url}\nSave it in Instagram so the next report picks it up. I'll "
                    f"tell you if it has not arrived within {self.gap_hours:g} h.",
                    unless_matched=post_id)
                return
            queue_message(self.registry, ack_key, f"Already tracked, waiting for a report: {url}")
        else:
            queue_message(self.registry, ack_key,
                          f"Already tracked: {url}" if already else f"Got it: {url}")

    def _on_tap(self, data, ids, callback_id):
        prefix, _, rest = data.partition(":")
        if prefix == "pick":
            return self._on_pick(rest)
        if prefix == "used":
            return self._on_used(rest)
        if prefix == "merge":
            return self._on_merge(rest, ids)
        if prefix == "resend":
            return self._on_resend(rest)
        handler = self._handlers.get(prefix, (None, None))[0]
        if handler is None:
            return "That button is not one of mine any more. Nothing changed."
        return handler(rest, self._context(prefix, ids, callback_id))

    def _expired(self, prompt):
        return utc_iso(self.clock()) >= prompt["expires_at"]

    def _on_pick(self, rest):
        post_id, _, entity_id = rest.partition(":")
        prompt = self.registry.get_state(NAMESPACE, f"prompt:pick:{post_id}")
        if not prompt or not entity_id.isdigit() or int(entity_id) not in prompt["entity_ids"]:
            return "That choice is not on offer. Nothing changed."
        if self._expired(prompt):
            return "This list has expired. Nothing changed."
        entity = self.registry.get_entity(int(entity_id))
        if not entity:
            return "That entry was merged or removed. Nothing changed."
        name = entity["display_name"]
        if entity["lifecycle"] != Lifecycle.UNTRIED:
            return ask_used(self.registry, int(post_id), entity, now=self.clock())
        if not self.registry.add_intent(f"audit_request:{post_id}:{entity_id}", "audit_request",
                                        {"post_id": int(post_id), "entity_id": int(entity_id)}):
            return f"{name} is already queued."
        queue_message(self.registry, f"picked:{post_id}:{entity_id}",
                      f"Queued for research: {name}")
        return f"Queued {name}"

    def _on_used(self, rest):
        parts = rest.split(":")
        if (len(parts) != 5 or parts[4] not in ("yes", "no")
                or not all(p.isdecimal() for p in parts[:4])):
            return "That choice is not on offer. Nothing changed."
        entity_id, post_id, event_id, number = map(int, parts[:4])
        choice = parts[4]
        entity = self.registry.get_entity(entity_id)
        if not entity:
            return "That entry was merged or removed. Nothing changed."
        state_key = f"prompt:used:{entity_id}"
        asked = self.registry.get_state(NAMESPACE, state_key)
        if not asked or (asked["post_id"], asked["event"], asked["number"]) != (
                post_id, event_id, number):
            return "A newer question replaced this one. Nothing changed."
        if asked["answer"]:
            return "Already answered. Nothing changed."
        if self._expired(asked):
            return "This question has expired. Nothing changed."
        name, status = entity["display_name"], entity["lifecycle"].lower()
        if _last_event(self.registry, entity_id)["id"] != event_id:
            return f"{name} has changed since this was asked. Nothing changed."
        self.registry.set_state(NAMESPACE, state_key, asked | {"answer": choice})
        key = f"used:{post_id}:{entity_id}:{event_id}:{number}"
        if choice == "yes":
            self.registry.add_intent(
                f"audit_request:{key}", "audit_request",
                {"post_id": post_id, "entity_id": entity_id, "revisit": key})
            done = f"Queued for a new check: {name}. It stays {status}."
        else:
            done = f"Left it: {name} stays {status}. Nothing was checked."
        queue_message(self.registry, f"{key}:answer", done)
        return done

    def _on_merge(self, rest, ids):
        candidate_id, _, choice = rest.partition(":")
        pair = next((c for c in self.registry.merge_candidates()
                     if str(c["id"]) == candidate_id), None)
        if pair is None or choice not in ("yes", "no"):
            return "That pair is already settled or unknown. Nothing changed."
        prompt = self.registry.get_state(NAMESPACE, f"prompt:merge:{candidate_id}")
        if not prompt or self._expired(prompt):
            return "This question has expired. The two stay separate."
        keep, drop = (self.registry.get_entity(pair[k]) for k in ("low_id", "high_id"))
        actor = f"telegram:{ids['user_id']}"
        if choice == "yes":
            self.registry.confirm_merge(keep["id"], drop["id"], actor=actor,
                                        reason="confirmed in Telegram")
            done = f"Merged {drop['display_name']} into {keep['display_name']}."
        else:
            self.registry.reject_merge(pair["id"], actor=actor)
            done = f"Kept {keep['display_name']} and {drop['display_name']} separate."
        queue_message(self.registry, f"merge:{candidate_id}:done", done)
        return done

    def _on_resend(self, rest):
        token, _, choice = rest.partition(":")
        key = self.registry.get_state(NAMESPACE, f"undelivered:{token}")
        intent = key and next((i for i in self.registry.intents(kind=KIND) if i["key"] == key),
                              None)
        if not intent or intent["state"] not in ("uncertain", "failed"):
            return "That message is already settled. Nothing changed."
        if choice == "yes":
            self.registry.settle_intent(key, "pending")
            return "Sending it again"
        if choice == "no" and intent["state"] == "uncertain":
            self.registry.settle_intent(key, "done", {"confirmed_by_dan": True})
            return "Marked as received"
        return "Nothing changed."

    # --- due messages ------------------------------------------------------------------------

    def _rows(self, sql, *params):
        with self.registry.transaction() as conn:
            return [dict(row) for row in conn.execute(sql, params)]

    def refresh(self):
        """Queue every message the registry now calls for. Safe to repeat: keys dedupe."""
        with self.registry.transaction():
            self._queue_post_replies()
            self._queue_picklists()
            self._queue_merge_prompts()
            self._queue_undelivered_notices()

    def _queue_post_replies(self):
        due = utc_iso(self.clock() - timedelta(hours=self.gap_hours))
        closed = references.closed(self.registry)
        for post in self._rows(
                "SELECT p.*,"
                " EXISTS (SELECT 1 FROM post_evidence e WHERE e.post_id = p.id"
                "         AND e.receipt_id IS NOT NULL) AS matched,"
                " EXISTS (SELECT 1 FROM post_evidence e WHERE e.post_id = p.id"
                "         AND e.bot_update_id IS NOT NULL) AS submitted,"
                " (SELECT state || ':' || (ifnull(result_json, '') LIKE '%\"skipped\"%')"
                "  FROM outbox WHERE intent_key = 'tg:post:' || p.id || ':gap') AS gap_notice"
                " FROM post p WHERE p.selected = 1 ORDER BY p.id"):
            post_id, url = post["id"], post["canonical_url"]
            waiting = post["platform"] == "instagram" and not post["matched"]
            if waiting:
                if post["submitted"] and post["selected_at"] <= due:
                    self.registry.record_gap(Gap(_META_GAP, locator="bot"), post_id=post_id)
                    queue_message(
                        self.registry, f"post:{post_id}:gap",
                        f"Gap: {url}\nIt has not arrived in a report after {self.gap_hours:g} h, "
                        "so it is not evaluated yet. Check that it is saved; I'll follow up if it "
                        "arrives.",
                        unless_matched=post_id)
                continue
            gap_notice = post["gap_notice"]
            if (post["platform"] == "instagram" and gap_notice
                    and gap_notice not in ("pending:0", "done:1")):
                queue_message(self.registry, f"post:{post_id}:followup",
                              f"Follow-up: {url}\nIt has now arrived in a report.")
            if post_id in closed or self._is_backlog(post_id):
                continue
            if post["disposition"]:
                queue_message(self.registry, f"post:{post_id}:result", self._result_text(post))
            elif post["platform"] == "youtube" and post["submitted"]:
                if why := references.refusal(self.registry, post):
                    said = (f"The video has {why}" if why.startswith("no usable text")
                            else f"The video {why}")
                    queue_message(self.registry, f"post:{post_id}:unread",
                                  f"Not evaluated: {url}\n{said}.")

    def _is_backlog(self, post_id):
        """First selected by `backlog_until`, and never submitted by Dan himself."""
        return bool(self.backlog_until and self._rows(
            "SELECT 1 FROM post p WHERE p.id = ? AND p.selected_at <= ? AND NOT EXISTS"
            " (SELECT 1 FROM post_evidence e WHERE e.post_id = p.id"
            "  AND e.bot_update_id IS NOT NULL AND e.bot_update_id NOT LIKE 'ref:%')",
            post_id, self.backlog_until))

    def _result_text(self, post):
        lines = [f"Result for {post['canonical_url']}: {post['disposition'].replace('_', ' ')}"]
        if named := references.origins(self.registry, post):
            lines.append(f"Named in: {', '.join(named[:3])}")
        if post["disposition_reason"]:
            lines.append(post["disposition_reason"])
        for entity in self._rows(
                "SELECT e.id, e.display_name, e.lifecycle"
                " FROM entity_save s JOIN entity e ON e.id = s.entity_id WHERE s.post_id = ?"
                " ORDER BY s.id", post["id"]):
            if entity["lifecycle"] != "Untried":
                status = entity["lifecycle"]
            else:
                audit = latest_audit(self.registry, entity["id"])
                status = (audit["disposition"] if audit
                          else "not researched yet").replace("_", " ")
            lines.append(f"• {entity['display_name']}: {status}")
        for gap in self._rows(
                "SELECT reason, detail FROM gap WHERE post_id = ? AND reason NOT IN (?, ?)"
                " ORDER BY id", post["id"], _META_GAP, _OLD_YOUTUBE_GAP):
            detail = f" ({gap['detail']})" if gap["detail"] else ""
            lines.append(f"Unresolved: {gap['reason'].replace('_', ' ')}{detail}")
        return "\n".join(lines)

    def _expiry(self):
        return {"expires_at": utc_iso(self.clock() + PROMPT_TTL)}

    def _queue_picklists(self):
        for intent in self.registry.intents(state="pending", kind="listicle_picklist"):
            post_id = intent["payload"].get("post_id")
            if self._is_backlog(post_id) or post_id in references.closed(self.registry):
                continue                    # stays pending: due if Dan submits the link
            post = self.registry.get_post(post_id)
            entities = [self.registry.get_entity(i)
                        for i in intent["payload"].get("entity_ids", [])]
            entities = [e for e in entities if e]
            self.registry.claim_intent(intent["key"])
            if post and entities:
                self.registry.set_state(
                    NAMESPACE, f"prompt:pick:{post_id}",
                    {"entity_ids": [e["id"] for e in entities], **self._expiry()})
                for start in range(0, len(entities), PICKS_PER_MESSAGE):
                    queue_message(
                        self.registry, f"{intent['key']}:{start}",
                        f"Pick what else to research from {post['canonical_url']}",
                        [[(e["display_name"][:60], f"pick:{post_id}:{e['id']}")]
                         for e in entities[start:start + PICKS_PER_MESSAGE]])
                self.registry.settle_intent(intent["key"], "done")
            else:
                logger.warning("pick list %s names nothing known", intent["key"])
                self.registry.settle_intent(intent["key"], "failed")

    def _queue_merge_prompts(self):
        for pair in self.registry.merge_candidates():
            state_key = f"prompt:merge:{pair['id']}"
            if self.registry.get_state(NAMESPACE, state_key):
                continue
            self.registry.set_state(NAMESPACE, state_key, self._expiry())
            names = []
            for entity_id in (pair["low_id"], pair["high_id"]):
                entity = self.registry.get_entity(entity_id)
                url = entity["repo_url"] or entity["homepage_url"]
                names.append(f"{entity['display_name']} ({entity['type']}"
                             + (f", {url})" if url else ")"))
            queue_message(
                self.registry, f"merge:{pair['id']}",
                f"Possible duplicate: are these the same?\n1. {names[0]}\n2. {names[1]}",
                [[("Same, merge", f"merge:{pair['id']}:yes"),
                  ("Different", f"merge:{pair['id']}:no")]])

    def _queue_undelivered_notices(self):
        for state in ("uncertain", "failed"):
            for intent in self.registry.intents(state=state, kind=KIND):
                if intent["key"].startswith("tg:notice:"):
                    continue
                token = digest(intent["key"])[:16]
                self.registry.set_state(NAMESPACE, f"undelivered:{token}", intent["key"])
                row = [("Resend", f"resend:{token}:yes")]
                if state == "uncertain":
                    what = "may not have reached you"
                    row.append(("I got it", f"resend:{token}:no"))
                else:
                    what = "could not be delivered"
                queue_message(self.registry, f"notice:{token}:{intent['attempts']}",
                              f"A message {what}:\n\n{intent['payload']['text'][:300]}", [row])

    # --- delivery ----------------------------------------------------------------------------

    async def dispatch(self, api):
        """Send what is pending, oldest first. The claim is committed before the send, and any
        failure ends the round so an outage does not sweep the whole queue into doubt."""
        if self._paused_until and self.clock() < self._paused_until:
            return
        for intent in self.registry.intents(state="pending", kind=KIND):
            key, payload = intent["key"], intent["payload"]
            if not self.registry.claim_intent(key):
                continue
            if "unless_matched" in payload and self.registry.current_evidence(
                    payload["unless_matched"]):
                self.registry.settle_intent(key, "done", {"skipped": True})
                continue
            try:
                message_id = await api.send(payload["text"], payload["buttons"],
                                            "reply_prefix" in payload)
            except NotSent as exc:
                logger.warning("%s not sent: %s", key, exc)
                with self.registry.transaction():
                    self.registry.settle_intent(key, "failed")
                    if exc.retry_after is not None:
                        self._paused_until = self.clock() + timedelta(seconds=exc.retry_after)
                        self.registry.settle_intent(key, "pending")
                    elif exc.retryable and intent["attempts"] + 1 < MAX_ATTEMPTS:
                        self.registry.settle_intent(key, "pending")
                return
            except Exception as exc:
                logger.warning("%s may or may not have been sent: %s", key, type(exc).__name__)
                self.registry.settle_intent(key, "uncertain")
                return
            with self.registry.transaction():
                self.registry.settle_intent(key, "done", {"message_id": message_id})
                if "reply_prefix" in payload:
                    self.registry.set_state(
                        NAMESPACE, f"msg:{message_id}",
                        {"prefix": payload["reply_prefix"], "data": payload["reply_data"]})

    def recover(self):
        """On startup, before the first poll: an interrupted send is uncertain, not pending."""
        return self.registry.recover_intents(kind=KIND)

    def reconcile(self, probe):
        """Settle uncertain sends with evidence: `probe(key, payload)` says True (delivered),
        False (certainly not, send again) or None (unknown; Dan is asked). The Bot API cannot
        look up sent messages, so the live bot relies on asking."""
        for intent in self.registry.intents(state="uncertain", kind=KIND):
            delivered = probe(intent["key"], intent["payload"])
            if delivered is not None:
                self.registry.settle_intent(intent["key"], "done" if delivered else "pending")


def build_consumer(registry, *, chat_id, user_id=None, callbacks=None, clock=None,
                   manual_link_gap_hours=MANUAL_LINK_GAP_HOURS, backlog_until=None):
    """The consumer with other lanes' handlers attached. `callbacks` maps a prefix to a handler
    or a (handler, on_text) pair. In a private chat the user id equals the chat id."""
    consumer = Consumer(registry, chat_id=chat_id, user_id=user_id or chat_id, clock=clock,
                        manual_link_gap_hours=manual_link_gap_hours, backlog_until=backlog_until)
    for prefix, handler in (callbacks or {}).items():
        handler, on_text = handler if isinstance(handler, tuple) else (handler, None)
        consumer.register_callback(prefix, handler, on_text=on_text)
    return consumer
