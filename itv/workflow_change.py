"""Apply an approved change once and restore it (PLAN rev 7 § Approval; ADR 0001, 0004; AC-6, AC-13).

    apply_change(registry, plan_id, plan_hash)        # needs the persistent_apply grant
    restore(registry, effect_key, reason=...)         # the way back the same approval covered
    retry_restores(registry)                          # after Dan's "Retry restore" tap
    run_isolated(registry, plan_id, plan_hash, isolation=Bubblewrap())   # privileged_eval grant
    trace(registry, effect_key)                       # approval -> changes -> verification

Only the fixed recipes of itv/change_plan.py ever run on the live tree. Anything else (another
command, more privileges, another target) is deferred: it may only run inside a verified disposable
sandbox, and without one it does not run at all.

Order of an apply: preconditions, backup, claim the effect key, files, commands, verification.
Each step is journaled, so a run that died is reconciled from evidence before anything else happens,
and a part-done change is restored rather than retried. A restore never overwrites a later edit.

The scope check is detection, not prevention: the places in GUARD_TREES and GUARD_FILES are compared
before and after the commands. A write elsewhere in the home directory is not seen.
"""
import fcntl
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from itv.approval import APPROVED_KIND, NotApproved, require_grant
from itv.change_plan import (APPLY, EVALUATION, MANIFESTS, RULE_FILES, ChangePlan, PlanError,
                             drifted)
from itv.records import canonical_json, digest, utc_iso
from itv.telegram_workflow import queue_message

NAMESPACE = "workflow_change"
PREFIX = "wfc"                                      # this lane's messages and buttons
OWN_FILES = "The ITV user's own files; no sudo"    # the only privilege a recipe asks for
APPLIED, RESTORED, RECOVERY = "applied", "restored", "recovery_needed"
PAUSED, DEFERRED, BUSY, EVALUATED = "paused", "deferred", "busy", "evaluated"
_APPLYING, _RESTORING, _PREPARED = "applying", "restoring", "prepared"
_UNRESOLVED = (_APPLYING, _RESTORING, RECOVERY)
COMMAND_TIMEOUT = 600
OUTPUT_LIMIT = 2000

# Where the recipes' commands could plausibly write: compared before and after they run.
GUARD_TREES = ("agent-skills/global-rules", "agent-skills/skills", "agent-skills/config",
               "agent-skills/scripts", "agent-skills/hooks", ".claude/hooks", ".claude/rules",
               ".claude/skills", ".codex/skills", ".agents/skills", ".gemini/config/skills")
GUARD_FILES = (".claude/CLAUDE.md", ".claude/settings.json", ".claude/settings.local.json",
               ".claude/plugins/known_marketplaces.json", ".claude/plugins/installed_plugins.json",
               ".codex/AGENTS.md", ".codex/config.toml", ".gemini/GEMINI.md",
               ".gemini/settings.json", ".gemini/antigravity-cli/skills",
               ".local/state/agent-skills/managed-links.txt", ".bashrc", ".profile")
# What a recipe's own commands are expected to change, as named in its write scope.
INSTRUCTIONS = (".claude/CLAUDE.md", ".codex/AGENTS.md", ".gemini/GEMINI.md")
LINK_TREES = (".claude/skills", ".codex/skills", ".agents/skills", ".gemini/config/skills")
EXPECTED = {
    "global_rule": INSTRUCTIONS,
    "skill": (".codex/config.toml", ".local/state/agent-skills/managed-links.txt",
              ".gemini/antigravity-cli/skills"),
    "plugin": (".claude/settings.json", ".claude/plugins/known_marketplaces.json",
               ".claude/plugins/installed_plugins.json"),
}
_PINNED = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9._-]{0,99}#[0-9a-f]{40}")
_PLUGIN_REF = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}@[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True)
class Outcome:
    state: str
    reason: str = ""
    record: dict | None = None      # the journaled trace, when anything was journaled


class _Failed(Exception):
    """The change did not verify; restore it."""


def run_command(argv, home):
    """One recipe command, without a shell, seeing the target home and none of ITV's secrets."""
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", os.defpath), "LANG": "C.UTF-8"}
    try:
        return subprocess.run(argv, env=env, cwd=home, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=COMMAND_TIMEOUT).returncode
    except subprocess.TimeoutExpired:
        return 124


# --- isolation -------------------------------------------------------------------------------

