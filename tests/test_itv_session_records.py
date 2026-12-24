"""Session records read from the harness logs into open trials (PLAN rev 7 § Pragmatic telemetry).

Every log here is invented, in the key layout each harness writes. No log content is real.
    python3 -m pytest tests/test_itv_session_records.py -v"""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from itv import passive_trial, proposal, session_records
from itv.records import utc_iso
from test_approval import no_network  # noqa: F401
from test_itv_pilot import Pilot, add_report, report, SAVED  # noqa: F401
from test_passive_trial import Trials
from test_workflow_change import home  # noqa: F401

CANARY = "CANARY-SECRET-5c1e"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
SINCE = "2026-12-20T08:00:00Z"
ALL = ("claude", "codex", "agy")


def sid(n):
    return f"00000000-0000-4000-8000-{n:012d}"


def write(path, rows, *, modified):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    os.utime(path, (modified.timestamp(), modified.timestamp()))
    return path


class Logs:
    """Invented logs under one root, as each harness lays them out below the home directory.

    A session starts at `at`; its file was last written a minute later.
    """

    def __init__(self, root):
        self.root = root

    def claude(self, n, at, *, prompts=2, entrypoint="cli", source="typed", reply=True,
               extra=(), name=None, sidechain=False):
        stamp = utc_iso(at).replace("Z", ".123Z")
        common = {"sessionId": CANARY, "cwd": f"/home/x/{CANARY}", "gitBranch": CANARY,
                  "entrypoint": entrypoint, "userType": "external", "isSidechain": sidechain,
                  "timestamp": stamp}
        rows = [{"type": "last-prompt", "lastPrompt": CANARY, "sessionId": CANARY},
                {"type": "ai-title", "aiTitle": CANARY}]
        for _ in range(prompts):
            mark = {"promptSource": source}
            if source == "typed":
                mark["origin"] = {"kind": "human"}
            rows.append({**common, **mark, "type": "user",
                         "message": {"role": "user", "content": f"{CANARY} please"}})
        if reply:
            rows.append({**common, "type": "assistant",
                         "message": {"role": "assistant",
                                     "content": [{"type": "text", "text": CANARY}]}})
        folder = self.root / ".claude/projects" / f"-home-x-{CANARY}"
        return write(folder / (name or f"{sid(n)}.jsonl"), [*rows, *extra],
                     modified=at + timedelta(minutes=1))

    def codex(self, n, at, *, prompts=2, originator="codex-tui", source="cli", parent=None,
              reply=True):
        stamp = utc_iso(at)
        meta = {"id": sid(n), "timestamp": stamp, "cwd": f"/home/x/{CANARY}",
                "originator": originator, "source": source, "cli_version": CANARY,
                "git": {"branch": CANARY}, "base_instructions": {"text": CANARY}}
        if parent:
            meta |= {"parent_thread_id": parent, "thread_source": "subagent",
                     "source": {"subagent": {"thread_spawn": {"parent_thread_id": parent}}}}
        rows = [{"timestamp": stamp, "type": "session_meta", "payload": meta},
                {"timestamp": stamp, "type": "response_item",
                 "payload": {"type": "message", "role": "user",
                             "content": [{"type": "input_text", "text": f"<env>{CANARY}"}]}}]
        rows += [{"timestamp": stamp, "type": "event_msg",
                  "payload": {"type": "user_message", "message": CANARY}}] * prompts
        if reply:
            rows.append({"timestamp": stamp, "type": "event_msg",
                         "payload": {"type": "agent_message", "message": CANARY}})
        name = f"rollout-{at:%Y-%m-%dT%H-%M-%S}-{sid(n)}.jsonl"
        return write(self.root / f".codex/sessions/{at:%Y/%m/%d}" / name, rows,
                     modified=at + timedelta(minutes=1))

    def agy(self, n, at, *, prompts=2, typed=True, parent="", reply=True):
        base = self.root / ".gemini/antigravity-cli"
        stamp = utc_iso(at)
        rows = [{"step_index": i, "source": "USER_EXPLICIT", "type": "USER_INPUT",
                 "status": "DONE", "created_at": stamp,
                 "content": f"<USER_REQUEST>{CANARY}</USER_REQUEST>"} for i in range(prompts)]
        if reply:
            rows.append({"step_index": prompts, "source": "MODEL", "type": "PLANNER_RESPONSE",
                         "status": "DONE", "created_at": stamp, "content": CANARY,
                         "thinking": CANARY})
        path = write(base / "brain" / sid(n) / ".system_generated/logs/transcript.jsonl", rows,
                     modified=at + timedelta(minutes=1))
        if typed:
            with (base / "history.jsonl").open("a") as history:
                history.write(json.dumps({"conversationId": sid(n), "display": CANARY,
                                          "timestamp": int(at.timestamp() * 1000),
                                          "workspace": f"/home/x/{CANARY}"}) + "\n")
        with sqlite3.connect(base / "conversation_summaries.db") as db:
            db.execute("CREATE TABLE IF NOT EXISTS conversation_summaries (conversation_id TEXT"
                       " PRIMARY KEY, title TEXT, preview TEXT, parent_conversation_id TEXT)")
            db.execute("INSERT OR REPLACE INTO conversation_summaries VALUES (?, ?, ?, ?)",
                       (sid(n), CANARY, CANARY, parent))
        db.close()
        return path


