"""Session records for passive trials, read from the harnesses' own local logs (PLAN rev 7
§ Pragmatic telemetry; AC-7).

    collect_open(registry, home)     # every finished session since each trial began

Only metadata is taken: the session id from the file's name, the start time, how many prompts were
typed, and the marks that say how it was started. Prompt and reply text is never looked at, stored or
sent, and nothing a log says is acted on. What cannot be read is left out, so passive_trial reports
the session as unknown instead of counting it. No metrics, notes, issues or stop signals are taken:
breakage and scope violations stay Dan's to report.

Where each harness writes, below the home directory, and what its log tells about origin:

    claude  .claude/projects/*/<id>.jsonl
            typed at a terminal: entrypoint "cli" and a prompt marked typed. Headless ("sdk-cli")
            is unknown. Subagent logs sit one level deeper and are not sessions.
    codex   .codex/sessions/Y/M/D/rollout-<time>-<id>.jsonl
            typed at a terminal: originator "codex-tui", source "cli". `codex exec` is unknown.
    agy     .gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript.jsonl
            typed at a terminal: the id is in the input history (history.jsonl). The transcript
            itself marks typed and headless prompts alike, so anything else is unknown.

No harness can tell a person from a program typing into the terminal, so nothing is ever called
"interactive". A terminal session is "delegated", which a trial counts the same. A headless run
may be a delegation, a planner, a smoke check or a cron job, so it gets no origin.
"""
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from itv import passive_trial
from itv.records import utc_iso

QUIET = timedelta(hours=1)      # a log still being written is not yet a finished session
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_ID = re.compile(_UUID)
_AGY = ".gemini/antigravity-cli"


class _Older(Exception):
    """The session started before the trial: the rest of its log does not matter."""


class _Session:
    def __init__(self, since):
        self.since, self.started = since, None
        self.turns, self.replied, self.terminal = 0, False, False

    def at(self, stamp):
        """Note a row's time. The earliest one is the start of the session."""
        if not isinstance(stamp, str):
            return
        try:
            stamp = utc_iso(stamp)
        except (ValueError, OverflowError):
            return
        if stamp <= self.since:
            raise _Older
        if not self.started or stamp < self.started:
            self.started = stamp


def _rows(path):
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except (ValueError, RecursionError):
                continue        # a partial or damaged line
            if isinstance(row, dict):
                yield row


def _object(value):
    return value if isinstance(value, dict) else {}


# --- one reader per harness: fills `session`, or returns False for a subagent --------------------

def _claude(path, session_id, session, context):
    entrypoints, typed = set(), False
    for row in _rows(path):
        session.at(row.get("timestamp"))
        if row.get("isSidechain"):
            continue
        if "entrypoint" in row:
            entrypoints.add(str(row["entrypoint"]))
        if row.get("type") == "assistant":
            session.replied = True
        elif (row.get("type") == "user" and not row.get("isMeta")
              and not row.get("isCompactSummary")):
            # Tool results, notices and messages from other sessions carry none of these marks.
            source = row.get("promptSource")
            keyed = (source in ("typed", "queued")
                     or _object(row.get("origin")).get("kind") == "human")
            session.turns += keyed or source == "sdk"
            typed = typed or keyed
    session.terminal = typed and entrypoints == {"cli"}


def _codex(path, session_id, session, context):
    meta = None
    for row in _rows(path):
        session.at(row.get("timestamp"))
        kind, payload = row.get("type"), _object(row.get("payload"))
        if kind == "session_meta" and meta is None and payload.get("id") == session_id:
            meta = payload      # a fork also copies its parent's row, under the parent's id
            session.at(meta.get("timestamp"))
            source = meta.get("source")
            if (meta.get("parent_thread_id") or meta.get("thread_source") == "subagent"
                    or "subagent" in _object(source)):
                return False
        elif kind == "event_msg" and payload.get("type") == "user_message":
            session.turns += 1
        elif (kind == "event_msg" and payload.get("type") == "agent_message"
              or kind == "response_item" and payload.get("role") == "assistant"):
            session.replied = True
    if meta is None:
        session.replied = False             # not a rollout this can read
        return
    session.terminal = meta.get("originator") == "codex-tui" and meta.get("source") == "cli"


