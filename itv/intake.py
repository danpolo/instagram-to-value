"""Turn each fetched report into stored posts exactly once (PLAN rev 7 § Drive intake; AC-19).

    for document in drive_intake.poll(...).documents:
        intake.ingest(registry, document)
    intake.first_seen_creators(registry)

One Doc is one registry transaction: receipt, posts, evidence, gaps, messages and the Drive
checkpoint are stored together or not at all. Posts are identified by case-preserved shortcode,
never by Doc. Report text is untrusted input. Nothing here writes to Drive: a first-seen creator
is only a stored candidate for Dan, never a roster entry.
"""
import json
import re
from dataclasses import dataclass

from itv import drive_intake, drive_parser
from itv.records import Stream, digest, utc_iso
from itv.telegram_workflow import queue_message

NAMESPACE = "intake"
_SELECTING = (Stream.SAVED, Stream.BACKFILL)      # Dan's own saved collections
MAX_GAP_MESSAGES = 5            # `Gap:` lines of one report sent one by one
MAX_UNREAD_LINES = 20           # unread parts named in one message
_HANDLE = re.compile(r"@?([A-Za-z0-9._]{1,30})")


@dataclass(frozen=True)
class Ingested:
    receipt_id: int
    replayed: bool          # this content was stored before; only the checkpoint moved
    post_ids: tuple = ()    # in document order, each once
    gaps: tuple = ()


def ingest(registry, document):
    """Store one `drive_intake.DriveDocument`. Safe to repeat."""
    with registry.transaction():
        receipt = registry.record_receipt(document)
        if not receipt.needs_processing:
            drive_intake.acknowledge(registry, document)
            return Ingested(receipt.id, True)
        report = drive_parser.parse(document.name, document.text)
        # A name without a time is a gap; the Drive time is stable across replays, "now" is not.
        seen_at = report.observed_at or document.modified_time
        post_ids = {}
        for entry in report.entries:
            post_id = registry.upsert_post(entry.key, seen_at=seen_at, creator=entry.creator,
                                           selected=document.stream in _SELECTING).id
            registry.add_evidence(post_id, entry.payload(), receipt_id=receipt.id,
                                  locator=entry.locator, seen_at=seen_at)
            _note_creator(registry, document.stream, entry, seen_at)
            post_ids[post_id] = None
        for gap in report.gaps:
            registry.record_gap(gap, receipt_id=receipt.id)
        _tell_dan(registry, document, report.gaps)
        readable = report.entries or report.empty_run
        state = "parsed" if not report.gaps else "partial" if readable else "failed"
        registry.set_receipt_state(
            receipt.id, state, "; ".join(f"{g.locator}: {g.reason}" for g in report.gaps))
        drive_intake.acknowledge(registry, document)
    return Ingested(receipt.id, False, tuple(post_ids), report.gaps)


def _tell_dan(registry, document, gaps):
    """One message per `Gap:` line and one for what could not be parsed. The keys come from the
    Doc and the text, so a corrected or re-read Doc does not send the same gap again."""
    def send(identity, text):
        queue_message(registry, f"intake_gap:{document.doc_id}:{digest(identity)[:16]}",
                      f"Gap in {document.name[:200]}: {text}")

    written = list(dict.fromkeys(g.reason for g in gaps if g.locator == "header"))
    for reason in written[:MAX_GAP_MESSAGES]:
        send(reason, f"{reason}\nTreat that period as not checked.")
    rest = written[MAX_GAP_MESSAGES:]
    if rest:
        send("\n".join(rest), f"{len(rest)} more gap(s) are written in this report.\nTreat those"
             " periods as not checked.")
    unread = [f"• {g.locator}: {g.reason}" for g in gaps if g.locator != "header"]
    if len(unread) > MAX_UNREAD_LINES:
        unread[MAX_UNREAD_LINES:] = [f"… and {len(unread) - MAX_UNREAD_LINES} more"]
    if unread:
        send("\n".join(unread), "part of the report was not read.\n" + "\n".join(unread))


def _note_creator(registry, stream, entry, seen_at):
    """Saved creators are candidates; watched creators are remembered so they are left out."""
    match = _HANDLE.fullmatch(entry.creator.strip())
    if not match:
        return
    handle = match[1].lower()
    if stream == Stream.WATCHLIST:
        registry.set_state(NAMESPACE, f"watched:{handle}", True)
    elif stream == Stream.SAVED:
        seen_at = utc_iso(seen_at)
        known = registry.get_state(NAMESPACE, f"creator:{handle}")
        if not known or seen_at < known["first_seen_at"]:
            registry.set_state(NAMESPACE, f"creator:{handle}", {
                "creator": f"@{handle}", "first_seen_at": seen_at,
                "post_url": entry.key.canonical_url})


def first_seen_creators(registry):
    """Saved creators never seen in a watchlist report, oldest first:
    [{"creator", "first_seen_at", "post_url"}]."""
    with registry.transaction() as conn:
        rows = conn.execute("SELECT key, value_json FROM lane_state WHERE namespace = ?",
                            (NAMESPACE,)).fetchall()
    state = {row["key"]: row["value_json"] for row in rows}
    candidates = [json.loads(value) for key, value in state.items()
                  if key.startswith("creator:")
                  and f"watched:{key.removeprefix('creator:')}" not in state]
    return sorted(candidates, key=lambda c: (c["first_seen_at"], c["creator"]))
