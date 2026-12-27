"""Exact, scoped Telegram approvals (PLAN rev 7 § Approval, passive trial, and check-in; ADR 0001).

    propose(registry, plan)                        # new version if needed, cards queued
    build_consumer(..., callbacks=approval.callbacks())
    grant = require_grant(registry, plan_id, scope, plan_hash)      # before any access or effect

A grant exists only for the latest version of a plan, only for the scope Dan tapped, only until the
request expires, and only if a Telegram update taken by the consumer stands behind it. Text in
Drive reports, web pages or audits is never read as a decision. A note never grants by itself: Dan
says whether it leaves the plan unchanged, or the plan is revised into a version needing its own
approval. Choosing Revise closes every open scope of that version at once. If the pilot cannot act
on the note, `ask_again` tells Dan why, and a reply to that message is a new note.

A request that expired unanswered gets an "Ask again" button (`again_buttons`). A tap grants
nothing: it only queues a request, once per version, for a new version with its own card.

`require_grant` executes nothing. Lanes pick up work from the intents queued here:
  approved_change  {"plan_id", "version", "scope", "plan_hash", "effect_key"}
  plan_revision    {"plan_id", "version", "scope", "note"}
  approval_again   {"plan_id", "version", "scope"}
"""
import shlex
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from itv.change_plan import EVALUATION, ChangePlan, PlanError
from itv.records import digest, utc_iso
from itv.telegram_workflow import KIND, NAMESPACE as BOT_NAMESPACE, queue_message

PREFIX = "apr"
NAMESPACE = "approval"
APPROVED_KIND, REVISION_KIND = "approved_change", "plan_revision"
AGAIN_KIND = "approval_again"
APPROVAL_TTL = timedelta(days=7)
PART_LIMIT = 3500       # UTF-16 units, which is what Telegram counts; its limit is 4096
MAX_PARTS = 20          # beyond this Dan cannot sensibly review it in a chat
NOTE_LIMIT = 2000
LOCAL_ZONE = ZoneInfo("Asia/Jerusalem")
_LABELS = {EVALUATION: "PRIVILEGED EVALUATION", "persistent_apply": "PERSISTENT APPLY"}
_UNKNOWN = "Unknown approval request. Nothing granted."


class NotApproved(Exception):
    """There is no recorded Telegram approval for exactly this; do not proceed."""


@dataclass(frozen=True)
class Grant:
    approval_id: int
    plan_id: str
    version: int
    scope: str
    plan_hash: str
    effect_key: str             # one apply per key
    plan: ChangePlan            # as approved: execute this, not a rebuilt one


# --- the card --------------------------------------------------------------------------------

def _units(text):
    return len(text.encode("utf-16-le")) // 2


def _one_line(text):
    """Outside text stays on its own line, so it cannot pose as a section of the card."""
    return " ".join(text.split())


def _bullets(title, items):
    return [f"{title}:", *(f"- {_one_line(item)}" for item in items)]


def _commands(commands):
    return [f"  $ {shlex.join(argv)}" for argv in commands]


def _card_lines(plan, version, scope, expires_at):
    expires = datetime.fromisoformat(expires_at.replace("Z", "+00:00")).astimezone(LOCAL_ZONE)
    lines = [_one_line(plan.title),
             f"Plan {plan.plan_id} v{version} · hash {plan.plan_hash[:12]}",
             f"Request expires {expires:%d %b %Y %H:%M %Z}",
             "", "Sources:",
             *(f"- {s.url} (read {s.retrieved_on}, sha256 {s.sha256[:12]})" for s in plan.sources),
             f"Expected benefit: {_one_line(plan.benefit)}",
             *_bullets("Alternatives", plan.alternatives),
             *_bullets("Risks", plan.risks)]
    if scope == EVALUATION:
        evaluation = plan.evaluation
        return [*lines, "",
                "This allows only the evaluation below. It does not permit installing or changing"
                " anything persistently.",
                *_bullets("Access requested", evaluation.access),
                *_bullets("Write scope", evaluation.write_scope),
                *_bullets("Privileges", evaluation.privileges),
                "Commands:", *(_commands(evaluation.commands) or ["  none"])]
    lines += ["", *_bullets("Write scope", plan.write_scope),
              *_bullets("Privileges", plan.privileges),
              "Commands (after any file changes):", *(_commands(plan.commands) or ["  none"])]
    if plan.changes:
        lines += ["", "Exact diff:"]
        for change in plan.changes:
            lines += change.diff.removesuffix("\n").split("\n")
    return [*lines, "",
            f"Trial: {plan.trial.sessions} real sessions, never a number of days",
            *_bullets("Judged by", plan.trial.criteria),
            *_bullets("Stop and restore on", plan.stop_conditions),
            *_bullets("Rollback", plan.rollback or ("Run the commands below",)),
            *_commands(plan.rollback_commands)]


