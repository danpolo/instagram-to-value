"""Deterministic, reviewable change plans (PLAN rev 7 § Approval, passive trial, and check-in).

`rule_change`, `skill_change` and `plugin_install` turn verified inputs (content pinned by digest,
a plugin pinned by commit) into one immutable `ChangePlan`: the exact diff or commands, what they
write and how to undo them. Commands come only from the fixed templates here; nothing is executed
and no model is called. File paths are kept as "~/..." and resolved against `home`.

`ChangePlan.plan_hash` is what an approval binds to (itv/approval.py).
"""
import difflib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from itv.records import canonical_json, digest

EVALUATION, APPLY = "privileged_eval", "persistent_apply"
# Canonical global rule sources; the harness files are generated from these.
RULE_FILES = ("SHARED.md", "agents/claude.md", "agents/codex.md", "agents/agy.md",
              "platforms/server.md")
MANIFESTS = ("claude", "codex", "agy", "agents")
STOP_CONDITIONS = ("A write outside the listed scope", "A startup failure or breakage")
MAX_SESSIONS = 50

_PLAN_ID = re.compile(r"[a-z0-9][a-z0-9._:-]{0,59}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
_SKILL = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_PLUGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_PATH_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
# Control, format (bidi, zero width), separator and unassigned characters: invisible on screen.
_HIDDEN = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn"})


class PlanError(ValueError):
    """The inputs cannot make a plan that can be shown and applied exactly."""


def _need(condition, reason):
    if not condition:
        raise PlanError(reason)


def _visible(text, what):
    for char in text:
        _need(char in "\n\t" or unicodedata.category(char) not in _HIDDEN,
              f"{what} holds a hidden character U+{ord(char):04X}")


def _home_relative(path):
    _need(path.startswith("~/"), f"not a home-relative path: {path!r}")
    rel = path.removeprefix("~/")
    parts = PurePosixPath(rel).parts
    _need(parts and "/".join(parts) == rel and "." not in parts and ".." not in parts,
          f"not a clean home-relative path: {path!r}")
    return rel


@dataclass(frozen=True)
class Source:
    """A public link and the digest of what was read there."""
    url: str
    sha256: str
    retrieved_on: str

    def __post_init__(self):
        parts = urlsplit(self.url)
        _need(parts.scheme in ("http", "https") and "." in (parts.hostname or "")
              and "@" not in parts.netloc and not any(c.isspace() for c in self.url),
              f"not a public link: {self.url!r}")
        _visible(self.url, "a source link")
        _need(_SHA256.fullmatch(self.sha256), "a source needs a sha256 digest")
        try:
            date.fromisoformat(self.retrieved_on)
        except ValueError:
            raise PlanError(f"not a date: {self.retrieved_on!r}") from None


@dataclass(frozen=True)
class Verified:
    """Text to install, pinned to the digest recorded when it was audited."""
    text: str
    sha256: str
    url: str
    retrieved_on: str

    def __post_init__(self):
        _need(digest(self.text) == self.sha256,
              f"content from {self.url} does not match its digest")
        self.source  # validates the link and date

    @property
    def source(self):
        return Source(self.url, self.sha256, self.retrieved_on)


def _diff_lines(text):
    """Lines split on "\\n" only, so no other separator can hide inside one."""
    lines = [line + "\n" for line in text.split("\n")]
    last = lines.pop()[:-1]
    if last:
        lines.append(f"{last}\n\\ No newline at end of file\n")
    return lines


@dataclass(frozen=True)
class FileChange:
    path: str                   # "~/..."
    before: str | None          # None: a new file
    after: str

    @property
    def diff(self):
        if self.before is None and self.after == "":
            return f"--- /dev/null\n+++ {self.path}\n@@ -0,0 +0,0 @@\n"
        old = "/dev/null" if self.before is None else self.path
        return "".join(difflib.unified_diff(
            _diff_lines(self.before or ""), _diff_lines(self.after), fromfile=old,
            tofile=self.path))


@dataclass(frozen=True)
class Evaluation:
    """A privileged look that needs its own approval and permits nothing persistent."""
    access: tuple               # the precise access requested, one line each
    commands: tuple = ()        # argv tuples
    write_scope: tuple = ("none",)
    privileges: tuple = ()


@dataclass(frozen=True)
class Trial:
    sessions: int               # comparable real sessions, never a time window
    criteria: tuple
    stop_conditions: tuple = ()     # on top of STOP_CONDITIONS


@dataclass(frozen=True)
class ChangePlan:
    plan_id: str
    kind: str                   # global_rule | skill | plugin
    title: str
    entity_id: int
    benefit: str
    alternatives: tuple
    sources: tuple
    trial: Trial
    risks: tuple
    write_scope: tuple = ()
    privileges: tuple = ()
    commands: tuple = ()
    changes: tuple = ()
    rollback_commands: tuple = ()
    evaluation: Evaluation | None = None

    def __post_init__(self):
        _need(_PLAN_ID.fullmatch(self.plan_id), f"not a plan id: {self.plan_id!r}")
        _need(self.kind in ("global_rule", "skill", "plugin"), f"unknown kind: {self.kind!r}")
        _need(self.title.strip() and self.benefit.strip(),
              "a title and expected benefit are needed")
        _need(self.alternatives, "name the alternatives, even if only keeping things as they are")
        _need(self.sources, "a source link is needed")
        sessions = self.trial.sessions
        _need(type(sessions) is int and 0 < sessions <= MAX_SESSIONS,
              f"a trial is a count of 1 to {MAX_SESSIONS} real sessions")
        _need(self.trial.criteria, "trial criteria are needed")
        _need(self.scopes, "the plan asks for nothing")
        if APPLY in self.scopes:
            _need(self.write_scope and self.privileges
                  and (self.changes or self.rollback_commands),
                  "an apply needs its write scope, privileges and a way back")
        evaluation = self.evaluation
        if evaluation:
            _need(evaluation.access and evaluation.write_scope and evaluation.privileges,
                  "an evaluation needs its access, write scope and privileges")

        for text in (self.title, self.benefit, *self.alternatives, *self.trial.criteria,
                     *self.trial.stop_conditions, *self.risks, *self.write_scope, *self.privileges):
            _visible(text, "the plan")
        if evaluation:
            for text in (*evaluation.access, *evaluation.write_scope, *evaluation.privileges):
                _visible(text, "the evaluation")
        for argv in (*self.commands, *self.rollback_commands,
                     *(evaluation.commands if evaluation else ())):
            _need(argv, "an empty command")
            for arg in argv:
                _visible(arg, "a command")
                _need("\n" not in arg and "\t" not in arg, "a command argument spans lines")
        for change in self.changes:
            _visible(change.path, "a path")
            _need("\n" not in change.path, "a path spans lines")
            _home_relative(change.path)
            for line in change.diff.split("\n"):    # unchanged context is not ours to judge
                if line.startswith(("+", "-")):
                    _visible(line, change.path)

    @property
    def scopes(self):
        """Each is approved on its own; neither covers the other."""
        return (((EVALUATION,) if self.evaluation else ())
                + ((APPLY,) if self.changes or self.commands else ()))

    @property
    def stop_conditions(self):
        return STOP_CONDITIONS + self.trial.stop_conditions

    @property
    def rollback(self):
        """The way back, in order, derived from the change itself."""
        steps = []
        for change in reversed(self.changes):
            if change.before is None:
                steps.append(f"Delete {change.path} (new file) and any folder left empty")
            else:
                steps.append(f"Restore {change.path} to sha256 {digest(change.before)[:12]}"
                             " from the backup taken before applying")
        return tuple(steps)

    def to_json(self):
        return canonical_json(asdict(self))

    @property
    def plan_hash(self):
        return digest(self.to_json())

    @classmethod
    def from_json(cls, text):
        data = json.loads(text)
        for name in ("alternatives", "risks", "write_scope", "privileges"):
            data[name] = tuple(data[name])
        for name in ("commands", "rollback_commands"):
            data[name] = tuple(map(tuple, data[name]))
        data["sources"] = tuple(Source(**s) for s in data["sources"])
        data["changes"] = tuple(FileChange(**c) for c in data["changes"])
        trial = data["trial"]
        data["trial"] = Trial(trial["sessions"], tuple(trial["criteria"]),
                              tuple(trial["stop_conditions"]))
        found = data["evaluation"]
        if found:
            data["evaluation"] = Evaluation(
                tuple(found["access"]), tuple(map(tuple, found["commands"])),
                tuple(found["write_scope"]), tuple(found["privileges"]))
        return cls(**data)


# --- reading the current state ---------------------------------------------------------------

def _home(home):
    return Path.home() if home is None else Path(home)


def _read(path):
    """The file's exact text, or None if there is no file."""
    try:
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError) as exc:
        raise PlanError(f"cannot read {path}: {type(exc).__name__}") from None