def _agy(path, session_id, session, context):
    typed, children = context
    if session_id in children:
        return False
    for row in _rows(path):
        session.at(row.get("created_at"))
        if row.get("type") == "USER_INPUT" and row.get("source") == "USER_EXPLICIT":
            session.turns += 1
        elif row.get("type") == "PLANNER_RESPONSE":
            session.replied = True
    session.terminal = session_id in typed


def _agy_context(root):
    """(ids with typed input, ids of subagent conversations)."""
    base, typed, children = root / _AGY, set(), set()
    try:
        typed = {str(row.get("conversationId")) for row in _rows(base / "history.jsonl")}
    except OSError:
        pass
    try:
        path = (base / "conversation_summaries.db").resolve()
        # The database is in WAL mode, where mode=ro alone still creates -wal and -shm files here.
        # Without a -wal file the main file is complete; with one, agy's own -shm is only read.
        how = "readonly_shm=1" if Path(f"{path}-wal").exists() else "immutable=1"
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&{how}", uri=True, timeout=1)) as db:
            children = {row[0] for row in db.execute(
                "SELECT conversation_id FROM conversation_summaries"
                " WHERE parent_conversation_id != ''")}
    except sqlite3.Error:
        pass
    return typed, children


def _claude_files(root):
    for path in (root / ".claude/projects").glob("*/*.jsonl"):
        yield path, path.stem


def _codex_files(root):
    for path in (root / ".codex/sessions").glob("*/*/*/rollout-*.jsonl"):
        yield path, path.stem[-36:]


def _agy_files(root):
    for path in (root / _AGY / "brain").glob("*/.system_generated/logs/transcript.jsonl"):
        yield path, path.parents[2].name


_HARNESSES = {"claude": (_claude_files, _claude), "codex": (_codex_files, _codex),
              "agy": (_agy_files, _agy)}


def collect(root, harnesses, *, since, now=None, skip=frozenset()):
    """Metadata of every finished session of `harnesses` under `root` that began after `since`.

    `root` is the home directory the harnesses write below; `since` is a utc_iso time. Ids in `skip`
    are not opened. Returns what passive_trial.observe_session takes, oldest first.
    """
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    first, last = datetime.fromisoformat(since.replace("Z", "+00:00")), now - QUIET
    found = []
    for harness in sorted(set(harnesses) & set(_HARNESSES)):
        files, read = _HARNESSES[harness]
        context = _agy_context(root) if harness == "agy" else None
        for path, session_id in files(root):
            # Only a well-formed id is taken from a name, so no other text can be stored.
            if session_id in skip or not _ID.fullmatch(session_id):
                continue
            session = _Session(since)
            try:
                if not first.timestamp() < path.stat().st_mtime <= last.timestamp():
                    continue
                if read(path, session_id, session, context) is False:
                    continue
            except (_Older, OSError):
                continue
            if not (session.replied and session.started):
                continue        # nothing ran, or nothing here can be read
            record = {"session_id": session_id, "harness": harness, "started_at": session.started}
            if session.turns:
                record["turns"] = int(session.turns)
            if session.terminal:
                record["origin"] = "delegated"
            found.append(record)
    return sorted(found, key=lambda r: (r["started_at"], r["session_id"]))


# --- into the open trials ------------------------------------------------------------------------

covers = passive_trial.covers       # one rule for what is read here and what a trial counts


def collect_open(registry, home, *, now=None):
    """Record the sessions of every trial still counting. Returns {trial id: Status}."""
    with registry.transaction() as conn:
        ids = [row["id"] for row in conn.execute(
            "SELECT id FROM trial WHERE state IN (?, ?) ORDER BY id",
            (passive_trial.OBSERVING, passive_trial.KEEP_REQUESTED))]
    done = {}
    for trial_id in ids:
        trial = passive_trial._load(registry, trial_id)
        with registry.transaction() as conn:
            settled = {row["session_id"] for row in conn.execute(
                "SELECT session_id, observed_json FROM trial_session WHERE trial_id = ?",
                (trial_id,)) if json.loads(row["observed_json"])["comparable"] is not None}
        for meta in collect(home, covers(trial["plan"]), since=trial["started_at"], now=now,
                            skip=settled):
            passive_trial.observe_session(registry, trial_id, meta)
        done[trial_id] = passive_trial.status(registry, trial_id)
    return done