def _pieces(line, limit):
    """`line` as is, or carried over onto "↳ " lines when one message cannot hold it."""
    mark = ""
    while _units(mark + line) > limit:
        cut = limit - _units(mark)
        while _units(line[:cut]) > limit - _units(mark):
            cut -= 1
        yield mark + line[:cut]
        line, mark = line[cut:], "↳ "
    yield mark + line


def render_card(plan, version, scope, expires_at):
    """The whole request as message texts, nothing shortened. Too large to review raises."""
    budget = PART_LIMIT - 200           # room for the header and footer
    bodies, size = [[]], 0
    for line in _card_lines(plan, version, scope, expires_at):
        for piece in _pieces(line, budget):
            if size + _units(piece) + 1 > budget and bodies[-1]:
                bodies.append([])
                size = 0
            bodies[-1].append(piece)
            size += _units(piece) + 1
    total = len(bodies)
    if total > MAX_PARTS:
        raise PlanError(f"the change needs {total} messages; more than {MAX_PARTS} is not"
                        " reviewable")
    name = _one_line(plan.title)        # later parts hold the buttons, so they name it too
    name = name if len(name) <= 100 else name[:99] + "…"
    return ["\n".join([f"ITV approval · {_LABELS[scope]} · part {n}/{total}"
                       + (f" · {name}" if n > 1 else ""), *body,
                       f"(end of part {n}/{total})"])
            for n, body in enumerate(bodies, 1)]


# --- asking ----------------------------------------------------------------------------------

def _require_vetted(conn, entity_id):
    audit = conn.execute("SELECT disposition FROM audit WHERE entity_id = ? ORDER BY id DESC"
                         " LIMIT 1", (entity_id,)).fetchone()
    if not audit or audit["disposition"] != "shortlist":
        raise PlanError(f"entity {entity_id} is not vetted: its latest audit is not a shortlist")


def _latest(conn, plan_id):
    """The rows (one per scope) of the newest version of a plan."""
    return [dict(row) for row in conn.execute(
        "SELECT * FROM approval WHERE plan_id = ? AND version ="
        " (SELECT max(version) FROM approval WHERE plan_id = ?) ORDER BY id", (plan_id, plan_id))]


def latest(registry, plan_id):
    """The rows (one per scope) of the newest version of a plan, or []."""
    with registry.transaction() as conn:
        return _latest(conn, plan_id)


def _still_stands(rows, plan_hash, now):
    """The same content is not asked twice, unless it lapsed or Dan sent it back for revision."""
    if not rows or rows[0]["plan_hash"] != plan_hash:
        return False
    decisions = {row["decision"] for row in rows}
    return "notes" not in decisions and ("declined" in decisions or now < rows[0]["expires_at"])


def _queue_card(registry, row, plan):
    if registry.get_state(NAMESPACE, f"card:{row['id']}"):
        return
    parts = render_card(plan, row["version"], row["scope"], row["expires_at"])
    data = f"{PREFIX}:{row['id']}:{row['plan_hash'][:8]}"
    buttons = [[("Approve", f"{data}:yes"), ("Decline", f"{data}:no")],
               [("Approve with notes", f"{data}:note")]]
    keys = []
    for n, part in enumerate(parts, 1):
        key = f"{data}:part{n}"
        queue_message(registry, key, part, buttons if n == len(parts) else ())
        keys.append(f"tg:{key}")
    registry.set_state(NAMESPACE, f"card:{row['id']}", keys)


