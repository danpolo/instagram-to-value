"""Session-counted passive trials and the one Keep/Revert check-in (PLAN rev 7 § Trial window and
check-in; ADR 0001; AC-4, AC-7).

    build_consumer(..., callbacks={**approval.callbacks(), **passive_trial.callbacks()})
    trial_id = start_trial(registry, effect_key, baseline=...)   # after apply_change said "applied"
    record_smoke(registry, trial_id, passed, detail)             # required for short trials
    observe_session(registry, trial_id, session_metadata)        # once per finished session
    process(registry)                                            # restores and verifies

A trial ends at its approved count N of comparable real sessions, on a stop signal, or when Dan
decides early by hand: the start message has a "Check progress" button that shows the current count
with Keep and Revert. Nothing here reads a clock to end one, and silence stays pending.
A button tap or a stop only records a request; `process` does the effect through
`workflow_change.restore`, so it is safe to run again.

A session is described by local metadata:

    session_id   required
    harness      "claude" | "codex" | "agy"
    origin       "interactive" | "delegated" count; "subagent", "planner", "smoke", "test" and
                 "scheduled" do not
    started_at   ISO-8601 with offset; must be after the change was applied
    turns        number of prompts; 0 is not a real session
    metrics      {name: number}, optional
    notes, issues                     lists of text, optional
    startup_failure, breakage, scope_violation     stop signals, optional

It is comparable only if every one of harness, origin, started_at and turns says so. Missing or
unrecognised metadata is "unknown": it is reported, never counted. QuotaPulse is at most a coarse
sanity check for the operator; its numbers are never evidence here.
"""
import json
import math
import numbers
from dataclasses import dataclass
from pathlib import Path

from itv import workflow_change
from itv.change_plan import APPLY, ChangePlan
from itv.records import Lifecycle, canonical_json, digest, utc_iso
from itv.telegram_workflow import queue_message

PREFIX = "trial"
QUANTITATIVE_SESSIONS, LOW_RISK_SESSIONS = 12, 4
SMOKE_BELOW = 10        # a trial shorter than the quantitative range also needs a smoke check
HARNESSES = frozenset({"claude", "codex", "agy"})
_REAL = frozenset({"interactive", "delegated"})
_NOT_REAL = frozenset({"subagent", "planner", "smoke", "test", "scheduled"})
_STOP_SIGNALS = ("startup_failure", "breakage", "scope_violation")

OBSERVING, AWAITING = "observing", "awaiting_decision"
KEEP_REQUESTED, REVERT_REQUESTED, STOP_REQUESTED = ("keep_requested", "revert_requested",
                                                    "stop_requested")
KEPT, REVERTED, STOPPED, RECOVERY = "kept", "reverted", "stopped", "recovery_needed"
_CLOSED = frozenset({KEPT, REVERTED, STOPPED})
_STOPPABLE = (OBSERVING, AWAITING, KEEP_REQUESTED)
_REQUESTED = (KEEP_REQUESTED, REVERT_REQUESTED, STOP_REQUESTED)
LISTED = 8      # notes, issues and overlaps shown on a card


class TrialError(ValueError):
    pass


@dataclass(frozen=True)
class Observation:
    comparable: bool | None     # None: unknown
    reason: str = ""


@dataclass(frozen=True)
class Status:
    state: str
    target: int
    observed: int       # comparable sessions
    unknown: int
    decision: str | None


def default_sessions(*, quantitative):
    """N for a new plan: more for noisy quantitative claims, few for low-risk rules and skills."""
    return QUANTITATIVE_SESSIONS if quantitative else LOW_RISK_SESSIONS


# --- storage ---------------------------------------------------------------------------------

def _load(registry, trial_id):
    with registry.transaction() as conn:
        row = conn.execute(
            "SELECT t.*, a.effect_key, a.plan_id, a.plan_json FROM trial t"
            " JOIN approval a ON a.id = t.approval_id WHERE t.id = ?", (trial_id,)).fetchone()
    if not row:
        raise TrialError(f"no such trial: {trial_id}")
    trial = dict(row)
    trial["start"] = json.loads(trial.pop("baseline_json"))
    trial["result"] = json.loads(trial.pop("result_json"))
    trial["plan"] = ChangePlan.from_json(trial.pop("plan_json"))
    return trial