@pytest.fixture
def logs(tmp_path):
    return Logs(tmp_path / "logs")


def collect(logs, harnesses=ALL, **over):
    options = {"since": SINCE, "now": NOW, **over}
    return {r["session_id"]: r for r in
            session_records.collect(logs.root, harnesses, **options)}


AT = NOW - timedelta(hours=3)


# --- reading each harness --------------------------------------------------------------------

def test_reads_the_metadata_of_each_harness(logs):
    logs.claude(1, AT)
    logs.codex(2, AT + timedelta(minutes=1), prompts=3)
    logs.agy(3, AT + timedelta(minutes=2), prompts=1)

    found = collect(logs)

    assert found == {
        sid(1): {"session_id": sid(1), "harness": "claude", "origin": "delegated", "turns": 2,
                 "started_at": "2026-12-20T09:00:00Z"},
        sid(2): {"session_id": sid(2), "harness": "codex", "origin": "delegated", "turns": 3,
                 "started_at": "2026-12-20T09:01:00Z"},
        sid(3): {"session_id": sid(3), "harness": "agy", "origin": "delegated", "turns": 1,
                 "started_at": "2026-12-20T09:02:00Z"}}
    assert CANARY not in json.dumps(found)


def test_origin_is_left_out_where_the_log_cannot_tell(logs):
    """Headless runs serve delegations, planners, smoke checks and cron alike."""
    logs.claude(1, AT, entrypoint="sdk-cli", source="sdk")
    logs.codex(2, AT, originator="codex_exec", source="exec")
    logs.agy(3, AT, typed=False)
    logs.claude(4, AT, entrypoint=CANARY)
    logs.codex(5, AT, originator=CANARY, source=CANARY)

    found = collect(logs)

    assert len(found) == 5
    assert not any("origin" in record for record in found.values())


def test_no_session_is_ever_called_interactive(logs):
    """A terminal tool typing into the pane leaves the same marks as a person."""
    logs.claude(1, AT)
    logs.codex(2, AT)
    logs.agy(3, AT)
    assert {r["origin"] for r in collect(logs).values()} == {"delegated"}


def test_only_typed_prompts_are_turns(logs):
    stamp = utc_iso(AT)
    row = {"type": "user", "entrypoint": "cli", "timestamp": stamp,
           "message": {"role": "user", "content": CANARY}}
    logs.claude(1, AT, prompts=1, extra=[
        {**row, "toolUseResult": {"stdout": CANARY}},
        {**row, "isMeta": True, "origin": {"kind": "peer"}, "promptSource": "system"},
        {**row, "origin": {"kind": "task-notification"}, "promptSource": "system"},
        {**row, "isCompactSummary": True},
        {**row, "isSidechain": True, "promptSource": "typed", "origin": {"kind": "human"}},
        {**row, "promptSource": "queued", "origin": {"kind": "human"}}])
    assert collect(logs)[sid(1)]["turns"] == 2