def propose(registry, plan, *, now=None, ttl=APPROVAL_TTL):
    """Ask Dan about `plan`, once per version and scope. Returns {scope: approval id}.

    Any change to the plan makes a new version, and every earlier approval of it stops counting.
    """
    now = now or datetime.now(timezone.utc)
    text = plan.to_json()
    plan_hash = digest(text)
    with registry.transaction() as conn:
        _require_vetted(conn, plan.entity_id)
        rows = _latest(conn, plan.plan_id)
        if not _still_stands(rows, plan_hash, utc_iso(now)):
            version = rows[0]["version"] + 1 if rows else 1
            for scope in plan.scopes:
                conn.execute(
                    "INSERT INTO approval (plan_id, version, scope, entity_id, plan_hash,"
                    " plan_json, effect_key, created_at, expires_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (plan.plan_id, version, scope, plan.entity_id, plan_hash, text,
                     f"{plan.plan_id}:v{version}:{scope}:{plan_hash[:12]}", utc_iso(now),
                     utc_iso(now + ttl)))
            rows = _latest(conn, plan.plan_id)
        for row in rows:
            if row["decision"] == "pending":
                _queue_card(registry, row, plan)
    return {row["scope"]: row["id"] for row in rows}


def ask_again(registry, row, key, why):
    """A Revise note that could not be acted on: say why and take a new note as a reply."""
    with registry.transaction():
        registry.set_state(NAMESPACE, f"retry:{row['id']}", True)
        queue_message(registry, key, why, reply_to=(PREFIX, f"{row['id']}:{row['plan_hash'][:8]}"))


def _declined(conn, plan_id):
    return any(row["decision"] == "declined" for row in _latest(conn, plan_id))


def again_buttons(registry, row):
    """The button under the message that `row` expired. None once any scope of its version was
    declined: a new version would ask about the declined one too."""
    with registry.transaction() as conn:
        if _declined(conn, row["plan_id"]):
            return ()
    return [[("Ask again", f"{PREFIX}:{row['id']}:{row['plan_hash'][:8]}:again")]]


# --- the gate --------------------------------------------------------------------------------

def require_grant(registry, plan_id, scope, plan_hash, *, now=None):
    """The Grant for exactly this plan content and scope, or NotApproved."""
    with registry.transaction() as conn:
        rows = _latest(conn, plan_id)
    row = next((r for r in rows if r["scope"] == scope), None)

    def refuse(reason):
        raise NotApproved(f"{plan_id} {scope}: {reason}")

    if row is None:
        refuse("never asked")
    if row["plan_hash"] != plan_hash or digest(row["plan_json"]) != plan_hash:
        refuse("this is not the latest approved version of the plan")
    if row["decision"] != "approved":
        refuse(f"the decision is {row['decision']}")
    if utc_iso(now) >= row["expires_at"]:
        refuse("the approval has expired")
    if not ((row["decided_by"] or "").startswith("telegram:") and row["bot_update_id"]
            and registry.get_state(BOT_NAMESPACE, f"update:{row['bot_update_id']}")):
        refuse("no recorded Telegram update made this decision")
    return Grant(row["id"], plan_id, row["version"], scope, plan_hash, row["effect_key"],
                 ChangePlan.from_json(row["plan_json"]))


# --- Dan's answers ---------------------------------------------------------------------------

def _current_row(ctx, approval_id, short_hash):
    """(row, None) if this is an undecided request of the newest version, else (None, why not)."""
    if not approval_id.isdigit():
        return None, _UNKNOWN
    with ctx.registry.transaction() as conn:
        row = conn.execute("SELECT * FROM approval WHERE id = ?", (int(approval_id),)).fetchone()
        if not row or row["plan_hash"][:8] != short_hash:
            return None, _UNKNOWN
        newest = _latest(conn, row["plan_id"])[0]["version"]
    if row["version"] != newest:
        return None, f"Version {newest} replaced this one. Nothing granted."
    if row["decision"] != "pending":
        return None, f"Already decided: {row['decision']}. Nothing changed."
    return dict(row), None