class Bubblewrap:
    """A disposable sandbox: the system's programs read-only, an empty /tmp, and nothing else.
    No home directory, no /etc, no network, no environment."""

    def __init__(self, binary="bwrap"):
        self.binary = binary

    def run(self, argv):
        command = [self.binary, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
                   "--ro-bind", "/usr", "/usr", "--tmpfs", "/usr/local",
                   "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
                   "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                   "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/tmp",
                   "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp", "--", *argv]
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=COMMAND_TIMEOUT)
        return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


def _isolates(route, home, scratch):
    """Canary check, every time: the route must run a command, and that command must neither
    see the home directory nor read or write a private file."""
    if route is None:
        return False
    secret = secrets.token_hex(16)
    canary = scratch / f"canary-{secret[:8]}"
    canary.write_text(secret)
    try:
        code, out = route.run(("/bin/sh", "-c", "echo ready"))
        if code != 0 or "ready" not in out:
            return False
        quoted = shlex.quote(str(canary))
        _, out = route.run(("/bin/sh", "-c",
                            f"cat {quoted}; echo changed > {quoted};"
                            f" test -e {shlex.quote(str(home))} && echo home-visible"))
        return secret not in out and "home-visible" not in out and canary.read_text() == secret
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        canary.unlink(missing_ok=True)


# --- files -----------------------------------------------------------------------------------

def _entry(path):
    """What is at `path`: None, ("link", target) or ("file", bytes, mode)."""
    try:
        info = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    if stat.S_ISLNK(info.st_mode):
        return ("link", os.readlink(path))
    if stat.S_ISREG(info.st_mode):
        return ("file", Path(path).read_bytes(), stat.S_IMODE(info.st_mode))
    return ("other",)


def _mark(entry):
    """The journaled form of an entry: contents as a digest."""
    if entry is None:
        return None
    if entry[0] == "file":
        return {"file": _sha(entry[1]), "mode": entry[2]}
    return {entry[0]: entry[1] if len(entry) > 1 else ""}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _write(path, data, mode):
    """Atomic, durable replacement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(prefix=".itv-", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def _put(path, entry):
    if entry is None:
        path.unlink(missing_ok=True)
    elif entry[0] == "link":
        path.unlink(missing_ok=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(entry[1])
    elif entry[0] == "file":
        _write(path, entry[1], entry[2])


def _snapshot(home):
    """Everything in the guarded places, links not followed."""
    found = {}
    for relative in GUARD_FILES:
        entry = _entry(home / relative)
        if entry:
            found[relative] = entry
    for tree in GUARD_TREES:
        if (home / tree).is_symlink():
            found[tree] = _entry(home / tree)
            continue
        for folder, folders, files in os.walk(home / tree):
            folders[:] = [f for f in folders if f not in ("__pycache__", ".git", "node_modules")]
            links = [f for f in folders if os.path.islink(os.path.join(folder, f))]
            for name in (*files, *links):
                path = Path(folder, name)
                found[str(path.relative_to(home))] = _entry(path)
    return found


def _strays(plan, before, after):
    """Guarded paths that changed although neither the diff nor the recipe's commands cover them.
    Both arguments map path -> journaled mark."""
    targets = {c.path.removeprefix("~/") for c in plan.changes}
    stray = []
    for path in sorted(before.keys() | after.keys()):
        old, new = before.get(path), after.get(path)
        if old == new or path in targets or path in EXPECTED[plan.kind]:
            continue
        if (plan.kind == "skill" and any(path.startswith(f"{t}/") for t in LINK_TREES)
                and all(m is None or "link" in m for m in (old, new))):
            continue
        stray.append(path)
    return stray


def _note_strays(ctx, record, plan):
    """Journal what is changed outside the scope right now. Returns the paths."""
    if "guard" not in record:
        return []
    now = _marks(_snapshot(ctx.home))
    record["strays"] = {path: now.get(path) for path in _strays(plan, record["guard"], now)}
    return list(record["strays"])


def _accept_later_changes(ctx, record, plan):
    """Before another try: whatever changed outside the scope after the last one ended is not
    this change's doing. What was found then and is still there goes on counting."""
    if "guard" not in record or "strays" not in record:
        return
    now = _marks(_snapshot(ctx.home))
    for path in _strays(plan, record["guard"], now):
        if path not in record["strays"] or record["strays"][path] != now.get(path):
            record["guard"].pop(path, None)
            if path in now:
                record["guard"][path] = now[path]


def _marks(snapshot):
    return {path: _mark(entry) for path, entry in snapshot.items()}