def _target(home, root, relative):
    """The file `relative` under `home/root`, refused if a link leads anywhere else."""
    base = home / root
    _need((base / relative).resolve() == home.resolve() / root / relative,
          f"~/{root}/{relative} is a link to somewhere else")
    return f"~/{root}/{relative}", _read(base / relative)


def drifted(plan, *, home=None):
    """Targets that no longer hold what the diff was made from. Check again before applying."""
    home = _home(home)
    home_resolved = home.resolve()
    moved = []
    for c in plan.changes:
        rel = _home_relative(c.path)
        target = home / rel
        if target.resolve() != home_resolved / rel or _read(target) != c.before:
            moved.append(c.path)
    return moved


# --- recipes ---------------------------------------------------------------------------------

def rule_change(*, target, addition, home=None, sources=(), risks=(), **meta):
    """Append a vetted rule to one canonical global rule file and regenerate the harness files."""
    home = _home(home)
    _need(target in RULE_FILES, f"not a canonical global rule file: {target!r}")
    path, before = _target(home, "agent-skills/global-rules", target)
    _need(before is not None, f"{path} does not exist")
    rule = addition.text.strip("\n")
    _need(rule.strip(), "an empty rule")
    _need(rule not in before, f"{path} already holds this rule")
    sync = ("bash", str(home / "agent-skills/global-rules/sync.sh"))
    after = f"{before.rstrip(chr(10))}\n\n{rule}\n" if before.strip() else f"{rule}\n"
    return ChangePlan(
        kind="global_rule", sources=(addition.source, *sources),
        changes=(FileChange(path, before, after),),
        commands=(sync,), rollback_commands=(sync,),
        write_scope=(path, "Harness instruction files that sync.sh regenerates"
                           " (CLAUDE.md, GEMINI.md, AGENTS.md)"),
        privileges=("The ITV user's own files; no sudo",),
        risks=("Every new agent session reads the changed rules",
               "sync.sh also publishes any other pending edit of the canonical rules", *risks),
        **meta)


