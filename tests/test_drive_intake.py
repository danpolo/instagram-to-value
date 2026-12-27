"""Read-only Drive intake (ITV-IMPL-11) against a fake rclone runner. No network, no real rclone."""
import json
import logging
import os
import re
from collections import namedtuple
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from itv import drive_intake as di
from itv import records
from itv.registry import Registry
from itv.telegram_workflow import KIND

REPO = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "drive_intake"
Proc = namedtuple("Proc", "returncode stdout stderr")

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)
FOLDERS = {"saved": "fake-saved-folder", "watchlist": "fake-watch-folder",
           "backfill": "fake-backfill-folder"}
CANARY = "CANARY-PRIVATE-KEY"
WRITE_VERBS = {"copy", "copyto", "copyurl", "sync", "bisync", "move", "moveto", "moveid", "delete",
               "deletefile", "purge", "mkdir", "rmdir", "rmdirs", "touch", "rcat", "rcd", "mount",
               "serve", "settier", "cleanup", "dedupe", "link", "config", "shortcut", "untrash",
               "rescue", "chpar", "set", "drives", "query", "upload"}


def stamp(hours_ago=1.0):
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def fixture_bytes(name):
    text = (FIXTURES / name).read_text(encoding="utf-8")
    return ("\ufeff" + text.replace("\n", "\r\n")).encode("utf-8")


class Drive:
    """A fake `rclone` over in-memory folders. Every argv it receives is recorded."""

    def __init__(self):
        self.folders = {folder: {} for folder in FOLDERS.values()}
        self.calls, self.timeouts = [], []
        self.on_export = None       # hook(doc) run after the bytes are written
        self.list_result = None     # Proc or exception replacing the next listings
        self.export_result = None   # Proc or exception replacing the download
        self.partial = None         # bytes written before a failing export_result

    def add(self, stream, doc_id, *, name=None, data=None, modified=None, size=-1):
        doc = {"id": doc_id, "name": name or f"ITV {stream} 2026-12-22 05:57",
               "data": fixture_bytes("saved.txt") if data is None else data,
               "modified": modified or stamp(), "size": size}
        self.folders[FOLDERS[stream]][doc_id] = doc
        return doc

    def __call__(self, argv, *, timeout):
        self.calls.append(list(argv))
        self.timeouts.append(timeout)
        folder = self.folders[argv[argv.index("--drive-root-folder-id") + 1]]
        if "lsjson" in argv:
            if isinstance(self.list_result, BaseException):
                raise self.list_result
            if self.list_result is not None:
                return self.list_result
            items = [{"Path": d["name"] + (".txt" if d["size"] == -1 else ""),
                      "Name": d["name"] + (".txt" if d["size"] == -1 else ""),
                      "Size": d["size"], "MimeType": "text/plain", "ModTime": d["modified"],
                      "IsDir": False, "ID": d["id"]} for d in folder.values()]
            return Proc(0, json.dumps(items), "")
        doc_id, target = argv[-2], Path(argv[-1])
        if self.export_result is not None:
            if self.partial is not None:
                target.write_bytes(self.partial)
            if isinstance(self.export_result, BaseException):
                raise self.export_result
            return self.export_result
        target.write_bytes(folder[doc_id]["data"])
        if self.on_export:
            self.on_export(folder[doc_id])
        return Proc(0, "", "")

    def exports(self):
        return [argv[-2] for argv in self.calls if "copyid" in argv]


@pytest.fixture
def drive():
    return Drive()


@pytest.fixture
def registry():
    with Registry(":memory:") as reg:      # no disk syncs; nothing here reopens it
        yield reg


@pytest.fixture
def key_file(tmp_path):
    path = tmp_path / "sa.json"
    path.write_text(CANARY)
    path.chmod(0)          # reading it from Python would raise
    return path


def write_config(tmp_path, key_file, **changes):
    data = {"inbox_saved_folder_id": FOLDERS["saved"],
            "inbox_watchlist_folder_id": FOLDERS["watchlist"],
            "inbox_backfill_folder_id": FOLDERS["backfill"],
            "service_account_file": str(key_file), **changes}
    path = tmp_path / "drive.json"
    path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}))
    return path


@pytest.fixture
def config(tmp_path, key_file):
    return di.load_config(write_config(tmp_path, key_file))


@pytest.fixture
def poll(config, registry, drive, tmp_path):
    def run(now=NOW):
        return di.poll(config, registry, run=drive, now=now, workdir=tmp_path / "work")
    return run