def test_a_prompt_the_reader_does_not_recognise_leaves_turns_unknown(logs):
    logs.claude(1, AT, source="a-later-format")
    record = collect(logs)[sid(1)]
    assert "turns" not in record and "origin" not in record


def test_skips_what_is_not_a_finished_session_of_its_own(logs):
    before = datetime(2026, 12, 20, 7, 0, tzinfo=timezone.utc)
    logs.claude(1, AT)                                             # the only one that stays
    logs.claude(2, before)                                         # started before
    old = {"type": "user", "timestamp": utc_iso(before)}
    logs.claude(3, AT, extra=[old])                                # resumed from before
    logs.claude(4, NOW - timedelta(minutes=20))                    # still being written
    logs.claude(5, AT, reply=False)                                # opened, never answered
    logs.claude(6, AT, sidechain=True)
    logs.claude(7, AT, name=f"{sid(1)}/subagents/agent-a1.jsonl")
    logs.codex(8, AT, parent=sid(1))
    logs.agy(9, AT, typed=False, parent=sid(1))

    assert set(collect(logs)) == {sid(1)}


def test_reads_only_the_harnesses_asked_for(logs):
    logs.claude(1, AT)
    logs.codex(2, AT)
    logs.agy(3, AT)
    assert set(collect(logs, {"codex"})) == {sid(2)}


def test_unreadable_logs_are_passed_over(logs):
    logs.claude(1, AT)
    folder = logs.root / ".claude/projects/-home-x"
    write(folder / f"{sid(2)}.jsonl", [], modified=AT)
    (folder / f"{sid(3)}.jsonl").write_bytes(b"\xff\x00 not json\n[1]\n" + b"[" * 100_000)
    (folder / f"{sid(4)}.jsonl").mkdir()
    write(folder / f"{sid(5)}.jsonl",
          [{"type": "assistant", "timestamp": CANARY, "message": CANARY}], modified=AT)
    write(folder / f"{CANARY}.jsonl",
          [{"type": "assistant", "timestamp": utc_iso(AT)}], modified=AT)
    for path in folder.iterdir():
        os.utime(path, (AT.timestamp(), AT.timestamp()))
    logs.codex(6, AT).write_text('{"type": "session_meta", "payload": 7}\n')
    logs.agy(7, AT)
    (logs.root / ".gemini/antigravity-cli/conversation_summaries.db").write_bytes(b"broken")

    assert set(collect(logs)) == {sid(1), sid(7)}


def test_a_missing_root_holds_no_sessions(tmp_path):
    assert session_records.collect(tmp_path / "nowhere", ALL, since=SINCE, now=NOW) == []


@pytest.mark.parametrize("agy_running", [False, True])
def test_reading_leaves_the_log_folders_as_they_were(logs, agy_running):
    """agy keeps its summaries in WAL mode, where even a mode=ro reader creates files beside it."""
    logs.claude(1, AT)
    logs.codex(2, AT)
    logs.agy(3, AT)
    logs.agy(4, AT, typed=False)
    with closing(sqlite3.connect(
            logs.root / ".gemini/antigravity-cli/conversation_summaries.db")) as agy:
        agy.execute("PRAGMA journal_mode=WAL")
        agy.execute("UPDATE conversation_summaries SET parent_conversation_id = ?"
                    " WHERE conversation_id = ?", (sid(3), sid(4)))
        agy.commit()
        if not agy_running:
            agy.close()

        def tree():
            return {str(p): (p.stat().st_size, p.stat().st_mtime_ns)
                    for p in logs.root.rglob("*")}
        before = tree()
        found = collect(logs)
        assert tree() == before
    assert set(found) == {sid(1), sid(2), sid(3)}       # 4 is a subagent, seen in either state


def test_a_settled_session_is_not_read_again(logs):
    logs.claude(1, AT)
    logs.claude(2, AT)
    assert set(collect(logs, skip={sid(1)})) == {sid(2)}


# --- into the open trials --------------------------------------------------------------------

@pytest.fixture
def world(tmp_path, home):  # noqa: F811
    world = Trials(tmp_path, home)
    yield world
    world.registry.close()


def stored(registry):
    with registry.transaction() as conn:
        return "\n".join(conn.iterdump())