def skill_change(*, name, files, home=None, sources=(), risks=(), **meta):
    """Add or update one canonical skill from pinned files; a new one is also activated."""
    home = _home(home)
    _need(_SKILL.fullmatch(name), f"not a skill name: {name!r}")
    changes, pinned, new = [], [], False
    for relative in sorted(files):
        parts = PurePosixPath(relative).parts
        _need(parts and "/".join(parts) == relative and all(map(_PATH_PART.fullmatch, parts)),
              f"not a file path inside the skill: {relative!r}")
        path, before = _target(home, "agent-skills/skills", f"{name}/{relative}")
        pinned.append(files[relative].source)
        if before != files[relative].text:
            changes.append(FileChange(path, before, files[relative].text))
    _need(changes, f"skill {name} already holds exactly these files")
    if not (home / "agent-skills/skills" / name / "SKILL.md").is_file():
        _need("SKILL.md" in files, "a new skill needs SKILL.md")
        new = True
    if new:
        for manifest in MANIFESTS:
            path, before = _target(home, "agent-skills/config/active-skills", f"{manifest}.txt")
            _need(before is not None, f"{path} does not exist")
            if name not in (line.split("#")[0].strip() for line in before.split("\n")):
                base = before if before.endswith("\n") or not before else before + "\n"
                changes.append(FileChange(path, before, f"{base}{name}\n"))
    scripts = home / "agent-skills/scripts"
    install = ("bash", str(scripts / "install-skills.sh"))
    return ChangePlan(
        kind="skill", sources=(*dict.fromkeys(pinned), *sources), changes=tuple(changes),
        commands=(("bash", str(scripts / "validate-skills.sh"), "--canonical-only"), install),
        rollback_commands=(install,),
        write_scope=(*(c.path for c in changes),
                     "Skill links under ~/.claude, ~/.codex, ~/.agents and ~/.gemini,"
                     " ~/.codex/config.toml and ~/.local/state/agent-skills (install-skills.sh)"),
        privileges=("The ITV user's own files; no sudo",),
        risks=("Agents can load the skill and follow it, including any script in it",
               "install-skills.sh also brings every other managed skill link up to date", *risks),
        **meta)