def ack_all(registry, result):
    with registry.transaction():
        for document in result.documents:
            di.acknowledge(registry, document)


def reasons(result):
    return sorted(gap.reason for gap in result.gaps)


def promoted(tmp_path):
    return sorted(p.name for p in (tmp_path / "work").rglob("*") if p.is_file())


def messages(registry):
    return [i["payload"]["text"] for i in registry.intents(kind=KIND)]


# --- configuration ------------------------------------------------------------------------------

def test_config_defaults_and_folder_switch_is_an_edit(tmp_path, key_file, drive, registry):
    config = di.load_config(write_config(tmp_path, key_file))
    assert (config.silence_hours, config.manual_link_gap_hours) == (30, 36)
    drive.folders["other-folder"] = {}
    switched = di.load_config(write_config(tmp_path, key_file,
                                           inbox_saved_folder_id="other-folder"))
    di.poll(switched, registry, run=drive, now=NOW, workdir=tmp_path / "work")
    used = {argv[argv.index("--drive-root-folder-id") + 1] for argv in drive.calls}
    assert used == {"other-folder", FOLDERS["watchlist"], FOLDERS["backfill"]}


@pytest.mark.parametrize("changes", [
    {"inbox_saved_folder_id": None},
    {"inbox_saved_folder_id": "--drive-scope=drive"},
    {"inbox_backfill_folder_id": "a b"},
    {"service_account_file": "relative.json"},
    {"service_account_file": 7},
    {"silence_hours": 0},
    {"manual_link_gap_hours": "36"},
    {"backlog_until": "2026-12-22T00:00:00"},
    {"backlog_until": "soon"},
    {"backlog_until": 20261222},
    {"scope": "drive"},
])
def test_bad_config_is_refused(tmp_path, key_file, changes):
    with pytest.raises(ValueError):
        di.load_config(write_config(tmp_path, key_file, **changes))


def test_backlog_cutoff_is_optional_and_kept_in_utc(tmp_path, key_file):
    assert di.load_config(write_config(tmp_path, key_file)).backlog_until is None
    config = di.load_config(write_config(tmp_path, key_file,
                                         backlog_until="2026-12-22T00:00:00+02:00"))
    assert config.backlog_until == "2026-12-21T22:00:00Z"


def test_example_config_loads_and_holds_placeholders_only():
    path = REPO / "config" / "drive.example.json"
    di.load_config(path)
    data = json.loads(path.read_text())
    assert all(data[k].startswith("REPLACE_") for k in data if k.endswith("_folder_id"))


# --- reading ------------------------------------------------------------------------------------

def test_returns_complete_documents_for_every_stream(poll, drive, registry, tmp_path):
    drive.add("saved", "doc-s")
    drive.add("watchlist", "doc-w", data=fixture_bytes("watchlist.txt"))
    drive.add("backfill", "doc-b")
    result = poll()
    assert result.gaps == []
    by_id = {d.doc_id: d for d in result.documents}
    document = by_id["doc-s"]
    assert isinstance(document, records.ExportDocument)
    assert document.stream is records.Stream.SAVED
    assert document.name == "ITV saved 2026-12-22 05:57"
    assert document.path == "inbox/saved/ITV saved 2026-12-22 05:57"
    assert document.modified_time == "2026-12-22T08:00:00Z"
    assert document.observed_at == "2026-12-22T09:00:00Z"
    assert document.text.startswith("ITV saved ")           # BOM stripped
    assert "Caption: " in document.text
    assert document.sha256 == records.digest(document.text) == document.content_digest
    assert by_id["doc-w"].stream is records.Stream.WATCHLIST
    assert by_id["doc-b"].stream is records.Stream.BACKFILL
    assert registry.record_receipt(document).created
    assert promoted(tmp_path) == ["doc-b.txt", "doc-s.txt", "doc-w.txt"]


def test_unchanged_doc_is_skipped_and_modified_doc_is_read_again(poll, drive, registry):
    doc = drive.add("saved", "doc-1", modified=stamp(3))
    ack_all(registry, poll())
    assert poll().documents == [] and drive.exports() == ["doc-1"]
    doc.update(modified=stamp(1), data=b"ITV saved\r\ncorrected\r\n")
    assert [d.text for d in poll().documents] == ["ITV saved\r\ncorrected\r\n"]


def test_unacknowledged_doc_is_offered_again(poll, drive, registry):
    drive.add("saved", "doc-1")
    first = poll()
    with pytest.raises(RuntimeError), registry.transaction():
        di.acknowledge(registry, first.documents[0])
        raise RuntimeError("intake failed")
    assert [d.doc_id for d in poll().documents] == ["doc-1"]