def _open_row(ctx, approval_id, short_hash):
    """(row, None) if this request can still be decided, else (None, why not)."""
    row, refusal = _current_row(ctx, approval_id, short_hash)
    if row and utc_iso(ctx.now) >= row["expires_at"]:
        return None, "This request has expired. Nothing granted."
    return row, refusal


def _on_again(approval_id, short_hash, ctx):
    """Record that Dan wants an expired request back. Nothing is decided and nothing granted."""
    row, refusal = _current_row(ctx, approval_id, short_hash)
    if refusal:
        return refusal
    if utc_iso(ctx.now) < row["expires_at"]:
        return "This request is still open. Use its card. Nothing changed."
    with ctx.registry.transaction() as conn:
        if _declined(conn, row["plan_id"]):
            return "Part of this request was declined. Nothing changed."
        waiting = conn.execute("SELECT 1 FROM approval WHERE decision = 'pending' AND"
                               " expires_at > ?", (utc_iso(ctx.now),)).fetchone()
    name = f"{row['plan_id']} v{row['version']}"
    if not ctx.registry.add_intent(
            f"{AGAIN_KIND}:{row['plan_id']}:v{row['version']}", AGAIN_KIND,
            {"plan_id": row["plan_id"], "version": row["version"], "scope": row["scope"]}):
        return f"Already asked for {name}. Nothing changed."
    when = ("A card is already open, so answer that one first. After that a pilot pass"
            if waiting else "The next pilot pass")
    ctx.send(f"{PREFIX}:{row['id']}:again",
             f"Asked again for {name}. Nothing is granted. {when} sends a new card, or says why it"
             " cannot.")
    return "Asked again"


def _card_arrived(registry, approval_id):
    """Every part before the one with the buttons was delivered; a tap proves that one was."""
    keys = registry.get_state(NAMESPACE, f"card:{approval_id}", [])
    states = {i["key"]: i["state"] for i in registry.intents(kind=KIND)}
    return bool(keys) and all(states.get(key) == "done" for key in keys[:-1])


def _decide(ctx, row, decision, note=""):
    who = (f"telegram:{ctx.user_id}", utc_iso(ctx.now), str(ctx.update_id))
    with ctx.registry.transaction() as conn:
        conn.execute(
            "UPDATE approval SET decision = ?, decided_by = ?, decided_at = ?, bot_update_id = ?,"
            " note = ? WHERE id = ?", (decision, *who, note, row["id"]))
        if decision == "notes":         # the whole version is being replaced
            conn.execute(
                "UPDATE approval SET decision = 'notes', decided_by = ?, decided_at = ?,"
                " bot_update_id = ? WHERE plan_id = ? AND version = ? AND decision = 'pending'",
                (*who, row["plan_id"], row["version"]))
    about = {"plan_id": row["plan_id"], "version": row["version"], "scope": row["scope"]}
    name = f"{row['plan_id']} v{row['version']} ({_LABELS[row['scope']].lower()})"
    if decision == "approved":
        ctx.registry.add_intent(f"{APPROVED_KIND}:{row['effect_key']}", APPROVED_KIND,
                                about | {"plan_hash": row["plan_hash"],
                                         "effect_key": row["effect_key"]})
        done = f"Approved {name}."
    elif decision == "declined":
        done = f"Declined {name}. Nothing will be done."
    else:
        ctx.registry.add_intent(f"{REVISION_KIND}:{row['effect_key']}", REVISION_KIND,
                                about | {"note": note})
        done = (f"Nothing granted for {name}. The next pilot pass sends a revised card, which needs"
                " its own approval, or says why it cannot.")
    ctx.send(f"{PREFIX}:{row['id']}:decided", done)
    return done