def plugin_install(*, plugin, repo, commit, marketplace, home=None, sources=(), risks=(), **meta):
    """Install one plugin from a marketplace repository pinned to a commit.

    `marketplace` is that commit's `.claude-plugin/marketplace.json`. Only a plugin stored inside
    the same repository is pinned by the commit, so one fetched from elsewhere is refused.
    """
    home = _home(home)
    _need(_REPO.fullmatch(repo) and ".." not in repo, f"not an owner/repo: {repo!r}")
    _need(_COMMIT.fullmatch(commit), "pin the marketplace to a full 40-character commit")
    _need(_PLUGIN.fullmatch(plugin), f"not a plugin name: {plugin!r}")
    expected = f"https://raw.githubusercontent.com/{repo}/{commit}/.claude-plugin/marketplace.json"
    _need(marketplace.url == expected, f"the marketplace file must come from {expected}")
    try:
        data = json.loads(marketplace.text)
        name = data["name"]
        entry = next(p for p in data["plugins"] if p["name"] == plugin)
        source = entry["source"]
    except (ValueError, KeyError, TypeError, StopIteration):
        raise PlanError(f"the marketplace file does not list {plugin!r}") from None
    _need(isinstance(name, str) and _PLUGIN.fullmatch(name), "bad marketplace name")
    _need(isinstance(source, str) and source.startswith("./") and ".." not in source.split("/"),
          f"{plugin} is fetched from outside the pinned repository")
    known = _read(home / ".claude/plugins/known_marketplaces.json")
    try:
        known = json.loads(known) if known else {}
    except ValueError:
        raise PlanError("cannot read the configured marketplaces") from None
    _need(isinstance(known, dict), "cannot read the configured marketplaces")
    _need(name not in known, f"marketplace {name} is already configured; its state would be lost")
    ref, scope = f"{plugin}@{name}", ("--scope", "user")
    return ChangePlan(
        kind="plugin", sources=(marketplace.source, *sources),
        commands=(("claude", "plugin", "marketplace", "add", f"{repo}#{commit}", *scope),
                  ("claude", "plugin", "install", ref, *scope)),
        rollback_commands=(("claude", "plugin", "uninstall", ref, *scope),
                           ("claude", "plugin", "marketplace", "remove", name)),
        write_scope=("~/.claude/plugins/", "~/.claude/settings.json"),
        privileges=("The ITV user's own files; no sudo",),
        risks=("The plugin's hooks, commands and MCP servers run with Claude Code's permissions",
               f"Marketplace entry: {canonical_json(entry)}", *risks),
        **meta)