def test_plain_text_file_keeps_its_name(poll, drive):
    drive.add("saved", "doc-1", name="notes.md", size=12, data=b"plain report\n")
    assert [d.name for d in poll().documents] == ["notes.md"]


def test_doc_changing_mid_export_is_retried(poll, drive):
    drive.add("saved", "doc-1", data=b"first\n", modified=stamp(2))

    def edit(doc):
        drive.on_export = None
        doc.update(data=b"second\n", modified=stamp(1))
    drive.on_export = edit
    result = poll()
    assert [d.text for d in result.documents] == ["second\n"]
    assert result.documents[0].modified_time == "2026-12-22T08:00:00Z"
    assert drive.exports() == ["doc-1", "doc-1"]


def test_doc_that_keeps_changing_is_not_returned(poll, drive, registry, tmp_path):
    drive.add("saved", "doc-1")
    drive.on_export = lambda doc: doc.update(modified=stamp(len(drive.calls) / 100))
    result = poll()
    assert result.documents == [] and reasons(result) == ["drive_doc_unstable"]
    assert len(drive.exports()) == di.MAX_ATTEMPTS
    assert promoted(tmp_path) == []


@pytest.mark.parametrize("failure", [
    Proc(1, "", CANARY), TimeoutError(CANARY), Proc(0, "", ""),  # last: exit 0 but no file
])
def test_failed_or_partial_export_is_not_checkpointed(poll, drive, registry, tmp_path, failure,
                                                      caplog):
    drive.add("saved", "doc-1")
    drive.export_result = failure
    drive.partial = None if failure == Proc(0, "", "") else b"half a repo"
    with caplog.at_level(logging.DEBUG):
        result = poll()
    assert result.documents == [] and reasons(result) == ["drive_export_failed"]
    assert promoted(tmp_path) == []
    everything = caplog.text + repr(result) + repr(registry.intents())
    with registry.transaction() as conn:
        everything += repr([tuple(r) for r in conn.execute("SELECT * FROM gap")])
    assert CANARY not in everything
    drive.export_result = drive.partial = None
    assert [d.doc_id for d in poll().documents] == ["doc-1"]


@pytest.mark.parametrize("data", [b"", b"\xff\xfe\x00bad", b"\xef\xbb\xbf\r\n"])
def test_empty_or_undecodable_export_is_a_failure(poll, drive, tmp_path, data):
    drive.add("saved", "doc-1", data=data)
    result = poll()
    assert result.documents == [] and reasons(result) == ["drive_export_failed"]
    assert promoted(tmp_path) == []


def test_temp_then_promote(poll, drive, tmp_path):
    drive.add("saved", "doc-1")
    seen = []
    drive.on_export = lambda doc: seen.append((Path(drive.calls[-1][-1]), promoted(tmp_path)))
    poll()
    target, during = seen[0]
    assert during == [target.name] and target.name != "doc-1.txt"
    assert promoted(tmp_path) == ["doc-1.txt"]


def test_doc_name_cannot_steer_the_local_file(poll, drive, tmp_path):
    drive.add("saved", "doc-1", name="../../../escape")
    assert [d.doc_id for d in poll().documents] == ["doc-1"]
    assert promoted(tmp_path) == ["doc-1.txt"]


@pytest.mark.parametrize("item", [{"ID": "--delete"}, {"ID": ""}, {"ModTime": "yesterday"}])
def test_malformed_listing_entry_is_a_gap_and_never_reaches_argv(poll, drive, item):
    entry = {"Name": "x.txt", "Size": -1, "ModTime": stamp(), "ID": "ok", **item}
    drive.list_result = Proc(0, json.dumps([entry]), "")
    result = poll()
    assert result.documents == [] and "drive_bad_entry" in reasons(result)
    assert drive.exports() == []


def test_unsupported_file_is_visible(poll, drive):
    drive.add("saved", "doc-1", name="photo.jpg", size=10)
    result = poll()
    assert result.documents == [] and reasons(result) == ["drive_unsupported_file"]
    assert drive.exports() == []


@pytest.mark.parametrize("failure", [
    Proc(3, "", CANARY), OSError(CANARY), Proc(0, "not json", ""), Proc(0, "{}", ""),
    Proc(0, "[" + " " * (di.MAX_LISTING_BYTES) + "]", ""),
])
def test_failed_listing_is_a_gap_per_stream(poll, drive, failure):
    drive.list_result = failure
    result = poll()
    assert result.documents == [] and reasons(result) == ["drive_list_failed"] * 3
    assert CANARY not in repr(result)