def _move(registry, trial, state, **result):
    """Change state only if it is still what `trial` was read with. Returns True if it did."""
    updated = {**trial["result"], **result}
    with registry.transaction() as conn:
        moved = conn.execute(
            "UPDATE trial SET state = ?, result_json = ? WHERE id = ? AND state = ?",
            (state, canonical_json(updated), trial["id"], trial["state"])).rowcount == 1
    if moved:
        trial["state"] = state
        trial["result"] = updated
    return moved


def _sessions(registry, trial_id):
    with registry.transaction() as conn:
        rows = conn.execute("SELECT observed_json FROM trial_session WHERE trial_id = ?"
                            " ORDER BY rowid", (trial_id,)).fetchall()
    return [json.loads(row["observed_json"]) for row in rows]


def status(registry, trial_id):
    trial = _load(registry, trial_id)
    found = [s["comparable"] for s in _sessions(registry, trial_id)]
    return Status(trial["state"], trial["target_sessions"], found.count(True), found.count(None),
                  trial["decision"])


# --- starting --------------------------------------------------------------------------------

def start_trial(registry, effect_key, *, baseline=None, stop_thresholds=None, now=None):
    """Start observing an applied change, once. Returns the trial id.

    N is the count in the approved plan. `baseline` is what was measured before the apply,
    {"sample": n, "metrics": {name: {"value": v, "better": "lower"|"higher"}}}, or None.
    `stop_thresholds` is {metric: highest acceptable value} and only ever triggers the restore.
    """
    record = workflow_change.trace(registry, effect_key)
    if not record or record.get("scope") != APPLY:
        raise TrialError(f"nothing was applied under {effect_key}")
    with registry.transaction() as conn:
        row = conn.execute("SELECT id FROM trial WHERE approval_id = ?",
                           (record["approval_id"],)).fetchone()
        if row:
            return row["id"]
        if record["state"] != workflow_change.APPLIED:
            raise TrialError(f"the change is {record['state']}, not applied")
        plan = ChangePlan.from_json(record["plan_json"])
        entity_id = conn.execute("SELECT entity_id FROM approval WHERE id = ?",
                                 (record["approval_id"],)).fetchone()["entity_id"]
        open_trials = conn.execute(
            "SELECT a.plan_id FROM trial t JOIN approval a ON a.id = t.approval_id"
            " WHERE t.state NOT IN (?, ?, ?)", tuple(sorted(_CLOSED))).fetchall()
        start = {"baseline": baseline, "stop_thresholds": stop_thresholds or {}}
        applied_at = _applied_at(record) or utc_iso(now)
        trial_id = conn.execute(
            "INSERT INTO trial (approval_id, entity_id, target_sessions, baseline_json,"
            " result_json, started_at) VALUES (?, ?, ?, ?, ?, ?)",
            (record["approval_id"], entity_id, plan.trial.sessions, canonical_json(start),
             canonical_json({"overlaps": [f"{r['plan_id']} was already on trial"
                                          for r in open_trials]}), applied_at)).lastrowid
        entity = registry.get_entity(entity_id)
        if entity["lifecycle"] != Lifecycle.ADOPTED:
            registry.set_lifecycle(entity_id, Lifecycle.TRIED, actor="itv:trial",
                                   reason=f"trial of {plan.plan_id} started", at=now)
        queue_message(
            registry, f"{PREFIX}:{trial_id}:started",
            f"Trial started: {_line(plan.title)}\n0 of {plan.trial.sessions} comparable sessions"
            " observed. You will be asked to Keep or Revert at that count, or check and decide"
            " earlier.",
            _buttons({"id": trial_id, "effect_key": effect_key}, ("Check progress", "progress")))
    return trial_id


def _applied_at(record):
    return next((at for at, state in record.get("history", ())
                 if state == workflow_change.APPLIED), None)


def note_overlap(registry, trial_id, text):
    """Something else changed during the trial (an upgrade, a manual edit)."""
    with registry.transaction():
        trial = _load(registry, trial_id)
        if text not in trial["result"]["overlaps"]:
            trial["result"]["overlaps"].append(text)
            _move(registry, trial, trial["state"])


