"""Read-only Drive intake: fetch new and changed reports, and say so when they stop arriving.

`poll` lists the three inbox folders with the pinned `rclone`, exports what has changed and
returns it. It never writes to Drive: every command is built by `_argv`, which only knows
`lsjson` and `backend copyid` (download by id; a Google Doc is exported in the requested
format) under the `drive.readonly` scope. The key file is handed to rclone by path and is never
opened here; rclone's stderr is never logged or stored.

Nothing is checkpointed here. Intake calls `acknowledge` inside the transaction that stores what
it parsed, so a failed or partial read is offered again. Report text is untrusted input.
"""
import json
import logging
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from itv.records import ExportDocument, Gap, Stream, utc_iso
from itv.telegram_workflow import queue_message

logger = logging.getLogger(__name__)

RCLONE = "/usr/bin/rclone"
NAMESPACE = "drive_intake"
ALARMED_STREAMS = (Stream.SAVED, Stream.WATCHLIST)     # backfill is occasional by design

MAX_ATTEMPTS = 3                        # exports of a Doc that keeps changing under us
MAX_EXPORTS_PER_POLL = 20               # per stream; the rest follow on the next poll
MAX_DOC_BYTES = 2 * 1024 * 1024
MAX_LISTING_BYTES = 4 * 1024 * 1024
LIST_TIMEOUT, EXPORT_TIMEOUT = 90, 180  # seconds, per rclone call

_READS = (("lsjson",), ("backend", "copyid"))
_DRIVE_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*\Z")  # never looks like a flag or a path
_FOLDER_KEYS = {Stream.SAVED: "inbox_saved_folder_id",
                Stream.WATCHLIST: "inbox_watchlist_folder_id",
                Stream.BACKFILL: "inbox_backfill_folder_id"}
_HOUR_DEFAULTS = {"silence_hours": 30, "manual_link_gap_hours": 36}
MAX_HOURS = 8760        # a year; far longer waits overflow the date arithmetic
_ISRAEL = ZoneInfo("Asia/Jerusalem")


@dataclass(frozen=True)
class DriveConfig:
    folders: dict
    service_account_file: str
    silence_hours: float
    manual_link_gap_hours: float
    backlog_until: str | None = None    # UTC; posts first selected by then get no reply


@dataclass(frozen=True)
class DriveDocument(ExportDocument):
    """A complete export, plus the Drive name and the exact version that was read."""
    name: str = ""
    revision: str = ""      # Drive's modified time at full precision

    @property
    def sha256(self):
        return self.content_digest


@dataclass(frozen=True)
class PollResult:
    documents: list
    gaps: list


@dataclass(frozen=True)
class _Entry:
    doc_id: str
    name: str
    size: int
    revision: str


def load_config(path):
    """`drive.json` from the ITV data directory. Unknown keys are refused."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    known = {*_FOLDER_KEYS.values(), "service_account_file", "backlog_until", *_HOUR_DEFAULTS}
    if not isinstance(data, dict) or set(data) - known:
        raise ValueError(f"drive config: unknown keys, allowed are {sorted(known)}")
    folders = {}
    for stream, key in _FOLDER_KEYS.items():
        value = data.get(key)
        if not isinstance(value, str) or not _DRIVE_ID.match(value):
            raise ValueError(f"drive config: {key} must be a Drive folder id")
        folders[stream] = value
    account = data.get("service_account_file")
    if not isinstance(account, str) or not os.path.isabs(os.path.expanduser(account)):
        raise ValueError("drive config: service_account_file must be an absolute path")
    hours = {key: data.get(key, default) for key, default in _HOUR_DEFAULTS.items()}
    for key, value in hours.items():
        if type(value) not in (int, float) or not 0 < value <= MAX_HOURS:
            raise ValueError(f"drive config: {key} must be a positive number of hours, "
                             f"at most {MAX_HOURS} (a year)")
    backlog = data.get("backlog_until")
    if backlog is not None:
        try:
            if not isinstance(backlog, str):
                raise ValueError
            backlog = utc_iso(backlog)
        except (ValueError, OverflowError):   # a year 1 or 9999 offset leaves the calendar
            raise ValueError("drive config: backlog_until must be an ISO-8601 time with an "
                             "offset, such as 2026-12-22T00:00:00+02:00") from None
    return DriveConfig(folders, os.path.expanduser(account), backlog_until=backlog, **hours)


def run_rclone(argv, *, timeout):
    """The default runner. `RCLONE_*` variables could override the flags, so they are dropped."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("RCLONE_")}
    return subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, errors="replace", timeout=timeout)