def open_pass(world, logs):
    world.clock.advance(hours=3)
    return session_records.collect_open(world.registry, logs.root, now=world.clock())


def test_records_every_eligible_session_once(world, logs, capsys):
    world.begin(sessions=4)
    started = world.clock()
    logs.claude(1, started)
    logs.codex(2, started + timedelta(minutes=5))
    logs.agy(3, started + timedelta(minutes=10))
    logs.claude(4, started - timedelta(hours=2))                        # before the trial
    logs.claude(5, started, entrypoint="sdk-cli", source="sdk")         # origin unknown
    (logs.root / ".claude/projects/-home-x").mkdir(parents=True)
    (logs.root / f".claude/projects/-home-x/{sid(6)}.jsonl").write_text(f"{CANARY}\n")

    first = open_pass(world, logs)[world.trial_id]
    second = open_pass(world, logs)[world.trial_id]

    assert (first.observed, first.unknown) == (3, 1)
    assert second == first
    assert world.checkins() == []

    logs.claude(7, world.clock())
    third = open_pass(world, logs)[world.trial_id]
    assert (third.observed, third.state) == (4, passive_trial.AWAITING)
    [card] = world.checkins()
    assert "4 of 4 comparable sessions" in card["text"]

    assert CANARY not in stored(world.registry)
    assert CANARY not in json.dumps(world.bot.api.sent)
    said = capsys.readouterr()
    assert CANARY not in said.out + said.err


def test_an_unknown_session_counts_once_it_can_be_read(world, logs):
    world.begin(sessions=3)
    at = world.clock()
    logs.claude(1, at, source="a-later-format")
    assert open_pass(world, logs)[world.trial_id].unknown == 1
    logs.claude(1, at)
    found = open_pass(world, logs)[world.trial_id]
    assert (found.observed, found.unknown) == (1, 0)


def test_no_open_trial_means_no_log_is_read(world, logs, monkeypatch):
    monkeypatch.setattr(session_records, "collect", lambda *a, **k: pytest.fail("read logs"))
    assert session_records.collect_open(world.registry, logs.root, now=world.clock()) == {}


def test_a_narrowed_skill_counts_only_the_harnesses_that_load_it(world, logs):
    plan = world.skill()
    assert session_records.covers(plan) == set(ALL)
    only_claude = proposal.revise_plan(plan, "only Claude Code", 1, home=world.home)
    assert session_records.covers(only_claude) == {"claude"}
    not_claude = proposal.revise_plan(plan, "not for Claude", 1, home=world.home)
    assert session_records.covers(not_claude) == {"codex", "agy"}
    assert session_records.covers(world.plugin()) == {"claude"}

    world.begin(plan=only_claude)
    at = world.clock()
    logs.claude(1, at)
    logs.codex(2, at)
    logs.agy(3, at)
    found = open_pass(world, logs)[world.trial_id]
    assert (found.observed, found.unknown) == (1, 0)


# --- the pass --------------------------------------------------------------------------------

def test_a_pass_collects_for_the_open_trial_and_asks(tmp_path, home, capsys):  # noqa: F811
    pilot = Pilot(tmp_path, home, backlog_until="2026-12-01T00:00:00Z")
    add_report(pilot.drive, "saved", report("saved", SAVED[:1]))
    assert pilot.run() == 0
    pilot.bot(("Approve", "part"))
    assert pilot.run() == 0
    [trial] = pilot.rows("SELECT target_sessions FROM trial")

    logs, at = Logs(home), pilot.clock() + timedelta(minutes=5)
    for n in range(1, trial["target_sessions"] + 1):
        logs.claude(n, at + timedelta(minutes=n))
    pilot.clock.advance(hours=3)
    assert pilot.run() == 0
    pilot.bot()

    assert pilot.rows("SELECT state FROM trial")[0]["state"] == passive_trial.AWAITING
    assert pilot.count("trial_session") == trial["target_sessions"]
    assert any(m["text"].startswith("ITV trial check-in") for m in pilot.api.sent)
    said = capsys.readouterr()
    with pilot.registry() as registry:
        kept = stored(registry)
    for place in (kept, json.dumps(pilot.api.sent), said.out, said.err,
                  json.dumps(pilot.cloud.outbound)):
        assert CANARY not in place