def record_smoke(registry, trial_id, passed, detail=""):
    """The smoke verification of a low-risk change. A failure is a breakage: it stops the trial."""
    with registry.transaction():
        trial = _load(registry, trial_id)
        if trial["state"] not in _STOPPABLE:
            return
        smoke = {"passed": bool(passed), "detail": str(detail)}
        if not passed:
            _move(registry, trial, STOP_REQUESTED, smoke=smoke,
                  stop_reason=f"the smoke check failed: {_line(detail)}")
            return
        _move(registry, trial, trial["state"], smoke=smoke)
        _check_in_if_due(registry, trial)


# --- observing -------------------------------------------------------------------------------

def covers(plan):
    """The harnesses that load this change, as far as the plan itself says.

    A skill lists the manifests of the harnesses it loads in, so one limited by a note lists fewer.
    """
    if plan.kind == "skill":
        listed = {c.path.partition("/config/active-skills/")[2].removesuffix(".txt")
                  for c in plan.changes} - {""}
        if listed:
            if "agents" in listed:              # ~/.agents is read by Codex and agy
                listed |= {"codex", "agy"}
            return listed & HARNESSES
    if plan.kind == "plugin":
        return {"claude"}
    if plan.kind == "global_rule":
        parts = [c.path.partition("/global-rules/")[2] for c in plan.changes]
        if parts and all(p.startswith("agents/") for p in parts):
            return {Path(p).stem for p in parts}
    return set(HARNESSES)


def _started(meta):
    try:
        return utc_iso(str(meta["started_at"]))
    except (KeyError, ValueError):
        return None


def classify(meta, *, harnesses, applied_at):
    """Is this a comparable real session? True, False, or None for unknown."""
    harness, origin = meta.get("harness"), meta.get("origin")
    turns, started = meta.get("turns"), _started(meta)
    known_turns = type(turns) is int and turns >= 0
    checks = (
        (harness in harnesses if harness in HARNESSES else None, "harness"),
        (True if origin in _REAL else False if origin in _NOT_REAL else None, "origin"),
        (started > applied_at if started else None, "start time"),
        (turns > 0 if known_turns else None, "turns"),
    )
    for wanted, verdict in ((False, False), (None, None)):
        failed = [name for found, name in checks if found is wanted]
        if failed:
            word = "not comparable" if verdict is False else "unknown"
            return Observation(verdict, f"{word}: {', '.join(failed)}")
    return Observation(True)


def _number(value):
    return isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(value)


def _stop_reason(trial, meta, comparable):
    for name in _STOP_SIGNALS:
        if meta.get(name):
            said = meta[name] if isinstance(meta[name], str) else ""
            return f"{name.replace('_', ' ')}{f': {_line(said)}' if said else ''}"
    if comparable:
        metrics = meta.get("metrics") or {}
        for name, limit in trial["start"]["stop_thresholds"].items():
            if _number(metrics.get(name)) and metrics[name] > limit:
                return f"{name} was {_amount(metrics[name])}, over the limit {_amount(limit)}"
    return ""


def observe_session(registry, trial_id, meta):
    """Record one session. A repeated session_id counts once, unless it was unknown before."""
    session_id = meta.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise TrialError("a session needs a session_id")
    with registry.transaction() as conn:
        trial = _load(registry, trial_id)
        harnesses = covers(trial["plan"])
        found = classify(meta, harnesses=harnesses, applied_at=trial["started_at"])
        started = _started(meta)
        if trial["state"] not in _STOPPABLE or (started and started <= trial["started_at"]):
            return found
        wrong_harness = meta.get("harness") in HARNESSES and meta.get("harness") not in harnesses
        stop = "" if wrong_harness else _stop_reason(trial, meta, found.comparable)
        # After N the evidence is closed; only a stop signal still matters. An early Keep that is
        # not checked yet may be refused, so its trial still records sessions.
        if trial["state"] == OBSERVING or (trial["state"] == KEEP_REQUESTED
                                           and trial["result"].get("early")):
            old = conn.execute("SELECT observed_json FROM trial_session WHERE trial_id = ?"
                               " AND session_id = ?", (trial_id, session_id)).fetchone()
            if not old or json.loads(old["observed_json"])["comparable"] is None:
                kept = {"comparable": found.comparable, "reason": found.reason,
                        "metrics": {k: v for k, v in (meta.get("metrics") or {}).items()
                                    if _number(v)},
                        "notes": [str(n) for n in meta.get("notes") or ()],
                        "issues": ([] if wrong_harness
                                   else [str(n) for n in meta.get("issues") or ()])}
                conn.execute(
                    "INSERT OR REPLACE INTO trial_session (trial_id, session_id, observed_json,"
                    " observed_at) VALUES (?, ?, ?, ?)",
                    (trial_id, session_id, canonical_json(kept), started or utc_iso()))
        if stop:
            _move(registry, trial, STOP_REQUESTED, stop_reason=stop)
        else:
            _check_in_if_due(registry, trial)
    return found