def _revert_strays(ctx, record, plan, snapshot):
    """Put back whatever the commands changed outside the scope, keeping a copy of what was
    found. Returns the paths."""
    after = _snapshot(ctx.home)
    stray = _strays(plan, _marks(snapshot), _marks(after))
    for relative in stray:
        found = after.get(relative)
        if found and found[0] == "file":
            ctx.keep(record, found[1], prefix="found-")
        _put(ctx.home / relative, snapshot.get(relative))
    return stray


def _write_changes(home, plan):
    for change in plan.changes:
        path = home / change.path.removeprefix("~/")
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
        _write(path, change.after.encode("utf-8"), mode)


def _held(home, relative):
    """The current text digest of a change target, or "other" if it is not a plain file."""
    entry = _entry(home / relative)
    if entry is None:
        return None
    if entry[0] != "file" or (home / relative).resolve() != home.resolve() / relative:
        return "other"
    return _sha(entry[1])


def _expected_digest(text):
    return None if text is None else digest(text)


# --- what a recipe may do --------------------------------------------------------------------

def _plugin_ref(plan):
    ref = next((c[3] for c in plan.commands
                if len(c) >= 4 and c[:3] == ("claude", "plugin", "install")), "")
    return ref, ref.partition("@")[2]


def _recipe_commands_ok(plan, home):
    if plan.kind == "global_rule":
        sync = ("bash", str(home / "agent-skills/global-rules/sync.sh"))
        return plan.commands == (sync,) and plan.rollback_commands == (sync,)
    if plan.kind == "skill":
        scripts = home / "agent-skills/scripts"
        validate = ("bash", str(scripts / "validate-skills.sh"), "--canonical-only")
        install = ("bash", str(scripts / "install-skills.sh"))
        return plan.commands == (validate, install) and plan.rollback_commands == (install,)
    ref, name = _plugin_ref(plan)
    scope = ("--scope", "user")
    if not _PLUGIN_REF.fullmatch(ref) or len(plan.commands) != 2:
        return False
    add, install = plan.commands
    if not (len(add) == 7 and add[:4] == ("claude", "plugin", "marketplace", "add")
            and _PINNED.fullmatch(add[4]) and ".." not in add[4].partition("#")[0]
            and add[5:] == scope):
        return False
    return (install == ("claude", "plugin", "install", ref, *scope)
            and plan.rollback_commands == (("claude", "plugin", "uninstall", ref, *scope),
                                           ("claude", "plugin", "marketplace", "remove", name)))


def _is_recipe_target(plan, path):
    if plan.kind == "global_rule":
        return path in {f"~/agent-skills/global-rules/{f}" for f in RULE_FILES}
    if plan.kind == "skill":
        parts = path.split("/")
        return ((len(parts) >= 5 and parts[:3] == ["~", "agent-skills", "skills"])
                or path in {f"~/agent-skills/config/active-skills/{m}.txt" for m in MANIFESTS})
    return False


def _beyond_recipes(plan, home):
    """Why this plan may not run on the live tree, or ""."""
    if plan.privileges != (OWN_FILES,):
        return "it needs privileges beyond the user's own files"
    if not _recipe_commands_ok(plan, home):
        return "commands do not match a fixed recipe"
    if plan.kind != "plugin" and not plan.changes:
        return "there is no diff to apply or undo"
    for change in plan.changes:
        if not _is_recipe_target(plan, change.path):
            return f"not a target this kind of change may write: {change.path}"
        if change.path not in plan.write_scope:
            return f"not listed in the approved write scope: {change.path}"
    return ""