def _argv(config, folder_id, command, *args, flags=()):
    if command not in _READS:
        raise ValueError(f"not a read command: {command}")
    return [RCLONE, "--config", "/dev/null",
            "--drive-service-account-file", config.service_account_file,
            "--drive-scope", "drive.readonly",
            "--drive-root-folder-id", folder_id,
            "--drive-export-formats", "txt",
            "--drive-skip-shortcuts",           # a shortcut could point outside the folder
            "--contimeout", "30s", "--timeout", "60s",
            "--retries", "1", "--low-level-retries", "3",
            *command, *flags, "--", ":drive:", *args]


def _call(run, argv, timeout):
    """(stdout, "") on success, else (None, a description that carries no rclone output)."""
    try:
        done = run(argv, timeout=timeout)
    except Exception as exc:
        return None, type(exc).__name__
    if done.returncode != 0:
        return None, f"exit {done.returncode}"
    return done.stdout, ""


def _revision(value):
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("no timezone")
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _entry(item):
    """A listing item as an `_Entry`, or a `Gap` saying why it cannot be read."""
    try:
        doc_id, name, size = item["ID"], item["Name"], item["Size"]
        revision = _revision(item["ModTime"])
        if not (_DRIVE_ID.match(doc_id) and isinstance(name, str) and type(size) is int):
            raise ValueError("bad field")
    except (KeyError, TypeError, ValueError, AttributeError):
        return Gap("drive_bad_entry")
    if size < 0:                        # a Google Doc: rclone appends the export extension
        name = name.removesuffix(".txt")
    elif not name.lower().endswith((".txt", ".md")):
        return Gap("drive_unsupported_file", detail=doc_id)
    return _Entry(doc_id, name, size, revision)