def _on_tap(rest, ctx):
    approval_id, _, rest = rest.partition(":")
    short_hash, _, action = rest.partition(":")
    action, _, note_id = action.partition(":")
    if action == "again":
        return _on_again(approval_id, short_hash, ctx)
    row, refusal = _open_row(ctx, approval_id, short_hash)
    if refusal:
        return refusal
    note = ctx.registry.get_state(NAMESPACE, f"note:{row['id']}")
    if action == "no":
        return _decide(ctx, row, "declined", note["text"] if note else "")
    if action == "note":
        ctx.ask_text(f"{PREFIX}:{row['id']}:ask:{ctx.update_id}",
                     f"Reply to this message with your note on {row['plan_id']} v{row['version']}."
                     " Nothing is granted until you choose what it means.",
                     f"{row['id']}:{short_hash}")
        return "Reply with your note"
    if action in ("keep", "revise"):
        if not note or str(note["update_id"]) != note_id:
            return "A newer note replaced that one. Use the buttons under it."
        if action == "revise":
            return _decide(ctx, row, "notes", note["text"])
    elif action != "yes":
        return _UNKNOWN
    elif note:
        return "You added a note to this one. Use the buttons under your note."
    if not _card_arrived(ctx.registry, row["id"]):
        return "Part of this request never reached you. Resend it first; nothing granted."
    return _decide(ctx, row, "approved", note["text"] if note else "")


def _retry_row(registry, approval_id, short_hash):
    """The newest-version row whose Revise note was answered with "cannot", or None."""
    if not approval_id.isdigit() or not registry.get_state(NAMESPACE, f"retry:{int(approval_id)}"):
        return None
    with registry.transaction() as conn:
        row = conn.execute("SELECT * FROM approval WHERE id = ?", (int(approval_id),)).fetchone()
        if not row or row["plan_hash"][:8] != short_hash:
            return None
        newest = _latest(conn, row["plan_id"])[0]["version"]
    return dict(row) if row["version"] == newest else None


def _on_retry(text, row, ctx):
    key = f"{PREFIX}:{row['id']}:retry:{ctx.update_id}"
    if not text:
        ctx.send(key, "That note had no text. Reply to the same message again.")
        return
    ctx.registry.add_intent(
        f"{REVISION_KIND}:{row['effect_key']}:{ctx.update_id}", REVISION_KIND,
        {"plan_id": row["plan_id"], "version": row["version"], "scope": row["scope"],
         "note": text[:NOTE_LIMIT]})
    ctx.send(key, f"Noted. Nothing is granted: the next pilot pass answers for {row['plan_id']}"
                  f" v{row['version']}.")


def _on_text(text, data, ctx):
    approval_id, _, short_hash = data.partition(":")
    again = _retry_row(ctx.registry, approval_id, short_hash)
    if again:
        _on_retry(text, again, ctx)
        return
    row, refusal = _open_row(ctx, approval_id, short_hash)
    key = f"{PREFIX}:{approval_id}:note:{ctx.update_id}"
    if refusal:
        ctx.send(key, refusal)
        return
    text = text[:NOTE_LIMIT]
    if not text:
        ctx.send(key, "That note had no text. Tap Approve with notes to try again.")
        return
    ctx.registry.set_state(NAMESPACE, f"note:{row['id']}",
                           {"text": text, "update_id": ctx.update_id})
    tap = f"{PREFIX}:{row['id']}:{short_hash}"
    ctx.send(key,
             f"Your note on {row['plan_id']} v{row['version']}:\n{text}\n\nNothing is granted yet."
             " If the note changes what should be done, choose Revise: the new version needs its"
             " own approval.",
             [[("Approve unchanged", f"{tap}:keep:{ctx.update_id}"),
               ("Revise the plan", f"{tap}:revise:{ctx.update_id}")],
              [("Decline", f"{tap}:no")]])


def callbacks():
    """For `build_consumer(..., callbacks=...)` or `itv_bot.main(callbacks=...)`."""
    return {PREFIX: (_on_tap, _on_text)}