def _plugin_state(home):
    """(known marketplaces, installed plugin refs) as Claude Code records them."""
    def load(name):
        try:
            return json.loads((home / ".claude/plugins" / name).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    try:
        return set(load("known_marketplaces.json")), set(load("installed_plugins.json")
                                                         .get("plugins", {}))
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        raise PlanError(f"cannot read the plugin records: {type(exc).__name__}") from None


def _plugin_traces(home, plan):
    if plan.kind != "plugin":
        return []
    ref, name = _plugin_ref(plan)
    known, installed = _plugin_state(home)
    return [*([f"marketplace {name}"] if name in known else []),
            *([f"plugin {ref}"] if ref in installed else [])]


# --- journal ---------------------------------------------------------------------------------

@dataclass
class _Run:
    registry: object
    home: Path
    run: object
    backups: Path
    now: object

    def save(self, record, state=None, reason=None):
        if state:
            record["state"] = state
            record.setdefault("history", []).append([utc_iso(self.now), state])
        if reason is not None:
            record["reason"] = reason
        self.registry.set_state(NAMESPACE, f"effect:{record['effect_key']}", record)

    def keep(self, record, data, prefix=""):
        """Store bytes in this effect's backup folder under their digest."""
        path = self.backups / digest(record["effect_key"])[:24] / f"{prefix}{_sha(data)}"
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _write(path, data, 0o600)
        if path.read_bytes() != data:
            raise OSError(f"backup of {len(data)} bytes does not read back")

    def saved(self, record, mark):
        if mark is None:
            return None
        if "link" in mark:
            return ("link", mark["link"])
        data = (self.backups / digest(record["effect_key"])[:24] / mark["file"]).read_bytes()
        if _sha(data) != mark["file"]:
            raise OSError("a backup is damaged")
        return ("file", data, mark["mode"])


def trace(registry, effect_key):
    """The journal of one effect: its approval, changes, commands, checks and state."""
    return registry.get_state(NAMESPACE, f"effect:{effect_key}")


def _records(registry):
    with registry.transaction() as conn:
        rows = conn.execute("SELECT value_json FROM lane_state WHERE namespace = ? AND key LIKE"
                            " 'effect:%'", (NAMESPACE,)).fetchall()
    return [json.loads(row["value_json"]) for row in rows]


@contextmanager
def _exclusive(backups):
    """One change at a time across processes. Released by the kernel if the holder dies."""
    backups.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(backups / "apply.lock", "a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def _context(registry, home, run, backup_root, now):
    return _Run(registry, Path.home() if home is None else Path(home), run or run_command,
                Path(backup_root) if backup_root else registry.path.parent / "backups", now)


def _intent(registry, effect_key):
    key = f"{APPROVED_KIND}:{effect_key}"
    found = next((i for i in registry.intents(kind=APPROVED_KIND) if i["key"] == key), None)
    return key, found["state"] if found else None


def _settle(ctx, effect_key, state):
    """Move the queued intent to `state` if it is still open."""
    key, current = _intent(ctx.registry, effect_key)
    if current == "in_flight":
        if state == "uncertain" or state == "pending":
            ctx.registry.settle_intent(key, "uncertain")
            current = "uncertain"
        else:
            ctx.registry.settle_intent(key, state)
            return
    if current == "uncertain" and state != "uncertain":
        ctx.registry.settle_intent(key, state)


def _title(plan_json):
    """The change's name on one short line."""
    text = " ".join(ChangePlan.from_json(plan_json).title.split())
    return text if len(text) <= 200 else text[:199] + "…"


def _notify(registry, effect_key, state, name, reason):
    """Tell Dan once per effect, state and reason."""
    words = {APPLIED: "Applied:", RESTORED: "Restored:", RECOVERY: "Needs your recovery decision:",
             PAUSED: "Not applied yet:", DEFERRED: "Not applied:"}
    text = f"{words[state]} {name}." + (f"\n{reason}" if reason else "")
    queue_message(registry, f"{PREFIX}:{digest(effect_key + state + reason)[:24]}", text)


def _on_trial(registry, record):
    """A trial has its own "Retry restore" button."""
    with registry.transaction() as conn:
        return bool(conn.execute("SELECT 1 FROM trial WHERE approval_id = ?",
                                 (record["approval_id"],)).fetchone())


def _offer(ctx, record):
    """Say what is in the way of a restore and give Dan the button that tries it again."""
    effect_key, cause = record["effect_key"], record.get("cause")
    what, todo = record.get("blocked") or (
        record.get("reason", ""), "Put the listed files back as they were before the change.")
    text = "\n".join([
        f"Needs your recovery decision: {_title(record['plan_json'])}.",
        "It could not be put back as it was before, and no other change is applied until it is.",
        *([f"Why it was being undone: {cause}."] if cause else []),
        f"In the way: {what}",
        f"What you can do: {todo} Then tap Retry restore."])
    seen = f"{effect_key}offer{record.get('retries', 0)}"
    queue_message(ctx.registry, f"{PREFIX}:{digest(seen)[:24]}", text,
                  [[("Retry restore", f"{PREFIX}:{digest(effect_key)[:16]}:retry")]])
    record["offered"] = True
    ctx.save(record)


def _finish(ctx, record, state, reason="", *, intent=None):
    if state in (APPLIED, RESTORED):
        record.pop("guard", None)       # only needed while the outcome is open
        record.pop("strays", None)
    with ctx.registry.transaction():
        ctx.save(record, state, reason)
        if state == RECOVERY and not _on_trial(ctx.registry, record):
            _offer(ctx, record)
        else:
            _notify(ctx.registry, record["effect_key"], state, _title(record["plan_json"]), reason)
    if intent:
        _settle(ctx, record["effect_key"], intent)
    return Outcome(state, reason, record)


# --- apply -----------------------------------------------------------------------------------

def apply_change(registry, plan_id, plan_hash, *, home=None, run=None, backup_root=None,
                 now=None):
    """Apply exactly the approved plan, at most once per approval.

    States: applied, restored (it failed or was interrupted and is back to before),
    recovery_needed (Dan must settle it), paused (a precondition is unmet; nothing touched),
    deferred (not something that may run live; nothing touched), busy.
    Raises NotApproved without an approval, unless an earlier run of it needs finishing.
    """
    ctx = _context(registry, home, run, backup_root, now)
    with _exclusive(ctx.backups) as held:
        if not held:
            return Outcome(BUSY, "another change is being applied or restored")
        grant, refusal = None, None
        try:
            grant = require_grant(registry, plan_id, APPLY, plan_hash, now=now)
        except NotApproved as exc:
            refusal = exc
        if grant:
            record = trace(registry, grant.effect_key)
        else:       # an interrupted run still has to be finished after expiry or a new version
            record = max((r for r in _records(registry) if r.get("plan_id") == plan_id
                          and r.get("plan_hash") == plan_hash and r.get("scope") == APPLY),
                         key=lambda r: r["version"], default=None)
        if record and record["state"] != _PREPARED:
            return _resume(ctx, record, grant)
        if not grant:
            raise refusal
        return _start(ctx, grant)


def _resume(ctx, record, grant):
    """Reconcile what an earlier run left behind. Never repeats an effect that may have happened."""
    state, effect_key = record["state"], record["effect_key"]
    if state in (APPLIED, RESTORED, RECOVERY):
        _settle(ctx, effect_key,
                {APPLIED: "done", RESTORED: "failed", RECOVERY: "uncertain"}[state])
        return Outcome(state, record.get("reason", ""), record)
    plan = ChangePlan.from_json(record["plan_json"])
    _settle(ctx, effect_key, "uncertain")
    if state == _RESTORING:
        return _restore(ctx, record, plan, record.get("reason", ""))
    try:
        untouched = (not record["commands"] and not _plugin_traces(ctx.home, plan) and all(
            _held(ctx.home, c.path.removeprefix("~/")) == _expected_digest(c.before)
            for c in plan.changes))
    except PlanError:
        untouched = False
    if untouched:       # evidence says nothing happened, so the one apply is still unused
        ctx.save(record, _PREPARED, "interrupted before any effect")
        if not grant:
            _settle(ctx, effect_key, "failed")
            return Outcome(PAUSED, "interrupted before any effect; nothing was changed", record)
        _settle(ctx, effect_key, "pending")
        return _start(ctx, grant)
    return _restore(ctx, record, plan, "the apply was interrupted part way")


def _unmet(ctx, plan, effect_key):
    """Why the plan cannot be applied as approved right now, or ""."""
    for other in _records(ctx.registry):
        if other["effect_key"] != effect_key and other["state"] in _UNRESOLVED:
            return f"an earlier change is unresolved: {_title(other['plan_json'])}"
    try:
        moved = drifted(plan, home=ctx.home)
        traces = _plugin_traces(ctx.home, plan)
    except PlanError as exc:
        return str(exc)
    if moved:
        return f"changed since the diff was made: {', '.join(moved)}"
    if traces:
        return f"already configured, so it could not be undone: {', '.join(traces)}"
    for argv in (*plan.commands, *plan.rollback_commands):
        if argv[0] == "bash" and not Path(argv[1]).is_file():
            return f"missing script: {argv[1]}"
        if not shutil.which(argv[0]):
            return f"missing program: {argv[0]}"
    return ""


def _backup(ctx, grant):
    """Capture the before-state and copies of everything the change or its commands rewrite."""
    plan = grant.plan
    record = {"effect_key": grant.effect_key, "scope": APPLY, "plan_id": grant.plan_id,
              "version": grant.version, "plan_hash": grant.plan_hash,
              "approval_id": grant.approval_id, "plan_json": plan.to_json(), "before": {},
              "made_dirs": [], "commands": [], "rollback": [], "changes": []}
    targets = [c.path.removeprefix("~/") for c in plan.changes]
    for relative in (*targets, *EXPECTED[plan.kind]):
        entry = _entry(ctx.home / relative)
        if entry and entry[0] == "file":
            ctx.keep(record, entry[1])
        record["before"][relative] = _mark(entry)
    made = {str(parent) for relative in targets for parent in Path(relative).parents
            if not (ctx.home / parent).exists()}
    record["made_dirs"] = sorted(made, key=len, reverse=True)
    record["changes"] = [{"path": c.path, "before_sha256": _expected_digest(c.before),
                          "after_sha256": digest(c.after), "verified": False}
                         for c in plan.changes]
    return record


def _start(ctx, grant):
    plan, effect_key = grant.plan, grant.effect_key
    state, why = DEFERRED, _beyond_recipes(plan, ctx.home)
    if not why:
        state, why = PAUSED, _unmet(ctx, plan, effect_key)
    if why:
        _notify(ctx.registry, effect_key, state, _title(plan.to_json()), why)
        return Outcome(state, why)
    if (trace(ctx.registry, effect_key) or {}).get("state") == _PREPARED:
        _settle(ctx, effect_key, "pending")     # it died between the claim and the first write
    key, current = _intent(ctx.registry, effect_key)
    if current is None:
        ctx.registry.add_intent(key, APPROVED_KIND,
                                {"plan_id": grant.plan_id, "version": grant.version,
                                 "scope": APPLY, "plan_hash": grant.plan_hash,
                                 "effect_key": effect_key})
    elif current != "pending":
        return Outcome(PAUSED, f"this approval's effect is already {current}")
    record = _backup(ctx, grant)
    snapshot = _snapshot(ctx.home)
    record["guard"] = _marks(snapshot)
    ctx.save(record, _PREPARED)
    if not ctx.registry.claim_intent(key):
        return Outcome(BUSY, "the effect key was just claimed elsewhere")
    ctx.save(record, _APPLYING)

    failure = ""
    try:
        _write_changes(ctx.home, plan)
        for argv in plan.commands:
            code = ctx.run(argv, ctx.home)
            record["commands"].append({"argv": list(argv), "returncode": code})
            ctx.save(record)
            if code:
                raise _Failed(f"{Path(argv[1]).name if argv[0] == 'bash' else shlex.join(argv)}"
                              f" exited {code}")
        for change, proof in zip(plan.changes, record["changes"], strict=True):
            proof["verified"] = _held(ctx.home, change.path.removeprefix("~/")) == digest(
                change.after)
        if not all(p["verified"] for p in record["changes"]):
            raise _Failed("a target does not hold the approved content")
        if plan.kind == "plugin" and len(_plugin_traces(ctx.home, plan)) != 2:
            raise _Failed("the plugin is not recorded as installed")
    except Exception as exc:        # a BaseException is a dying process: resume reconciles it
        failure = str(exc) or type(exc).__name__

    stray = _revert_strays(ctx, record, plan, snapshot)
    if stray:
        failure = f"wrote outside the approved scope: {', '.join(stray)}"
    record["after"] = {relative: _mark(_entry(ctx.home / relative))
                       for relative in record["before"]}
    if failure:
        return _restore(ctx, record, plan, failure)
    return _finish(ctx, record, APPLIED, intent="done")


# --- restore ---------------------------------------------------------------------------------

def restore(registry, effect_key, *, reason, home=None, run=None, backup_root=None, now=None):
    """Undo an applied change: the rollback the same approval covered, for a Revert or a stop
    condition. Needs no unexpired grant. Refuses, touching nothing, if it would overwrite a later
    edit; run it again once that is settled. Repeating a finished restore does nothing.
    """
    ctx = _context(registry, home, run, backup_root, now)
    with _exclusive(ctx.backups) as held:
        if not held:
            return Outcome(BUSY, "another change is being applied or restored")
        record = trace(registry, effect_key)
        if not record or record.get("scope") != APPLY or record["state"] == _PREPARED:
            return Outcome(PAUSED, "nothing was applied under this key")
        if record["state"] == RESTORED:
            return Outcome(RESTORED, record.get("reason", ""), record)
        if record["state"] == _APPLYING:
            return _resume(ctx, record, None)
        return _restore(ctx, record, ChangePlan.from_json(record["plan_json"]), reason)


def retry_restores(registry, *, home=None, run=None, backup_root=None, now=None):
    """Try again, once per tap, each apply that could not be undone. One whose notice had no
    button yet gets it."""
    ctx = _context(registry, home, run, backup_root, now)
    with _exclusive(ctx.backups) as held:
        if not held:
            return
        for record in _records(registry):
            if (record.get("scope") != APPLY or record["state"] != RECOVERY
                    or _on_trial(registry, record)):
                continue
            asked = f"retry:{record['effect_key']}"
            if registry.get_state(NAMESPACE, asked):
                record["retries"] = record.get("retries", 0) + 1
                with registry.transaction():
                    registry.set_state(NAMESPACE, asked, None)
                    ctx.save(record)
                plan = ChangePlan.from_json(record["plan_json"])
                _accept_later_changes(ctx, record, plan)
                _restore(ctx, record, plan, record.get("cause") or record.get("reason", ""))
            elif not record.get("offered"):
                with registry.transaction():
                    _offer(ctx, record)


def _on_tap(rest, ctx):
    token, _, action = rest.partition(":")
    record = next((r for r in _records(ctx.registry)
                   if digest(r["effect_key"])[:16] == token), None)
    if not record or action != "retry":
        return "Unknown change. Nothing changed."
    if record["state"] != RECOVERY:
        return f"This change is {record['state'].replace('_', ' ')}. Nothing changed."
    asked = f"retry:{record['effect_key']}"
    if ctx.registry.get_state(NAMESPACE, asked):
        return "Already asked. Nothing changed."
    ctx.registry.set_state(NAMESPACE, asked, True)
    return "Trying the restore again"


def callbacks():
    """For `build_consumer(..., callbacks=...)` or `itv_bot.main(callbacks=...)`."""
    return {PREFIX: _on_tap}


def _conflicts(ctx, record, plan):
    """Later edits a rollback would destroy. Each target must hold what was applied or what was
    there before (a part-done apply or restore leaves a mix of both)."""
    found = [c.path for c in plan.changes
             if _held(ctx.home, c.path.removeprefix("~/"))
             not in (_expected_digest(c.before), digest(c.after))]
    if plan.kind == "plugin":
        ref, name = _plugin_ref(plan)
        _, installed = _plugin_state(ctx.home)
        found += sorted(r for r in installed if r != ref and r.endswith(f"@{name}"))
    return found


def _restore(ctx, record, plan, reason):
    intent = "failed"       # ignored when the apply had already finished
    record.setdefault("cause", reason)
    try:
        _note_strays(ctx, record, plan)
        conflicts = _conflicts(ctx, record, plan)
        if conflicts:
            why = f"{reason}. Nothing was restored; edited or used since: {', '.join(conflicts)}"
            record["blocked"] = [
                "edited or used since the change, so nothing was touched: "
                f"{', '.join(conflicts)}",
                "Keep a copy of your edit, then take it out of these (a file the change created "
                "can be deleted; a plugin listed here can be uninstalled)."]
            return _finish(ctx, record, RECOVERY, why, intent="uncertain")
        ctx.save(record, _RESTORING, reason)
        wrong, differs = _roll_back(ctx, record, plan)
    except Exception as exc:
        why = f"{reason}. The restore failed: {type(exc).__name__}: {exc}"
        record["blocked"] = [f"the restore itself failed: {type(exc).__name__}: {exc}",
                             "Fix that cause."]
        return _finish(ctx, record, RECOVERY, why, intent="uncertain")
    record["differs"] = differs
    stray = _note_strays(ctx, record, plan)
    if stray:
        wrong.append(f"also changed outside the scope, left as found: {', '.join(stray)}")
    if wrong:
        why = f"{reason}. Not back to before: {'; '.join(wrong)}"
        record["blocked"] = [
            f"not as before: {'; '.join(wrong)}",
            "Put the named files back as they were, and remove any link, plugin or marketplace "
            "listed. If a command is listed, run it by hand to see why it fails."]
        return _finish(ctx, record, RECOVERY, why, intent="uncertain")
    reason = record["reason"]
    if differs:
        reason += f". Restored; these also differ from before: {', '.join(differs)}"
    return _finish(ctx, record, RESTORED, reason, intent=intent)


def _roll_back(ctx, record, plan):
    """Files back, rollback commands, then verify against the baseline."""
    home, before = ctx.home, record["before"]
    for change in reversed(plan.changes):
        relative = change.path.removeprefix("~/")
        if _mark(_entry(home / relative)) != before[relative]:
            _put(home / relative, ctx.saved(record, before[relative]))
    for folder in record["made_dirs"]:
        path = home / folder
        if path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    wrong, snapshot = [], _snapshot(home)
    for argv in plan.rollback_commands:     # run them all: a part-done install needs each one
        code = ctx.run(argv, home)
        record["rollback"].append({"argv": list(argv), "returncode": code})
        ctx.save(record)
        if code and plan.kind != "plugin":
            wrong.append(f"{shlex.join(argv)} exited {code}")

    undone = _revert_strays(ctx, record, plan, snapshot)
    if undone:
        record["reason"] += f". The rollback also wrote outside the scope, undone: {undone}"

    # config.toml is not generated by any sync: put it back if nobody touched it since.
    config = ".codex/config.toml"
    if config in before and _mark(_entry(home / config)) == record.get("after", {}).get(config):
        _put(home / config, ctx.saved(record, before[config]))

    wrong += [c.path for c in plan.changes
              if _mark(_entry(home / c.path.removeprefix("~/")))
              != before[c.path.removeprefix("~/")]]
    wrong += _plugin_traces(home, plan)
    differs = [path for path in EXPECTED[plan.kind]
               if plan.kind != "plugin" and _mark(_entry(home / path)) != before[path]]
    if plan.kind == "global_rule":
        for path in list(differs):
            old, new = ctx.saved(record, before[path]), _entry(home / path)
            for change in plan.changes:
                was = (change.before or "").rstrip("\n")
                added = change.after.removeprefix(was).strip("\n").encode()
                if (added and new and new[0] == "file" and added in new[1]
                        and not (old and added in old[1])):
                    wrong.append(f"~/{path} still holds the rule")
                    differs.remove(path)
                    break
    if plan.kind == "skill":
        names = {c.path.split("/")[3] for c in plan.changes
                 if c.path.startswith("~/agent-skills/skills/")}
        guard = record.get("guard")
        if guard is not None:
            # An installer that died before listing its new links does not remove them. Remove
            # only links that were not there before and point at this skill, now gone.
            for tree in LINK_TREES:
                for name in names:
                    rel = f"{tree}/{name}"
                    link = home / rel
                    targets = {str(home / "agent-skills/skills" / name),
                               str(home.resolve() / "agent-skills/skills" / name)}
                    if (rel not in guard and link.is_symlink() and not link.exists()
                            and os.readlink(link) in targets):
                        link.unlink()
        wrong += [f"~/{tree}/{name} is still linked" for tree in LINK_TREES for name in names
                  if (home / tree / name).is_symlink() and not (home / tree / name).exists()]
    return wrong, differs


# --- privileged evaluation -------------------------------------------------------------------

def run_isolated(registry, plan_id, plan_hash, *, isolation=None, home=None, backup_root=None,
                 now=None):
    """Run an approved evaluation's commands inside a sandbox that passes the canary check, or
    defer. The sandbox gets no private access, network or live files, whatever the card asked for.
    """
    grant = require_grant(registry, plan_id, EVALUATION, plan_hash, now=now)
    ctx = _context(registry, home, None, backup_root, now)
    commands = grant.plan.evaluation.commands
    if not commands:
        return Outcome(DEFERRED, "the evaluation has no command to run in isolation")
    with _exclusive(ctx.backups) as held:
        if not held:
            return Outcome(BUSY, "another change is being applied or restored")
        record = trace(registry, grant.effect_key)
        if record and record["state"] == EVALUATED:
            _settle(ctx, grant.effect_key, "done")
            return Outcome(EVALUATED, record.get("reason", ""), record)
        key, current = _intent(registry, grant.effect_key)
        if current is None:
            registry.add_intent(key, APPROVED_KIND,
                                {"plan_id": grant.plan_id, "version": grant.version,
                                 "scope": EVALUATION, "plan_hash": grant.plan_hash,
                                 "effect_key": grant.effect_key})
        elif current in ("in_flight", "uncertain"):     # a disposable sandbox left nothing behind
            _settle(ctx, grant.effect_key, "pending")
        elif current != "pending":
            return Outcome(PAUSED, f"this approval's effect is already {current}")
        if not _isolates(isolation, ctx.home, ctx.backups):
            return Outcome(DEFERRED, "no verified isolation route; nothing was run")
        if not registry.claim_intent(key):
            return Outcome(BUSY, "the effect key was just claimed elsewhere")
        record = {"effect_key": grant.effect_key, "scope": EVALUATION, "plan_id": plan_id,
                  "version": grant.version, "plan_hash": plan_hash,
                  "approval_id": grant.approval_id, "commands": []}
        for argv in commands:
            try:
                code, output = isolation.run(argv)
            except subprocess.TimeoutExpired:
                code, output = 124, "timed out"
            record["commands"].append({"argv": list(argv), "returncode": code,
                                       "output": output[-OUTPUT_LIMIT:]})
        ctx.save(record, EVALUATED, "")
        _settle(ctx, grant.effect_key, "done")
        return Outcome(EVALUATED, "", record)