class _Poll:
    def __init__(self, config, registry, run, now, workdir):
        self.config, self.registry, self.run = config, registry, run
        self.now = utc_iso(now)
        self.workdir = Path(workdir).resolve()
        self.documents, self.gaps = [], []

    def gap(self, stream, reason, *, about="", detail=""):
        gap = Gap(reason, locator=":".join(filter(None, ("drive", stream, about))), detail=detail)
        self.registry.record_gap(gap)
        self.gaps.append(gap)
        logger.warning("%s %s %s", gap.locator, reason, detail)

    def listing(self, stream):
        """{doc_id: _Entry} for the stream's folder, or None when it could not be listed."""
        argv = _argv(self.config, self.config.folders[stream], ("lsjson",),
                     flags=("--files-only",))
        out, error = _call(self.run, argv, LIST_TIMEOUT)
        if out is not None and len(out) > MAX_LISTING_BYTES:
            out, error = None, "listing too large"
        if out is not None:
            try:
                items = json.loads(out)
                if not isinstance(items, list):
                    raise ValueError
            except ValueError:
                out, error = None, "unreadable listing"
        if out is None:
            self.gap(stream, "drive_list_failed", about=self.now[:10], detail=error)
            return None
        entries = {}
        for item in items:
            entry = _entry(item)
            if isinstance(entry, Gap):
                self.gap(stream, entry.reason, about=entry.detail)
            else:
                entries[entry.doc_id] = entry
        return entries

    def export(self, stream, entry):
        """Download into the partial area: (path, text), or None with a gap recorded."""
        part = self.workdir / "partial" / f"{entry.doc_id}.part"
        part.parent.mkdir(parents=True, exist_ok=True)
        part.unlink(missing_ok=True)
        about = f"{entry.doc_id}:{entry.revision}"
        if entry.size > MAX_DOC_BYTES:
            self.gap(stream, "drive_too_large", about=about)
            return None
        argv = _argv(self.config, self.config.folders[stream], ("backend", "copyid"),
                     entry.doc_id, str(part),
                     flags=("--max-transfer", f"{MAX_DOC_BYTES}B", "--cutoff-mode", "hard"))
        out, error = _call(self.run, argv, EXPORT_TIMEOUT)
        reason = "drive_export_failed"
        if out is not None:
            try:
                if part.stat().st_size > MAX_DOC_BYTES:
                    reason, error = "drive_too_large", ""
                else:
                    text = part.read_bytes().decode("utf-8-sig")
                    if text.strip():
                        return part, text
                    error = "empty export"
            except FileNotFoundError:
                error = "no file written"
            except UnicodeDecodeError:
                error = "not UTF-8"
        part.unlink(missing_ok=True)
        self.gap(stream, reason, about=about, detail=error)
        return None

    def fetch(self, stream, entries):
        """Export what changed, and keep only versions that did not move while being read."""
        changed = [e for e in entries.values()
                   if (self.registry.get_state(NAMESPACE, f"doc:{e.doc_id}") or {})
                   .get("revision") != e.revision]
        changed.sort(key=lambda e: (e.revision, e.doc_id), reverse=True)

        def tried(entry):       # "" for a version never tried: those go first
            last = self.registry.get_state(NAMESPACE, f"tried:{entry.doc_id}") or {}
            return last["at"] if last.get("revision") == entry.revision else ""

        changed.sort(key=tried)     # then the longest untried, so failures take turns
        pending = changed[:MAX_EXPORTS_PER_POLL]
        for entry in pending:
            self.registry.set_state(NAMESPACE, f"tried:{entry.doc_id}",
                                    {"revision": entry.revision, "at": self.now})
        complete = []
        for _ in range(MAX_ATTEMPTS):
            if not pending:
                break
            exported = [(e, done) for e in pending if (done := self.export(stream, e))]
            if not exported:
                pending = []
                break
            after = self.listing(stream)
            pending = []
            for entry, (part, text) in exported:
                current = after.get(entry.doc_id) if after is not None else None
                if current is not None and current.revision == entry.revision:
                    complete.append(self.promote(stream, entry, part, text))
                    continue
                part.unlink(missing_ok=True)
                if current is not None:
                    pending.append(current)
                elif after is not None:
                    self.gap(stream, "drive_doc_vanished", about=entry.doc_id)
        for entry in pending:
            self.gap(stream, "drive_doc_unstable", about=f"{entry.doc_id}:{entry.revision}")
        self.documents += sorted(complete, key=lambda d: (d.revision, d.doc_id))

    def promote(self, stream, entry, part, text):
        # The local file is named by id: a Doc name is untrusted and only ever stored as text.
        target = self.workdir / "inbox" / stream / f"{entry.doc_id}.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(part, target)
        return DriveDocument(stream=stream, doc_id=entry.doc_id, modified_time=entry.revision,
                             observed_at=self.now, text=text,
                             path=f"inbox/{stream}/{entry.name}", name=entry.name,
                             revision=entry.revision)

    def check_silence(self, stream, entries):
        """One gap and one message per silent episode, keyed by the newest report ever seen.

        Only a report newer than the last alarm's reference starts another episode: an older one
        that shows up later (the first listing after an outage) belongs to the same silence.
        """
        key = f"silence:{stream}"
        state = self.registry.get_state(NAMESPACE, key) or {"since": self.now, "latest": None}
        seen = [utc_iso(e.revision) for e in (entries or {}).values()]
        # A time ahead of now (a wrong clock) would keep the alarm quiet until then.
        state["latest"] = max((t for t in [state["latest"], *seen] if t and t <= self.now),
                              default=None)
        reference = state["latest"] or state["since"]
        silent_for = datetime.fromisoformat(self.now) - datetime.fromisoformat(reference)
        alarm = (silent_for > timedelta(hours=self.config.silence_hours)
                 and reference > state.get("alarmed", ""))
        if alarm:
            state["alarmed"] = reference
        with self.registry.transaction():
            self.registry.set_state(NAMESPACE, key, state)
            if not alarm:
                return
            gap = Gap("drive_silence", locator=f"drive:{stream}:{reference}")
            self.registry.record_gap(gap)
            newest = "none seen yet"
            if state["latest"]:
                local = datetime.fromisoformat(state["latest"]).astimezone(_ISRAEL)
                newest = f"{local:%Y-%m-%d %H:%M} Israel time"
            why = (" The Drive folder could not be listed."
                   if entries is None else "")
            queue_message(
                self.registry, f"drive_silence:{stream}:{reference}",
                f"Gap: no new {stream} report for over {self.config.silence_hours:g} h "
                f"(newest: {newest}).{why} Check that Muse is still running.")
        self.gaps.append(gap)


def poll(config, registry, *, run, now, workdir):
    """New and changed reports from all three folders, and what could not be read.

    `run(argv, timeout=seconds)` returns an object with `returncode` and `stdout` (see
    `run_rclone`); `now` is an aware datetime; `workdir` is a private local directory. Gaps are
    already recorded in the registry, and repeats coalesce there.
    """
    current = _Poll(config, registry, run, now, workdir)
    for stream in Stream:
        entries = current.listing(stream)
        if entries:
            current.fetch(stream, entries)
        if stream in ALARMED_STREAMS:
            current.check_silence(stream, entries)
    return PollResult(current.documents, current.gaps)


def acknowledge(registry, document):
    """Checkpoint a report. Call it inside the transaction that stores what was read from it."""
    registry.set_state(NAMESPACE, f"doc:{document.doc_id}",
                       {"revision": document.revision, "sha256": document.sha256})