# --- bounds -------------------------------------------------------------------------------------

def test_every_call_is_bounded_in_time_and_size(poll, drive):
    drive.add("saved", "doc-1")
    poll()
    assert all(0 < t <= 300 for t in drive.timeouts)
    for argv in drive.calls:
        for flag in ("--contimeout", "--timeout", "--retries"):
            assert flag in argv
        if "copyid" in argv:
            assert argv[argv.index("--max-transfer") + 1] == f"{di.MAX_DOC_BYTES}B"


def test_oversized_export_and_file_are_refused(poll, drive, tmp_path):
    drive.add("saved", "doc-1", data=b"x" * (di.MAX_DOC_BYTES + 1))
    drive.add("saved", "doc-2", name="big.txt", size=di.MAX_DOC_BYTES + 1)
    result = poll()
    assert result.documents == [] and reasons(result) == ["drive_too_large"] * 2
    assert drive.exports() == ["doc-1"] and promoted(tmp_path) == []


def test_exports_per_poll_are_capped_newest_first_and_the_rest_follow(poll, drive, registry):
    total = di.MAX_EXPORTS_PER_POLL + 3
    for i in range(total):
        drive.add("backfill", f"doc-{i:03}", modified=stamp(total - i))
    first = poll()
    assert [d.doc_id for d in first.documents] == [f"doc-{i:03}" for i in range(3, total)]
    ack_all(registry, first)
    assert [d.doc_id for d in poll().documents] == ["doc-000", "doc-001", "doc-002"]


@pytest.mark.parametrize("data", [b"\xff\xfe\x00", None])      # unreadable, or never stored
def test_reports_that_keep_failing_do_not_hold_back_older_ones(poll, drive, registry, data):
    drive.add("backfill", "older", modified=stamp(100))
    for i in range(di.MAX_EXPORTS_PER_POLL):
        drive.add("backfill", f"bad-{i:03}", data=data, modified=stamp(1))
    poll()                                   # nothing is acknowledged
    assert "older" in [d.doc_id for d in poll(NOW + timedelta(hours=1)).documents]


def test_a_corrected_report_goes_ahead_of_ones_already_tried(poll, drive, registry):
    total = di.MAX_EXPORTS_PER_POLL + 1
    for i in range(total):
        drive.add("backfill", f"doc-{i:03}", modified=stamp(total - i + 1))
    poll()
    poll(NOW + timedelta(hours=1))
    drive.folders[FOLDERS["backfill"]]["doc-001"]["modified"] = stamp(0.5)
    again = poll(NOW + timedelta(hours=2))
    assert "doc-001" in [d.doc_id for d in again.documents]


# --- read-only ----------------------------------------------------------------------------------

def test_argv_allows_only_reads_with_the_readonly_scope(poll, drive, registry, key_file):
    drive.add("saved", "doc-1")
    drive.add("watchlist", "doc-2")
    ack_all(registry, poll())
    assert len(drive.calls) >= 5
    for argv in drive.calls:
        assert argv[0] == di.RCLONE
        assert argv[argv.index("--config") + 1] == "/dev/null"
        assert argv[argv.index("--drive-scope") + 1] == "drive.readonly"
        assert argv.count("--drive-scope") == 1
        assert argv[argv.index("--drive-service-account-file") + 1] == str(key_file)
        assert argv[argv.index("--drive-export-formats") + 1] == "txt"
        assert not any(a.startswith(("--drive-scope=", "--drive-impersonate",
                                     "--drive-service-account-credentials")) for a in argv)
        assert not WRITE_VERBS & set(argv)
        if "lsjson" in argv:
            assert "copyid" not in argv and argv[-2:] == ["--", ":drive:"]
        else:
            assert argv[argv.index("backend") + 1] == "copyid" and argv[-4:-2] == ["--", ":drive:"]
            assert argv[-1].startswith("/")
        assert not any(CANARY in a for a in argv)


@pytest.mark.parametrize("command", [
    ("delete",), ("copyto",), ("backend", "moveid"), ("backend", "untrash"), ("sync",),
])
def test_any_other_command_cannot_be_built(config, command):
    with pytest.raises(ValueError):
        di._argv(config, "folder", command)


def test_default_runner_ignores_rclone_environment_overrides(monkeypatch):
    monkeypatch.setenv("RCLONE_DRIVE_SCOPE", "drive")
    monkeypatch.setenv("RCLONE_DRIVE_SERVICE_ACCOUNT_CREDENTIALS", CANARY)
    done = di.run_rclone(["/usr/bin/env"], timeout=10)
    assert done.returncode == 0
    assert "RCLONE_" not in done.stdout