# --- the check-in ----------------------------------------------------------------------------

def _line(text, limit=200):
    """Outside text on one short line, so it cannot pose as part of the card."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _amount(value):
    return str(int(value)) if value == int(value) else f"{value:.2f}"


def _listed(title, items):
    if not items:
        return []
    more = [f"- and {len(items) - LISTED} more"] if len(items) > LISTED else []
    return [f"{title}:", *(f"- {_line(item)}" for item in items[:LISTED]), *more]


def _evidence(baseline, counted):
    """Numbers side by side. An improvement is named only with a baseline, its sample and a
    better observed result."""
    names = dict.fromkeys(name for s in counted for name in s["metrics"])
    had = (baseline if baseline and type(baseline.get("sample")) is int and baseline["sample"] > 0
           else None)
    before = had["metrics"] if had else {}
    lines = [] if had else ["No baseline recorded, so no numeric gain is claimed."]
    for name in dict.fromkeys((*before, *names)):
        values = [s["metrics"][name] for s in counted if name in s["metrics"]]
        seen = (f"observed {_amount(sum(values) / len(values))} (sample {len(values)})"
                if values else "not observed")
        old = before.get(name)
        if not isinstance(old, dict) or not _number(old.get("value")):
            lines.append(f"- {_line(name)}: {seen}")
            continue
        line = f"- {_line(name)}: baseline {_amount(old['value'])} (sample {had['sample']}), {seen}"
        if values:
            gain = old["value"] - sum(values) / len(values)
            if old.get("better") == "higher":
                gain = -gain
            if old.get("better") in ("lower", "higher"):
                line += f"; improved by {_amount(gain)}" if gain > 0 else "; no gain shown"
        lines.append(line)
    return lines


def _later_changes(registry, trial):
    """Other changes ITV applied while this trial was running."""
    with registry.transaction() as conn:
        rows = conn.execute("SELECT plan_id, effect_key FROM approval WHERE scope = ?"
                            " AND decision = 'approved' AND effect_key != ?",
                            (APPLY, trial["effect_key"])).fetchall()
    found = []
    for row in rows:
        record = workflow_change.trace(registry, row["effect_key"])
        applied = record and _applied_at(record)
        if applied and applied >= trial["started_at"]:
            found.append(f"{row['plan_id']} was applied during this trial")
    return found


def _buttons(trial, *choices):
    data = f"{PREFIX}:{trial['id']}:{digest(trial['effect_key'])[:8]}"
    return [[(label, f"{data}:{action}") for label, action in choices]]


_DECIDE = (("Keep", "keep"), ("Revert", "revert"))


def _card(registry, trial, *, early=False):
    """The Keep/Revert card: at the session count, or `early` when Dan asks before it."""
    plan = trial["plan"]
    sessions = _sessions(registry, trial["id"])
    counted = [s for s in sessions if s["comparable"]]
    unknown = sum(s["comparable"] is None for s in sessions)
    other = sum(s["comparable"] is False for s in sessions)
    smoke = trial["result"].get("smoke")
    overlaps = [*trial["result"]["overlaps"], *_later_changes(registry, trial)]
    heading = "progress (early check-in)" if early else "check-in"
    no_smoke = ("not recorded yet" if trial["target_sessions"] < SMOKE_BELOW else "not required")
    lines = [f"ITV trial {heading}: {_line(plan.title)}",
             f"{len(counted)} of {trial['target_sessions']} comparable sessions observed;"
             f" {other} {'was' if other == 1 else 'were'} not comparable and {unknown} could not"
             " be classified.",
             f"Smoke check: passed ({_line(smoke['detail'])})" if smoke else
             f"Smoke check: {no_smoke}",
             "", "Evidence:", *_evidence(trial["start"]["baseline"], counted),
             *_listed("Judged by", list(plan.trial.criteria)),
             *_listed("Overlapping changes", list(dict.fromkeys(overlaps))),
             "", "Revert restores:", *(f"- {_line(step)}" for step in plan.rollback),
             *(f"  $ {_line(' '.join(argv))}" for argv in plan.rollback_commands),
             "", *_listed("Observed", [n for s in counted for n in s["notes"]]),
             *(_listed("Issues", [n for s in sessions for n in s["issues"]])
               or ["Issues: none reported"]),
             ("Without an answer the trial keeps counting sessions; nothing is adopted." if early
              else "Without an answer the trial stays pending; nothing is adopted.")]
    return "\n".join(lines)


def _check_in_if_due(registry, trial):
    if trial["state"] != OBSERVING:
        return
    counted = sum(bool(s["comparable"]) for s in _sessions(registry, trial["id"]))
    target = trial["target_sessions"]
    if counted < target or (target < SMOKE_BELOW and not trial["result"].get("smoke")):
        return
    if _move(registry, trial, AWAITING):
        queue_message(registry, f"{PREFIX}:{trial['id']}:checkin", _card(registry, trial),
                      _buttons(trial, *_DECIDE))


# --- Dan's answers ---------------------------------------------------------------------------

def _on_tap(rest, ctx):
    trial_id, _, rest = rest.partition(":")
    token, _, action = rest.partition(":")
    try:
        trial = _load(ctx.registry, int(trial_id))
    except ValueError:
        trial = None
    if not trial or token != digest(trial["effect_key"])[:8]:
        return "Unknown trial. Nothing changed."
    if action == "progress" and trial["state"] in (OBSERVING, AWAITING):
        ctx.send(f"{PREFIX}:{trial['id']}:progress:{ctx.update_id}",
                 _card(ctx.registry, trial, early=trial["state"] == OBSERVING),
                 _buttons(trial, *_DECIDE))
        return "Sending the current count"
    if action in ("keep", "revert") and trial["state"] in (OBSERVING, AWAITING):
        state, decision = (KEEP_REQUESTED, "keep") if action == "keep" else (REVERT_REQUESTED,
                                                                            "revert")
        with ctx.registry.transaction() as conn:
            if not _move(ctx.registry, trial, state, early=trial["state"] == OBSERVING):
                return f"This trial is {trial['state'].replace('_', ' ')}. Nothing changed."
            conn.execute("UPDATE trial SET decision = ?, decided_by = ?, decided_at = ?"
                         " WHERE id = ?", (decision, f"telegram:{ctx.user_id}", utc_iso(ctx.now),
                                           trial["id"]))
        return "Checking the change" if decision == "keep" else "Restoring"
    if action == "retry" and trial["state"] == RECOVERY:
        _move(ctx.registry, trial,
              REVERT_REQUESTED if trial["decision"] == "revert" else STOP_REQUESTED)
        return "Trying the restore again"
    return f"This trial is {trial['state'].replace('_', ' ')}. Nothing changed."


def callbacks():
    """For `build_consumer(..., callbacks=...)` or `itv_bot.main(callbacks=...)`."""
    return {PREFIX: _on_tap}


# --- the effects -----------------------------------------------------------------------------

def _still_applied(plan, home):
    """Is the approved change still what is there? Read-only."""
    try:
        home_resolved = home.resolve()
        for c in plan.changes:
            rel = c.path.removeprefix("~/")
            target = home / rel
            if target.is_symlink() or target.resolve() != home_resolved / rel:
                return False
            if target.read_bytes() != c.after.encode("utf-8"):
                return False
        if plan.kind == "plugin":
            ref = next((c[3] for c in plan.commands
                        if len(c) >= 4 and c[:3] == ("claude", "plugin", "install")), None)
            if not ref:
                return False
            path = home / ".claude/plugins/installed_plugins.json"
            plugins = json.loads(path.read_text(encoding="utf-8")).get("plugins")
            return isinstance(plugins, dict) and ref in plugins
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _move_and_say(registry, trial, state, what, text, buttons=()):
    """Transition `trial` to `state` and queue one notice only if the transition succeeded."""
    count = trial["result"].get("notices", 0) + 1
    if not _move(registry, trial, state, notices=count):
        return False
    queue_message(registry, f"{PREFIX}:{trial['id']}:{what}:{count}", text, buttons)
    return True


def _keep(registry, trial, home, now):
    plan = trial["plan"]
    with registry.transaction() as conn:
        if _still_applied(plan, home):
            if not _move_and_say(registry, trial, KEPT, "kept",
                                 f"Kept {_line(plan.title)}. Recorded as Adopted."):
                return None
            registry.set_lifecycle(trial["entity_id"], Lifecycle.ADOPTED,
                                   actor=trial["decided_by"],
                                   reason=f"Dan kept {plan.plan_id} after its trial", at=now)
        else:
            # An early Keep that cannot be recorded goes on counting toward N.
            back = OBSERVING if trial["result"].get("early") else AWAITING
            if not _move_and_say(
                    registry, trial, back, "gone",
                    f"{_line(plan.title)}\nKeep not recorded: the applied change is no longer in"
                    " place as approved. Revert, or put it back and tap Keep.",
                    _buttons(trial, *_DECIDE)):
                return None
            conn.execute("UPDATE trial SET decision = NULL, decided_by = NULL, decided_at = NULL"
                         " WHERE id = ?", (trial["id"],))
            trial["decision"] = trial["decided_by"] = trial["decided_at"] = None
            _check_in_if_due(registry, trial)
    return trial["state"]


def _undo(registry, trial, home, run, backup_root, now):
    plan, stopping = trial["plan"], trial["state"] == STOP_REQUESTED
    reason = trial["result"].get("stop_reason") if stopping else "Dan chose Revert"
    outcome = workflow_change.restore(registry, trial["effect_key"], reason=reason, home=home,
                                      run=run, backup_root=backup_root, now=now)
    if outcome.state == workflow_change.BUSY:
        return None
    with registry.transaction():
        if outcome.state != workflow_change.RESTORED:
            if not _move_and_say(
                    registry, trial, RECOVERY, "recovery",
                    f"{_line(plan.title)}: the restore is not verified.\n{outcome.reason}",
                    _buttons(trial, ("Retry restore", "retry"))):
                return None
        elif stopping:
            if not _move_and_say(
                    registry, trial, STOPPED, "stopped",
                    f"Trial stopped: {_line(plan.title)}\n{_line(reason)}\nRestored and verified."):
                return None
        else:
            if not _move_and_say(
                    registry, trial, REVERTED, "reverted",
                    f"Reverted {_line(plan.title)}. Restored, verified and recorded as Rejected."):
                return None
            registry.set_lifecycle(trial["entity_id"], Lifecycle.REJECTED,
                                   actor=trial["decided_by"],
                                   reason=f"Dan reverted {plan.plan_id} after its trial", at=now)
    return trial["state"]


def process(registry, *, home=None, run=None, backup_root=None, now=None):
    """Carry out every recorded Keep, Revert and stop. Returns {trial id: new state}.

    Safe to run again after a crash: a finished restore does nothing when repeated.
    """
    home = Path.home() if home is None else Path(home)
    with registry.transaction() as conn:
        ids = [row["id"] for row in conn.execute(
            "SELECT id FROM trial WHERE state IN (?, ?, ?) ORDER BY id", _REQUESTED)]
    done = {}
    for trial_id in ids:
        trial = _load(registry, trial_id)
        if trial["state"] == KEEP_REQUESTED:
            state = _keep(registry, trial, home, now)
        else:
            state = _undo(registry, trial, home, run, backup_root, now)
        if state:
            done[trial_id] = state
    return done