# --- silence alarm ------------------------------------------------------------------------------

def test_one_gap_and_message_per_stream_per_silent_episode(poll, drive, registry):
    drive.add("saved", "s1", modified=stamp(31))
    drive.add("watchlist", "w1", modified=stamp(29))
    drive.add("backfill", "b1", modified=stamp(1000))
    first = poll()
    assert reasons(first) == ["drive_silence"]
    assert first.gaps[0].locator.startswith("drive:saved:")
    ack_all(registry, first)
    assert poll().gaps == [] and poll(NOW + timedelta(hours=0.5)).gaps == []
    assert len(messages(registry)) == 1
    assert "saved" in messages(registry)[0]
    assert "2026-12-21 04:00" in messages(registry)[0]          # Israel time

    assert reasons(poll(NOW + timedelta(hours=2))) == ["drive_silence"]   # watchlist
    assert len(messages(registry)) == 2

    drive.add("saved", "s2", modified=stamp(-2))                # a new Doc ends the episode
    assert poll(NOW + timedelta(hours=3)).gaps == []
    assert len(messages(registry)) == 2
    assert reasons(poll(NOW + timedelta(hours=33))) == ["drive_silence"]  # next episode
    assert len(messages(registry)) == 3
    with registry.transaction() as conn:
        assert conn.execute("SELECT count(*) FROM gap").fetchone()[0] == 3


def test_deleting_the_newest_doc_does_not_restart_an_episode(poll, drive, registry):
    drive.add("saved", "s1", modified=stamp(50))
    drive.add("saved", "s2", modified=stamp(40))
    drive.add("watchlist", "w1")
    poll()
    del drive.folders[FOLDERS["saved"]]["s2"]
    assert "drive_silence" not in reasons(poll())
    assert len(messages(registry)) == 1


def test_folder_that_never_had_a_doc_alarms_after_the_silence_window(poll, registry):
    assert poll().gaps == []
    assert poll(NOW + timedelta(hours=29)).gaps == []
    assert reasons(poll(NOW + timedelta(hours=31))) == ["drive_silence"] * 2
    assert len(messages(registry)) == 2


def test_listing_outage_still_raises_the_alarm(poll, drive, registry):
    drive.add("saved", "s1")
    drive.add("watchlist", "w1")
    ack_all(registry, poll())
    drive.list_result = Proc(1, "", "")
    result = poll(NOW + timedelta(hours=31))
    assert reasons(result).count("drive_silence") == 2
    assert all("could not be listed" in text for text in messages(registry))


def test_older_doc_appearing_after_the_alarm_does_not_restart_the_episode(poll, drive, registry):
    drive.list_result = Proc(1, "", "")
    poll()
    assert reasons(poll(NOW + timedelta(hours=31))).count("drive_silence") == 2
    drive.list_result = None
    drive.add("saved", "s1", modified=stamp(5))                 # older than the first poll
    assert reasons(poll(NOW + timedelta(hours=32))) == []
    assert len(messages(registry)) == 2
    drive.add("saved", "s2", modified=stamp(-33))               # a new Doc ends the episode
    assert reasons(poll(NOW + timedelta(hours=34))) == []
    assert reasons(poll(NOW + timedelta(hours=64))) == ["drive_silence"]


# --- opt-in: real exports, counts only ----------------------------------------------------------

@pytest.mark.skipif(not os.environ.get("ITV_SHADOW_DOCS_DIR"), reason="ITV_SHADOW_DOCS_DIR unset")
def test_real_shadow_exports_are_read_whole(poll, drive):
    root = Path(os.environ["ITV_SHADOW_DOCS_DIR"]) / "inbox"
    total = 0
    for stream in FOLDERS:
        for path in sorted((root / stream).glob("*.txt")):
            total += 1
            drive.add(stream, f"real-{total}", name=path.stem, data=path.read_bytes())
    result = poll()
    named = sum(d.text.splitlines()[0] == d.name for d in result.documents)
    stamped = sum(bool(re.fullmatch(r"ITV \w+ \d{4}-\d\d-\d\d \d\d:\d\d", d.name))
                  for d in result.documents)
    counts = (total, len(result.documents), named, stamped, len(result.gaps))
    print(f"shadow docs: files={total} read={len(result.documents)} first_line_is_name={named}")
    assert total and counts == (total, total, total, total, 0)
